"""Publish the search pack to Hugging Face (DESIGN §10 step 6d) and pin the site to that commit.

  .cache/pack-venv/bin/hf auth login                                   # once, your own token (write access)
  .cache/pack-venv/bin/python -m pages.publish_pack .cache/pack/pack --repo <user>/ariadne-search-pack

Runs in the pack's environment (pages/pack-requirements.txt has huggingface_hub). It
  1. checks every local file against pages/search_pack.json (size and SHA-256);
  2. creates the public model repository if needed and commits exactly those 14 files plus a model card
     (files that are no longer in the pack are removed in the same commit);
  3. checks what Hugging Face serves at that commit (pages/hosted.py);
  4. records the repository, the commit and the download URL in pages/search_pack.json ("hosted"), which
     pages/build.py uses. The site always downloads from that commit, never from a branch that could change.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pages import hosted
from pages.pack import ENCODER, MANIFEST, PINS, TRANSLATOR, sha256

SOURCE = "https://github.com/vashqu/ariadne"

CARD = """---
license: other
license_name: cc-by-4.0-and-public-domain
license_link: LICENSE.md
language:
- el
- en
library_name: transformers.js
pipeline_tag: translation
tags:
- onnx
- medical
- clinical-trials
base_model:
- {translator}
- {encoder}
---

# ARIADNE search pack

The two models that the static ARIADNE site ({source}) can download to match Greek patient descriptions to
clinical trials in Greece. They run in the visitor's browser (Transformers.js, WebAssembly); nothing typed on the
site is sent anywhere.

| Folder | Model | License |
|---|---|---|
| `{translator}/` | Greek → English translation, 8-bit ONNX, from [{translator}](https://huggingface.co/{translator}) at revision `{translator_rev}` | CC-BY-4.0 |
| `{encoder}/` | Biomedical query encoder, 8-bit ONNX, from [{encoder}](https://huggingface.co/{encoder}) at revision `{encoder_rev}` | Public domain (U.S. Government work) |

Each folder's README gives the attribution, the citation and the list of changes made to the original. See
LICENSE.md for the licenses.

**Reproducible:** `pages/pack.py` in the ARIADNE repository rebuilds every file from the original checkpoints, in a
pinned environment, byte for byte. The size and SHA-256 of every file are in `pages/search_pack.json`, and the
site checks each file against them after downloading it.

These are research tools, not medical devices. Translations and search results can contain errors.
"""

LICENSES = """# Licenses

This repository holds two converted models with different licenses. The conversion code (ARIADNE) is MIT licensed.

## {translator}/

Opus-MT tc-big-el-en by Helsinki-NLP (University of Helsinki), licensed under the Creative Commons Attribution 4.0
International license (CC-BY-4.0): https://creativecommons.org/licenses/by/4.0/
The converted files are shared under the same license. Attribution and the list of changes are in the folder's
README.md.

## {encoder}/

MedCPT Query Encoder by NCBI/NLM. A United States Government work in the public domain; the original notice is in
the folder's LICENSE file, unchanged. The authors ask that the MedCPT paper be cited (see the folder's README.md).
"""


def main() -> None:
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pack", type=Path, help="the pack/ folder written by pages/pack.py")
    ap.add_argument("--repo", required=True, help="Hugging Face model repository, <user>/<name>")
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    a = ap.parse_args()

    manifest = json.loads(a.manifest.read_text())
    for f in manifest["files"]:
        p = a.pack / f["path"]
        if not p.is_file() or p.stat().st_size != f["bytes"] or sha256(p) != f["sha256"]:
            raise SystemExit(f"{p}: not the file in {a.manifest.name} (rebuild with pages/pack.py)")
    print(f"local files match {a.manifest.name}: {len(manifest['files'])} files, {manifest['bytes'] / 1e6:.0f} MB")

    fill = {"translator": TRANSLATOR, "encoder": ENCODER, "translator_rev": PINS[TRANSLATOR],
            "encoder_rev": PINS[ENCODER], "source": SOURCE}
    extra = {"README.md": CARD.format(**fill).encode(), "LICENSE.md": LICENSES.format(**fill).encode()}

    api = HfApi()
    api.create_repo(a.repo, repo_type="model", private=False, exist_ok=True)
    keep = {f["path"] for f in manifest["files"]} | set(extra) | {".gitattributes"}
    stale = [p for p in api.list_repo_files(a.repo) if p not in keep]
    ops = ([CommitOperationAdd(path_in_repo=f["path"], path_or_fileobj=str(a.pack / f["path"])) for f in manifest["files"]]
           + [CommitOperationAdd(path_in_repo=k, path_or_fileobj=v) for k, v in extra.items()]
           + [CommitOperationDelete(path_in_repo=p) for p in stale])
    info = api.create_commit(a.repo, operations=ops, commit_message=f"Search pack: {len(manifest['files'])} files, "
                             f"{manifest['bytes']} bytes (pages/search_pack.json)")
    revision = info.oid
    base_url = f"https://huggingface.co/{a.repo}/resolve/{revision}/"
    print(f"committed {revision} → checking what is served")

    problems = hosted.check(manifest, base_url)
    if problems:
        raise SystemExit("the uploaded files differ:\n" + "\n".join(problems))
    manifest["hosted"] = {"repo": a.repo, "revision": revision, "base_url": base_url}
    a.manifest.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"published: {base_url}\nrecorded in {a.manifest}")


if __name__ == "__main__":
    main()
