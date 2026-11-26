"""Split ClinicalTrials.gov free-text eligibility into inclusion / exclusion item lists.

Exclusion criteria must never leak into the inclusion list: inclusion text is embedded, and
embeddings ignore negation (see DESIGN.md §3.3). When a section can't be identified reliably,
`split_ok` is False and the caller keeps the text out of the embedded fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# A header line: optional qualifier, "inclusion"/"exclusion", optional "criteria", optional short tail,
# ending with a colon — or the bare form without a colon ("Exclusion Criteria").
_QUAL = r"(?:key|main|major|general|principal|additional|other|specific|study|patient|participant)"
_HEADER_COLON = re.compile(
    rf"^\W*(?:{_QUAL}\s+)?(?P<kind>inclusion|exclusion)(?:\s+criteria)?\b[^.:\n]{{0,60}}:\s*\**\s*$",
    re.IGNORECASE,
)
_HEADER_BARE = re.compile(
    rf"^\W*(?:{_QUAL}\s+)?(?P<kind>inclusion|exclusion)(?:\s+criteria)?\s*\**\s*$",
    re.IGNORECASE,
)
# Lines like "Other protocol-defined inclusion/exclusion criteria may apply" are notes, not items.
_NOTE = re.compile(r"inclusion\s*/\s*exclusion|criteria (?:may|could|will)? ?apply|criteria apply", re.IGNORECASE)
_BULLET = re.compile(r"^(?:[*\-•·▪]|\(?\d{1,2}[.)]|\(?[a-zA-Z][.)])\s+")
_MD_ESCAPE = re.compile(r"\\([<>*_\[\]()#+\-.!=~|])")


@dataclass
class Eligibility:
    inclusion: list[str] = field(default_factory=list)
    exclusion: list[str] = field(default_factory=list)
    split_ok: bool = True


# Looser form: up to 3 words before "inclusion/exclusion criteria" on a short line, e.g.
# "Cardiovascular Exclusion Criteria", "The exclusion criteria are the following:", "Exclusion Criteria: None".
_HEADER_LOOSE = re.compile(
    r"^(?:[\w-]+\s+){0,3}?(?P<kind>inclusion|exclusion)\s+criteria\b(?P<tail>.*)$",
    re.IGNORECASE,
)
# Header glued to the end of the previous line: "... skin lesion. Exclusion Criteria:"
_MIDLINE_HEADER = re.compile(r"(?<=\S)[ \t]*((?:key\s+|main\s+)?(?:inclusion|exclusion)\s+criteria\s*:)", re.IGNORECASE)
# ...or glued to the end of a sentence without a colon: "... study procedures. Exclusion Criteria"
_TRAILING_HEADER = re.compile(r"(?<=[.;])[ \t]*((?:inclusion|exclusion)\s+criteria)[ \t]*$", re.IGNORECASE | re.MULTILINE)
_HEADER_PREFIX = re.compile(
    r"^(?:key\s+|main\s+)?(?P<kind>inclusion|exclusion)\s+criteria\s*:(?P<rest>.*)$", re.IGNORECASE
)
_EMPTY_ITEM = re.compile(r"^\W*(?:none|n/?a|-+)?\W*$", re.IGNORECASE)


def _break_before_header(m: re.Match) -> str:
    """Move a glued header to its own line — unless what precedes it on the line is just
    a qualifier or bullet ("Key Inclusion Criteria:"), i.e. it already is a header line."""
    line_start = m.string.rfind("\n", 0, m.start()) + 1
    before = re.sub(r"[\s*#>\-•]+", " ", m.string[line_start:m.start()]).strip()
    if not before or re.fullmatch(rf"(?:{_QUAL}\s*)+", before, re.IGNORECASE):
        return m.group(0)
    return "\n" + m.group(1)


def _header(line: str) -> tuple[str, str] | None:
    """Return (kind, inline content after the colon) if the line is a section header."""
    stripped = re.sub(r"^[\s*#>\-•]+|\*+$", "", line).strip()
    m = _HEADER_PREFIX.match(stripped)
    if m:  # "Exclusion Criteria: <content on the same line>" — any length
        return m.group("kind").lower(), m.group("rest").strip().lstrip("*").strip()
    if not stripped or "/" in stripped or len(stripped) > 90:
        return None
    m = _HEADER_COLON.match(stripped) or _HEADER_BARE.match(stripped)
    if m:
        return m.group("kind").lower(), ""
    m = _HEADER_LOOSE.match(stripped)
    if not m:
        return None
    if re.search(r"inclusion", stripped, re.I) and re.search(r"exclusion", stripped, re.I):
        return None
    tail = m.group("tail").strip()
    inline = tail[1:].strip().lstrip("*").strip() if tail.startswith(":") else ""
    return m.group("kind").lower(), inline


def _items(lines: list[str]) -> list[str]:
    """Top-level lines start new items; indented lines (nested bullets) join the previous item."""
    items: list[str] = []
    for raw in lines:
        if not raw.strip():
            continue
        indented = len(raw) - len(raw.lstrip(" ")) >= 2
        text = _BULLET.sub("", raw.strip()).strip()
        if _EMPTY_ITEM.match(text) or (_NOTE.search(text) and len(text) < 120):
            continue
        if indented and items:
            items[-1] = f"{items[-1]}; {text}"
        else:
            items.append(text)
    return items


def split_eligibility(text: str | None) -> Eligibility:
    if not text or not text.strip():
        return Eligibility(split_ok=True)
    text = _MD_ESCAPE.sub(r"\1", text.replace("\r\n", "\n"))
    text = _MIDLINE_HEADER.sub(_break_before_header, text)
    text = _TRAILING_HEADER.sub(_break_before_header, text)
    sections: dict[str, list[str]] = {"inclusion": [], "exclusion": []}
    preamble: list[str] = []
    current: str | None = None
    seen: set[str] = set()
    for line in text.split("\n"):
        hdr = _header(line)
        if hdr:
            current, inline = hdr
            seen.add(current)
            if inline:
                sections[current].append(inline)
            continue
        (sections[current] if current else preamble).append(line)

    inclusion = _items(sections["inclusion"])
    exclusion = _items(sections["exclusion"])
    pre = _items(preamble)

    if not seen:
        # No headers at all. Safe to treat as inclusion only if nothing hints at exclusions.
        if re.search(r"exclu|not eligible|must not|should not", text, re.IGNORECASE):
            return Eligibility(inclusion=[], exclusion=[], split_ok=False)
        return Eligibility(inclusion=pre, split_ok=True)

    # Text before the first header is an intro or, when only an exclusion header exists,
    # the de-facto inclusion criteria ("Adults with X.\n\nExclusion criteria: ..."). Either way: inclusion.
    return Eligibility(inclusion=pre + inclusion, exclusion=exclusion, split_ok=True)
