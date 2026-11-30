"""Patient description → PatientProfile (DESIGN §5). Two modes:

- LLM (Qwen3.5 4B via Ollama): one call returns the English translation and every field as JSON (`format=schema`),
  with the glossary entries found in the text as hints.
- No LLM: glossary expansion → Opus-MT translation; negated findings from the rule-based detector; other fields empty.

In both modes age, sex and region come from the original text (regex and city dictionary), because translation can
flip them; the LLM only fills age/sex where the regex finds nothing. If Ollama is missing or returns bad JSON, the
parser falls back to the no-LLM mode and says so in `notes`.

  uv run python -m core.parse "Α 64 ετών, ΜΜΚΠ σταδίου IV, EGFR exon 19 del, χωρίς εγκεφαλικές μεταστάσεις"
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from pydantic import ValidationError

from . import glossary
from .demographics import age_sex, is_greek, region_from_text, sentences
from .negation import detect
from .schema import PatientProfile, llm_schema
from .text import tokenize
from .translate import DEFAULT_LLM, OllamaUnavailable, OpusMT, ollama_chat

SYSTEM_PROMPT = """You read a patient description (Greek or English) for a clinical-trial search engine and return JSON.

- text_en: a faithful English translation of the whole description; a copy if it is already English. Keep every medical term, drug name, number and unit. Write abbreviations out as the English term.
- age (years) and sex: only if stated.
- conditions: diagnoses (current and relevant past ones) and comorbidities, in English medical terms; also smoking or alcohol use when stated. If no diagnosis is given, the main presenting problem.
- biomarkers: molecular, genetic, receptor and antibody results with their polarity (e.g. "HER2-negative", "EGFR exon 19 deletion", "anti-AChR antibody positive"), and disease-defining measurements or scores with their value (e.g. "HbA1c 8.4%", "ejection fraction 30%", "NIHSS 12").
- stage: cancer stage ("IIIA", "T2N1M0"; "metastatic" when the cancer is described as metastatic or as having spread and no stage number is given) and disease stages, classes or grades of any scale ("NYHA I", "Child-Pugh B", "FIGO IIIC", "grade 2"). Several: separate with "; ". These go in stage, never in biomarkers.
- ecog: the ECOG number, if stated.
- prior_treatments: drugs, surgery, radiotherapy, transplants and devices received, past or current. Not planned ones.
- prior_lines: number of prior lines of therapy, only if the text states it.
- negated: every finding the text says is absent, also in short clinical notes and in adjectives that mean "without X" ("no brain metastases" -> "brain metastases"; "χωρίς λοίμωξη τον τελευταίο μήνα" -> "infection in the last month"; "χωρίς προηγούμενη χημειοθεραπεία" -> "prior chemotherapy"; "does not smoke" -> "smoking"; "biologic-naive" -> "prior biologic therapy"). Biomarker results such as HER2-negative are not negated findings. Treatment failure ("no response to X") is not a negation: X goes in prior_treatments.

Every field in English. Leave a field empty when the text doesn't state it; never guess.

Return only a JSON object with exactly these keys: "text_en" (string), "age" (number or null), "sex" ("male", "female" or null), "conditions" (list of strings), "biomarkers" (list of strings), "stage" (string or null), "ecog" (integer or null), "prior_treatments" (list of strings), "prior_lines" (integer or null), "negated" (list of strings)."""
PROMPT_VERSION = 3  # bump when SYSTEM_PROMPT changes (eval caches are keyed on it)

LLMCall = Callable[[str, str, dict, list[dict]], str]  # (system, user, schema, retry turns) -> JSON text


@dataclass
class ParseResult:
    profile: PatientProfile
    mode: str  # "llm" | "no-llm" | "no-model" (static site)
    language: str  # "el" | "en"
    glossary: list[str] = field(default_factory=list)  # hints given to the LLM, or expansions applied for Opus-MT
    sources: dict[str, str] = field(default_factory=dict)  # field -> regex | llm | dictionary | rule | opus-mt | glossary
    notes: list[str] = field(default_factory=list)


_opus: OpusMT | None = None


def _opus_translate(text: str) -> str:
    global _opus
    if _opus is None:
        _opus = OpusMT()
    return _opus.translate(text)


def user_hints(text: str, hits: list[glossary.Hit], sex: str | None) -> list[str]:
    lines = glossary.hints(hits)
    if sex and re.match(r"^\s*[ΑΓ]\s*,?\s*\d", text):  # "Α 64 ετών" is the most often mistranslated
        lines.insert(0, f"{text.strip()[0]} = {'άνδρας (man)' if sex == 'male' else 'γυναίκα (woman)'}")
    return lines


def system_prompt(hints: list[str]) -> str:
    if not hints:
        return SYSTEM_PROMPT
    return SYSTEM_PROMPT + "\n\nAbbreviations in this description:\n" + "\n".join(f"- {h}" for h in hints)


def _extract(raw: str) -> PatientProfile:
    """The JSON object in the reply (tolerates code fences or text around it), validated."""
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    data = json.loads(raw[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    return PatientProfile.model_validate({**data, "region": None})


def _ask(call: LLMCall, system: str, text: str) -> PatientProfile:
    """One LLM call; if the reply isn't valid, one retry that shows the model its error."""
    raw = call(system, text, llm_schema(), [])
    try:
        return _extract(raw)
    except (json.JSONDecodeError, ValidationError, ValueError) as e:
        err = str(e).splitlines()[0][:300]
        retry = [{"role": "assistant", "content": raw},
                 {"role": "user", "content": f"That was not valid ({err}). Return only the corrected JSON object."}]
        return _extract(call(system, text, llm_schema(), retry))


_STAGE_ITEM = re.compile(r"^(?:(?:NYHA|WHO|Child[- ]?Pugh|FIGO|Hoehn[- ]?(?:and[- ])?Yahr|BCLC|Binet|Rai|Ann Arbor|ISS)\b"
                         r"|(?:stage|class|grade|functional class)\s+\S+$)", re.I)


def _move_stages(data: dict) -> None:
    """Qwen 4B often files "NYHA III" under biomarkers despite the prompt: move items that are only a stage or
    class into `stage` (joined with "; ")."""
    found = [x for k in ("biomarkers", "conditions") for x in data[k] if _STAGE_ITEM.match(x)]
    if not found:
        return
    for k in ("biomarkers", "conditions"):
        data[k] = [x for x in data[k] if x not in found]
    stages = [s.strip() for s in (data["stage"] or "").split(";") if s.strip()]
    data["stage"] = "; ".join(_clean(stages + found))


def _clean(items: list[str]) -> list[str]:
    out, seen = [], set()
    for x in items:
        x = " ".join(str(x).split()).strip(" .;,")
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def parse(text: str, use_llm: bool = True, model: str = DEFAULT_LLM, use_glossary: bool = True,
          llm: LLMCall | None = None, translate: Callable[[str], str] | None = None) -> ParseResult:
    text = " ".join(text.split())
    greek = is_greek(text)
    age, sex = age_sex(text)
    if age is not None and not 0 <= age <= 120:  # "150 ετών": not an age the profile can hold
        age = None
    region = region_from_text(text)
    hits = glossary.find(text) if greek and use_glossary else []
    base = {"age": age, "sex": sex, "region": region}
    sources = {k: ("dictionary" if k == "region" else "regex") for k, v in base.items() if v is not None}
    notes: list[str] = []

    if use_llm:
        hints = user_hints(text, hits, sex) if greek else []
        call = llm or (lambda system, user, schema, retry: ollama_chat(model, system, user, schema, messages=retry))
        try:
            got = _ask(call, system_prompt(hints), text)
        except OllamaUnavailable as e:
            notes.append(f"LLM unavailable, used the no-LLM mode: {e}")
        except (json.JSONDecodeError, ValidationError, ValueError) as e:
            notes.append(f"LLM returned invalid output twice, used the no-LLM mode: {type(e).__name__}")
        else:
            data = got.model_dump()
            for k in ("conditions", "biomarkers", "prior_treatments", "negated"):
                data[k] = _clean(data[k])
            _move_stages(data)
            for k in ("age", "sex"):
                if base[k] is None and data[k] is not None:
                    sources[k] = "llm"
                else:
                    data[k] = base[k]
            data["region"] = region
            if not greek:
                data["text_en"] = text  # nothing to translate: keep the user's words
            elif not data["text_en"].strip():
                notes.append("LLM gave no translation; used Opus-MT for the text")
                data["text_en"] = (translate or _opus_translate)(glossary.expand(text, hits))
            sources.update({k: "llm" for k in ("text_en", "conditions", "biomarkers", "stage", "ecog",
                                               "prior_treatments", "prior_lines", "negated") if data[k]})
            return ParseResult(PatientProfile(**data), "llm", "el" if greek else "en", hints, sources, notes)

    # No-LLM mode
    if greek:
        source = glossary.expand(text, hits)
        text_en = (translate or _opus_translate)(source)
        sources["text_en"] = "opus-mt"
    else:
        text_en = text
    negated = detect(text_en).negated
    if negated:
        sources["negated"] = "rule"
    applied = [f"{h.abbr} → {h.reading.greek}" for h in hits if h.reading]
    profile = PatientProfile(text_en=text_en, negated=negated, **base)
    return ParseResult(profile, "no-llm", "el" if greek else "en", sorted(set(applied)), sources, notes)


def parse_no_model(text: str, names: list | None = None) -> ParseResult:
    """The static site's parser without any model (DESIGN §10 step 6; web/engine/parse.js is the same in JavaScript).
    Age, sex and region as always; Greek abbreviations and the glossary's written-out terms replaced by English
    (the rest of the Greek stays, and only matches drug names, codes and numbers in the English index); negated
    findings from the rule detector."""
    text = " ".join(text.split())
    greek = is_greek(text)
    age, sex = age_sex(text)
    if age is not None and not 0 <= age <= 120:
        age = None
    base = {"age": age, "sex": sex, "region": region_from_text(text)}
    sources = {k: ("dictionary" if k == "region" else "regex") for k, v in base.items() if v is not None}
    applied: list[str] = []
    text_en = text
    if greek:
        text_en, applied = glossary.to_english(text, names=names)
        sources["text_en"] = "glossary"
    negated = detect(text_en).negated
    if negated:
        sources["negated"] = "rule"
    profile = PatientProfile(text_en=text_en, negated=negated, **base)
    return ParseResult(profile, "no-model", "el" if greek else "en", applied, sources)


# --- profile → search inputs -----------------------------------------------------------------------

_NEG_CUE = re.compile(r"\b(no|not|without|denies|denied|negative|absence|absent|never|non|free of|naive|naïve)\b",
                      re.I)


def positive_text(profile: PatientProfile, negation: str = "none") -> str:
    """`text_en` without its negated findings. negation: "none" | "rule" (detector) | "llm" (the profile's list:
    drops each clause that contains a negated finding next to a negation word)."""
    text = profile.text_en
    if negation == "rule":
        return detect(text).positive_text
    if negation == "llm" and profile.negated:
        targets = [set(tokenize(n)) for n in profile.negated]
        clauses = re.split(r"(?<=[,;.])\s+", text)
        keep = [c for c in clauses
                if not (_NEG_CUE.search(c) and any(t and t <= set(tokenize(c)) for t in targets))]
        return " ".join(keep)
    return text


def profile_queries(profile: PatientProfile, extra: str = "both", negation: str = "none") -> list[str]:
    """Multi-query list. extra: "sentences" (each sentence, as in step 3), "fields" (each condition and biomarker),
    "both" (default: best in the step-4 eval), or "none"."""
    main = positive_text(profile, negation)
    out = [main]
    if extra in ("sentences", "both"):
        out += sentences(main)
    if extra in ("fields", "both"):
        out += profile.conditions + profile.biomarkers
    seen, uniq = set(), []
    for q in out:
        if q.strip() and q.lower() not in seen:
            seen.add(q.lower())
            uniq.append(q)
    return uniq


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse a patient description into a PatientProfile (runs locally)")
    ap.add_argument("description")
    ap.add_argument("--no-llm", action="store_true", help="Opus-MT + rules only")
    ap.add_argument("--no-glossary", action="store_true")
    ap.add_argument("--model", default=DEFAULT_LLM)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = parse(a.description, use_llm=not a.no_llm, model=a.model, use_glossary=not a.no_glossary)
    if a.json:
        print(json.dumps({**asdict(r), "profile": r.profile.model_dump()}, ensure_ascii=False, indent=1))
        return
    print(f"mode: {r.mode} · language: {r.language}")
    for note in r.notes:
        print(f"note: {note}")
    if r.glossary:
        print("glossary: " + "; ".join(r.glossary))
    for k, v in r.profile.model_dump().items():
        if v not in (None, [], ""):
            print(f"{k:17} {v}" + (f"   ({r.sources[k]})" if k in r.sources else ""))


if __name__ == "__main__":
    main()
