"""On-demand plain-language summary of one trial (DESIGN §7, patient mode), by Qwen via Ollama.

Built only from the registry's own text. It never says whether the reader is eligible: the UI shows it labelled
as AI, next to the verbatim registry text, which stays the reference. No patient text is sent.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from pydantic import BaseModel, ValidationError

from core.translate import DEFAULT_LLM, ollama_chat

PROMPT_VERSION = 2
LANGUAGES = {"el": "Greek", "en": "English"}

SYSTEM = """You explain one clinical trial in plain {language} for patients and families, using only the registry text you are given.

Return only a JSON object with exactly these keys, each one to three short sentences in plain {language}:
"what_is_tested": what the study tests or observes, and why.
"who_it_is_for": the group of people the study is looking for, as the registry describes them (main condition, age range, the most important requirements).
"what_taking_part_involves": what participants receive or do (treatment groups, placebo, visits, duration), as far as the text says.

Rules:
- Plain everyday words; explain any medical term you keep in a few words.
- Never say or suggest whether the reader is eligible, could take part, or would benefit. Describe the study, not the reader.
- No advice and no opinions. Never add facts that are not in the text. If something is not stated, say that the registry text does not say.
- Keep drug names, numbers and units exactly as written."""


class Simplified(BaseModel):
    what_is_tested: str
    who_it_is_for: str
    what_taking_part_involves: str


def _short(s: str | None, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def trial_text(t: dict, max_criteria: int = 10) -> str:
    """The registry text given to the model: English (the complete version in both registries)."""
    age = f"{t.get('min_age_years') or 0:g} to {t['max_age_years']:g}" if t.get("max_age_years") else \
        f"{t.get('min_age_years') or 0:g} and over"
    parts = [f"Title: {t.get('title_en') or t.get('brief_title_en') or ''}",
             f"Short title: {t.get('brief_title_en') or ''}",
             f"Conditions: {'; '.join(t.get('conditions_en', []))}",
             f"Study type: {t.get('study_type') or 'not stated'}; phase: {', '.join(t.get('phase', [])) or 'not stated'}",
             f"Interventions: {'; '.join(t.get('interventions', [])[:8]) or 'not stated'}",
             f"Age (years): {age}; sex: {t.get('sex', 'all')}",
             f"Summary: {_short(t.get('summary_en'), 2500)}"]
    for label, key in (("Inclusion criteria", "inclusion_en"), ("Exclusion criteria", "exclusion_en")):
        items = [_short(c, 300) for c in t.get(key, [])[:max_criteria]]
        if items:
            parts.append(label + ":\n" + "\n".join(f"- {c}" for c in items))
    return "\n".join(parts)


Call = Callable[[str, str], str]  # (system, user) -> reply


def simplify(t: dict, lang: str = "el", call: Call | None = None, model: str = DEFAULT_LLM) -> Simplified:
    """Raises OllamaUnavailable, or ValueError when the reply isn't valid JSON twice."""
    system = SYSTEM.format(language=LANGUAGES[lang])
    call = call or (lambda s, u: ollama_chat(model, s, u, timeout=180))
    user = trial_text(t)
    last: Exception | None = None
    for attempt in range(2):
        ask = user + f"\n\nWrite the three values in plain {LANGUAGES[lang]}" + (" (Ελληνικά)." if lang == "el" else ".")
        raw = call(system, ask if attempt == 0 else ask + " Return only the JSON object with the three keys.")
        try:
            start, end = raw.find("{"), raw.rfind("}")
            return Simplified.model_validate(json.loads(raw[start:end + 1]))
        except (json.JSONDecodeError, ValidationError, ValueError) as e:
            last = e
    raise ValueError(f"invalid reply: {type(last).__name__}")
