"""Build the optional search pack (DESIGN §10 step 6c): the two models the static site can download, converted to
8-bit ONNX for the browser. Anyone can rerun this and compare the SHA-256 of every file with pages/search_pack.json.

  uv venv .cache/pack-venv --python 3.12
  uv pip install --python .cache/pack-venv -r pages/pack-requirements.txt
  .cache/pack-venv/bin/python -m pages.pack .cache/pack          # → .cache/pack/pack/, pages/search_pack.json

It runs in its own environment (the exact converter versions in pages/pack-requirements.txt) and imports nothing
from the project. The output is byte-identical between runs: optimum names the merged decoder's tensors in Python
set order, so the script runs with PYTHONHASHSEED=0 (it restarts itself with it). Per model, at its pinned revision:
  1. download the checkpoint from Hugging Face;
  2. Opus-MT tc-big-el-en only: restore the shared embeddings from the checkpoint. It stores a stale `lm_head` next
     to the real embeddings, and transformers 4.x ties the weights by copying `lm_head` into them, which gives
     gibberish (the app's core/translate.py re-ties the other way round, for transformers 5);
  3. export to ONNX with optimum (Opus-MT: encoder + merged decoder with past; MedCPT: the encoder);
  4. 8-bit dynamic quantization with onnxruntime, with the settings Transformers.js 3.7.6 uses for `q8` (int8
     weights, as the graphs have no Conv; per_channel=False, reduce_range=False);
  5. the tokenizer files the browser reads (Opus-MT: see marian_files); each model's weights in a separate file
     (split_weights: less memory in the browser);
  6. pack/<model>/ with a README (license, attribution, what was changed) and the manifest with every file's
     size and SHA-256.
pages/publish_pack.py then uploads pack/ to Hugging Face and records the pinned commit in the manifest.

Licenses: Opus-MT tc-big-el-en is CC-BY-4.0 (Helsinki-NLP): it may be shared and adapted with attribution and a
note of the changes, both in its README. MedCPT is a U.S. Government work in the public domain (NCBI/NLM), with a
request to cite the paper, also in its README. The converter libraries are only used, not copied: torch (BSD-3),
transformers, optimum, onnx, sentencepiece (Apache-2.0), onnxruntime (MIT).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "pages" / "search_pack.json"

TRANSLATOR = "Helsinki-NLP/opus-mt-tc-big-el-en"
ENCODER = "ncbi/MedCPT-Query-Encoder"
PINS = {  # the same revisions the app uses (core/translate.py, core/embed.py)
    TRANSLATOR: "a69108562775c6727edf3540346f9d8900b73634",
    ENCODER: "d83a36cc6b8e3a5c5e9d9d6ba156808c1643dcbc",
}
DOWNLOAD = {
    TRANSLATOR: ["config.json", "generation_config.json", "pytorch_model.bin", "source.spm", "target.spm",
                 "vocab.json", "tokenizer_config.json", "special_tokens_map.json", "README.md"],
    ENCODER: ["config.json", "pytorch_model.bin", "tokenizer.json", "tokenizer_config.json", "vocab.txt",
              "special_tokens_map.json", "added_tokens.json", "README.md", "LICENSE"],
}
# What the browser loads (paths inside pack/<model>/)
# Each model is a graph file plus its weights in <name>_data (ONNX external data, see split_weights)
PACK_FILES = {
    TRANSLATOR: ["config.json", "generation_config.json", "source_tokenizer.json", "marian.json",
                 "onnx/encoder_model_quantized.onnx", "onnx/encoder_model_quantized.onnx_data",
                 "onnx/decoder_model_merged_quantized.onnx", "onnx/decoder_model_merged_quantized.onnx_data",
                 "README.md"],
    ENCODER: ["config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
              "onnx/model_quantized.onnx", "onnx/model_quantized.onnx_data", "README.md", "LICENSE"],
}
TEST_SENTENCE = "Η μητέρα μου έχει καρκίνο του μαστού."


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# --- 1. download ---------------------------------------------------------------------------------------

def download(work: Path) -> dict[str, Path]:
    from huggingface_hub import hf_hub_download

    out = {}
    for repo, rev in PINS.items():
        d = work / "src" / repo
        for name in DOWNLOAD[repo]:
            hf_hub_download(repo, name, revision=rev, local_dir=d)
        out[repo] = d
    return out


# --- 2. Opus-MT embeddings -----------------------------------------------------------------------------

def fix_translator(src: Path, dst: Path) -> Path:
    import torch
    from transformers import MarianMTModel, MarianTokenizer

    if (dst / "pytorch_model.bin").exists():
        return dst
    state = torch.load(src / "pytorch_model.bin", map_location="cpu", weights_only=True)
    model = MarianMTModel.from_pretrained(src).eval()
    shared = torch.nn.Parameter(state["model.shared.weight"].float())
    for owner in (model.model.shared, model.model.encoder.embed_tokens, model.model.decoder.embed_tokens, model.lm_head):
        owner.weight = shared
    tok = MarianTokenizer.from_pretrained(src)
    english = tok.decode(model.generate(**tok([TEST_SENTENCE], return_tensors="pt"), num_beams=1, max_new_tokens=32)[0],
                         skip_special_tokens=True)
    if "breast cancer" not in english.lower():
        raise SystemExit(f"Opus-MT still translates badly after the fix: {english!r}")
    print(f"Opus-MT fixed: {TEST_SENTENCE} → {english}", flush=True)
    shutil.rmtree(dst, ignore_errors=True)
    model.save_pretrained(dst, safe_serialization=False)
    for f in src.iterdir():
        if f.suffix in (".spm", ".json") and f.name not in ("config.json", "generation_config.json"):
            shutil.copy(f, dst / f.name)
    return dst


# --- 3. + 4. export and quantize -----------------------------------------------------------------------

def export(model_dir: Path, task: str, out: Path) -> None:
    from optimum.exporters.onnx import main_export

    if not any(out.glob("*.onnx")):
        main_export(str(model_dir), output=str(out), task=task)


def quantize(path: Path) -> Path:
    import onnx
    from onnxruntime.quantization import QuantType, quantize_dynamic

    q = path.with_name(path.stem + "_quantized.onnx")
    if not q.exists():
        conv = any(n.op_type == "Conv" for n in onnx.load(str(path), load_external_data=False).graph.node)
        quantize_dynamic(str(path), str(q), weight_type=QuantType.QUInt8 if conv else QuantType.QInt8,
                         per_channel=False, reduce_range=False, extra_options={"EnableSubgraph": True})
    print(f"{q.name}: {q.stat().st_size / 1e6:.0f} MB", flush=True)
    return q


def _tensors(graph):
    """Every initializer, including those of subgraphs (the merged decoder's If branches)."""
    import onnx

    yield from graph.initializer
    for node in graph.node:
        for a in node.attribute:
            if a.type == onnx.AttributeProto.GRAPH:
                yield from _tensors(a.g)
            for g in a.graphs:
                yield from _tensors(g)


def split_weights(src: Path, dst: Path) -> None:
    """The quantized model as a graph file plus its weights in dst + "_data" (ONNX external data). Same weights,
    byte for byte; onnxruntime-web then copies them once into WebAssembly memory instead of three times (the model
    file, the parsed protobuf, the tensors), which keeps the browser's peak memory ~400 MB lower (DESIGN §7)."""
    import onnx
    from onnx import numpy_helper

    model = onnx.load(str(src))
    before = {t.name: numpy_helper.to_array(t).tobytes() for t in _tensors(model.graph)}
    onnx.save_model(model, str(dst), save_as_external_data=True, all_tensors_to_one_file=True,
                    location=dst.name + "_data", size_threshold=1024)
    after = {t.name: numpy_helper.to_array(t).tobytes() for t in _tensors(onnx.load(str(dst)).graph)}
    assert before == after, f"{dst.name}: weights changed when split"
    print(f"{dst.name}: graph {dst.stat().st_size / 1e3:.0f} KB + weights "
          f"{(dst.parent / (dst.name + '_data')).stat().st_size / 1e6:.0f} MB", flush=True)


# --- 5. Opus-MT tokenizer files ------------------------------------------------------------------------

def _fields(buf: bytes):
    """Minimal protobuf reader: yields (field number, wire type, value) of one message."""
    i = 0

    def varint():
        nonlocal i
        shift = result = 0
        while True:
            b = buf[i]
            i += 1
            result |= (b & 0x7F) << shift
            if not b & 0x80:
                return result
            shift += 7

    while i < len(buf):
        key = varint()
        field, wire = key >> 3, key & 7
        if wire == 0:
            yield field, wire, varint()
        elif wire == 1:
            yield field, wire, buf[i:i + 8]
            i += 8
        elif wire == 2:
            n = varint()
            yield field, wire, buf[i:i + n]
            i += n
        elif wire == 5:
            yield field, wire, buf[i:i + 4]
            i += 4
        else:
            raise ValueError(f"protobuf wire type {wire}")


def read_spm(path: Path) -> tuple[list[tuple[str, float, int]], dict]:
    """A SentencePiece model: [(piece, score, type)] in id order, and its normalizer spec."""
    pieces, norm = [], {}
    for field, _, value in _fields(path.read_bytes()):
        if field == 1:  # SentencePiece
            p = {"piece": "", "score": 0.0, "type": 1}
            for f, _, v in _fields(value):
                if f == 1:
                    p["piece"] = v.decode("utf-8")
                elif f == 2:
                    p["score"] = struct.unpack("<f", v)[0]
                elif f == 3:
                    p["type"] = v
            pieces.append((p["piece"], p["score"], p["type"]))
        elif field == 3:  # NormalizerSpec
            for f, _, v in _fields(value):
                key = {1: "name", 2: "precompiled_charsmap", 3: "add_dummy_prefix", 4: "remove_extra_whitespaces",
                       5: "escape_whitespaces"}.get(f)
                if key:
                    norm[key] = v.decode("utf-8") if key == "name" else v
    return pieces, norm


def marian_files(src: Path, out: Path) -> None:
    """Opus-MT keeps two SentencePiece models and one vocabulary. Python's MarianTokenizer segments the Greek with
    source.spm and looks every piece's text up in vocab.json: 26 source pieces are missing there (e.g. "Ρ", "▁ρ")
    and become <unk>, while characters source.spm doesn't know (e.g. "=") keep their own id when vocab.json has
    them. A single tokenizer.json can't express that, so the browser gets two files:
      source_tokenizer.json  source.spm as a tokenizers-format Unigram model (same pieces, scores and normalizer),
                             to split the text into pieces;
      marian.json            the model's pieces by id (to look the pieces up, and to turn output ids back into
                             text) and its special ids.
    Checked against MarianTokenizer on the eval sentences and the Greek trial texts (tests/test_pack_e2e.py)."""
    import base64

    pieces, norm = read_spm(src / "source.spm")
    if norm.get("name") != "nmt_nfkc" or not norm.get("add_dummy_prefix", 1) or not norm.get("remove_extra_whitespaces", 1):
        raise SystemExit(f"unexpected source.spm normalizer: { {k: v for k, v in norm.items() if k != 'precompiled_charsmap'} }")
    vocab = json.loads((src / "vocab.json").read_text())
    if sorted(vocab.values()) != list(range(len(vocab))):
        raise SystemExit("vocab.json ids are not 0..n-1")
    config = json.loads((src / "tokenizer_config.json").read_text())
    unk_src = next(i for i, (_, _, t) in enumerate(pieces) if t == 2)  # type 2 = UNKNOWN
    tokenizer = {
        "version": "1.0", "truncation": None, "padding": None, "added_tokens": [],
        "normalizer": {"type": "Precompiled",
                       "precompiled_charsmap": base64.b64encode(norm["precompiled_charsmap"]).decode("ascii")},
        "pre_tokenizer": {"type": "Sequence", "pretokenizers": [
            {"type": "WhitespaceSplit"},
            {"type": "Metaspace", "replacement": "▁", "add_prefix_space": True, "prepend_scheme": "always"}]},
        "post_processor": None,
        "decoder": {"type": "Metaspace", "replacement": "▁", "add_prefix_space": True, "prepend_scheme": "always"},
        # control pieces (<s>, </s>; type 3) never match typed text
        "model": {"type": "Unigram", "unk_id": unk_src, "byte_fallback": False,
                  "vocab": [[p, 0.0 if t == 3 else s] for p, s, t in pieces]},
    }
    (out / "source_tokenizer.json").write_text(json.dumps(tokenizer, ensure_ascii=False))
    by_id = [None] * len(vocab)
    for piece, i in vocab.items():
        by_id[i] = piece
    unk = vocab[config["unk_token"]]
    marian = {
        "pieces": by_id,
        "eos_id": vocab[config["eos_token"]], "unk_id": unk, "pad_id": vocab[config["pad_token"]],
        "max_length": config.get("model_max_length", 512),
    }
    (out / "marian.json").write_text(json.dumps(marian, ensure_ascii=False))
    print(f"Opus-MT tokenizer: {len(pieces)} source pieces, "
          f"{sum(p not in vocab for p, _, _ in pieces)} not in the model's vocabulary (→ <unk>)", flush=True)


# --- 6. the pack ---------------------------------------------------------------------------------------

README = {
    TRANSLATOR: """# Opus-MT tc-big-el-en, 8-bit ONNX (ARIADNE search pack)

Greek → English translation model by the Language Technology Research Group at the University of Helsinki
(Helsinki-NLP, OPUS-MT / Tatoeba Challenge), converted for use in the browser by the ARIADNE project.

- Original: https://huggingface.co/{repo} at revision {rev}
- License: Creative Commons Attribution 4.0 International (CC-BY-4.0), https://creativecommons.org/licenses/by/4.0/
- Citation: Jörg Tiedemann and Santhosh Thottingal (2020), "OPUS-MT – Building open translation services for the
  World", EAMT 2020; Jörg Tiedemann (2020), "The Tatoeba Translation Challenge", WMT 2020.

Changes made to the original (pages/pack.py in the ARIADNE repository rebuilds these files):
1. The shared input/output embeddings were restored from the checkpoint's `model.shared.weight` (the checkpoint
   also stores a stale `lm_head`, which transformers 4.x copies over the embeddings).
2. Exported to ONNX with optimum (encoder; decoder with past key values, merged).
3. Weights quantized to 8 bits (onnxruntime dynamic quantization, int8, per_channel=False, reduce_range=False).
   The weights are stored next to each graph in `<name>.onnx_data` (ONNX external data), unchanged.
4. The tokenizer was rewritten into two JSON files with the same content: source_tokenizer.json (the Greek
   SentencePiece model) and marian.json (the mapping to the model's vocabulary).
generation_config.json is the original one; config.json is the exported one (without the local build path).
""",
    ENCODER: """# MedCPT Query Encoder, 8-bit ONNX (ARIADNE search pack)

Biomedical query encoder by the NCBI/NLM Computational Biology Branch, converted for use in the browser by the
ARIADNE project.

- Original: https://huggingface.co/{repo} at revision {rev}
- License: public domain (United States Government Work); see LICENSE, the original NCBI notice, unchanged.
- Citation, as requested by the authors: Qiao Jin, Won Kim, Qingyu Chen, Donald C Comeau, Lana Yeganova, John
  Wilbur, Zhiyong Lu (2023). MedCPT: Contrastive Pre-trained Transformers with Large-scale PubMed Search Logs for
  Zero-shot Biomedical Information Retrieval. Bioinformatics 39(11).

Changes made to the original (pages/pack.py in the ARIADNE repository rebuilds these files):
1. Exported to ONNX with optimum (feature extraction).
2. Weights quantized to 8 bits (onnxruntime dynamic quantization, int8, per_channel=False, reduce_range=False).
   The weights are stored next to the graph in `model_quantized.onnx_data` (ONNX external data), unchanged.
The tokenizer files are the original ones; config.json is the exported one (without the local build path).
""",
}


def _clean_config(src: Path, dst: Path, repo: str) -> None:
    config = json.loads(src.read_text())
    config["_name_or_path"] = repo  # optimum writes the local build directory here
    dst.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n")


def build(work: Path, manifest_path: Path = MANIFEST) -> dict:
    src = download(work)
    fixed = fix_translator(src[TRANSLATOR], work / "fixed" / TRANSLATOR)
    onnx_dir = {repo: work / "onnx" / repo for repo in PINS}
    export(fixed, "text2text-generation-with-past", onnx_dir[TRANSLATOR])
    export(src[ENCODER], "feature-extraction", onnx_dir[ENCODER])
    for repo, names in ((TRANSLATOR, ["encoder_model.onnx", "decoder_model_merged.onnx"]), (ENCODER, ["model.onnx"])):
        for name in names:
            quantize(onnx_dir[repo] / name)

    pack = work / "pack"
    shutil.rmtree(pack, ignore_errors=True)
    for repo in PINS:
        d = pack / repo
        (d / "onnx").mkdir(parents=True)
        for name in PACK_FILES[repo]:
            if name.startswith("onnx/") and name.endswith(".onnx"):
                split_weights(onnx_dir[repo] / name[5:], d / name)  # also writes name + "_data"
        _clean_config(onnx_dir[repo] / "config.json", d / "config.json", repo)
        (d / "README.md").write_text(README[repo].format(repo=repo, rev=PINS[repo]))
    shutil.copyfile(src[TRANSLATOR] / "generation_config.json", pack / TRANSLATOR / "generation_config.json")
    marian_files(src[TRANSLATOR], pack / TRANSLATOR)
    for name in ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "LICENSE"):
        shutil.copyfile(src[ENCODER] / name, pack / ENCODER / name)

    files = [{"path": f"{repo}/{name}", "bytes": (pack / repo / name).stat().st_size, "sha256": sha256(pack / repo / name)}
             for repo in PINS for name in PACK_FILES[repo]]
    manifest = {
        "version": 1,
        "models": {
            "translator": {"id": TRANSLATOR, "revision": PINS[TRANSLATOR], "license": "CC-BY-4.0"},
            "encoder": {"id": ENCODER, "revision": PINS[ENCODER], "license": "public domain (NCBI/NLM)"},
        },
        "bytes": sum(f["bytes"] for f in files),
        "files": files,
    }
    old = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    if old.get("hosted") and old.get("files") == files:  # same files: still the ones published (pages/publish_pack.py)
        manifest["hosted"] = old["hosted"]
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"pack: {len(files)} files, {manifest['bytes'] / 1e6:.0f} MB → {pack}; manifest → {manifest_path}")
    return manifest


def main() -> None:
    if os.environ.get("PYTHONHASHSEED") != "0":  # see the module docstring
        os.execve(sys.executable, [sys.executable, "-m", "pages.pack", *sys.argv[1:]], {**os.environ, "PYTHONHASHSEED": "0"})
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("work", type=Path, help="working directory (downloads, ONNX exports, and pack/)")
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    a = ap.parse_args()
    build(a.work.resolve(), a.manifest)


if __name__ == "__main__":
    main()
