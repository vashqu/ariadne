"""UI strings: web/locales/strings.md (one table, reviewed by a native speaker) → web/locales/{en,el}.json.

  uv run python -m api.locales            # writes en.json and el.json; unreviewed Greek falls back to English
  uv run python -m api.locales --drafts   # preview: unreviewed Greek drafts too (don't ship this)

Table rows: `| key | English | Greek | Reviewed |`. Placeholders such as {n} must appear in both languages.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

LOCALES = Path(__file__).resolve().parent.parent / "web" / "locales"
STRINGS = LOCALES / "strings.md"
_ROW = re.compile(r"^\|\s*`?([a-z0-9_.]+)`?\s*\|(.*)\|(.*)\|\s*(yes|no)\s*\|\s*$", re.I)


def load(path: Path = STRINGS) -> list[tuple[str, str, str, bool]]:
    rows = []
    for line in path.read_text().splitlines():
        if m := _ROW.match(line):
            rows.append((m.group(1), m.group(2).strip(), m.group(3).strip(), m.group(4).lower() == "yes"))
    return rows


def build(drafts: bool = False, path: Path = STRINGS) -> dict[str, dict[str, str]]:
    en, el = {}, {}
    for key, english, greek, reviewed in load(path):
        en[key] = english
        el[key] = greek if greek and (reviewed or drafts) else english
    return {"en": en, "el": el}


def write(drafts: bool = False) -> None:
    for lang, strings in build(drafts).items():
        (LOCALES / f"{lang}.json").write_text(json.dumps(strings, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--drafts", action="store_true")
    a = ap.parse_args()
    write(a.drafts)
    rows = load()
    print(f"wrote {LOCALES}/en.json, el.json: {len(rows)} strings, {sum(r[3] for r in rows)} Greek reviewed"
          + (" (drafts included: preview only)" if a.drafts else ""))
