"""Hand-written Greek queries against the real Greek index (open trials), DESIGN §6.

  uv run python -m evals.greek_queries pool    # pool top results → evals/greek_judgments.md for grading
  uv run python -m evals.greek_queries eval                 # score Qwen 4B, Opus-MT, untranslated Greek

Pooling: the top POOL_DEPTH open trials from each pooling run are merged, sorted by trial id (so the grader can't
tell which run found what) and written to the judging sheet. Re-pooling keeps every trial already on the sheet and its
grade, so pooling more runs only adds `?` entries.
Grades follow TREC: 2 = relevant and plausibly eligible, 1 = right condition but excluded, 0 = not relevant.
Unjudged results count as not relevant, so a run that finds trials outside the pool is scored conservatively.
"""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

from core.search import OPEN_STATUSES, SearchIndex

from .run_eval import REPORT_DIR, RunSpec, report, run

ROOT = Path(__file__).resolve().parent
QUERIES = ROOT / "greek_queries.md"
JUDGMENTS = ROOT / "greek_judgments.md"
POOL_DEPTH = 10
POOL_RUNS = [  # (label, spec, use English intent instead of the Greek query)
    ("A-intent", RunSpec("A-intent +filters+multi", filters=True, multi=True), True),
    ("B", RunSpec("B (qwen3.5:4b) +filters+multi", greek=True, translator="ollama:qwen3.5:4b", filters=True, multi=True), False),
    ("C", RunSpec("C +filters+multi", greek=True, translator="opus-mt", filters=True, multi=True), False),
    ("A-el", RunSpec("A-el", greek=True), False),
]

_HEAD = re.compile(r"^(gq\d+)\s*·\s*(\w+)\s*·\s*reviewed:\s*(yes|no)", re.I)
_GRADE = re.compile(r"^- \[([012?])\] (\S+)")


def load_queries(reviewed_only: bool = True) -> dict[str, dict]:
    out = {}
    for block in re.split(r"^## ", QUERIES.read_text(), flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = _HEAD.match(head.strip())
        if not m or (reviewed_only and m.group(3).lower() != "yes"):
            continue
        intent = next((l.split(":", 1)[1].strip() for l in body.splitlines() if l.startswith("> Intent:")), "")
        greek = " ".join(" ".join(l for l in body.splitlines() if not l.lstrip().startswith(">")).split())
        out[m.group(1)] = {"type": m.group(2), "el": greek, "intent": intent}
    return out


def load_judgments() -> dict[str, dict[str, int]]:
    """{query id: {trial id: grade}}; `?` (not yet graded) is skipped."""
    out: dict[str, dict[str, int]] = {}
    if not JUDGMENTS.exists():
        return out
    qid = None
    for line in JUDGMENTS.read_text().splitlines():
        if line.startswith("## "):
            qid = line[3:].split()[0]
        elif qid and (m := _GRADE.match(line)) and m.group(1) != "?":
            out.setdefault(qid, {})[m.group(2)] = int(m.group(1))
    return out


def _card(t: dict) -> str:
    title = t.get("brief_title_en") or t.get("title_en") or t.get("title_el") or ""
    conds = "; ".join(t.get("conditions_en", [])[:4])
    lo, hi = t.get("min_age_years"), t.get("max_age_years")
    age = f"{lo:g}" if lo is not None else "?"
    age += f"–{hi:g}" if hi is not None else "+"
    regions = ", ".join(sorted({r for s in t.get("sites_gr", []) for r in s.get("regions") or []})) or "?"
    phase = ",".join(t.get("phase", [])) or "-"
    url = " ".join((t.get("urls") or {}).values()) or t.get("url") or ""
    title, conds = " ".join(title.split()), " ".join(conds.split())
    return (f"{title} · Conditions: {conds} · Age {age} · Sex {t.get('sex', 'all')} · Phase {phase} · "
            f"Regions: {regions} · {url}")


def _run_pool_runs(queries: dict[str, dict], index: SearchIndex, specs, log=print) -> dict[str, dict]:
    results = {}
    for label, spec, use_intent in specs:
        topics = {q: (v["intent"] if use_intent else v["el"]) for q, v in queries.items()}
        results[spec.name] = run(spec, index, topics, {}, log, statuses=OPEN_STATUSES)
    return results


def _sheet_ids() -> dict[str, set[str]]:
    """Every trial on the judging sheet per query, graded or not."""
    out: dict[str, set[str]] = {}
    qid = None
    for line in JUDGMENTS.read_text().splitlines() if JUDGMENTS.exists() else []:
        if line.startswith("## "):
            qid = line[3:].split()[0]
        elif qid and (m := _GRADE.match(line)):
            out.setdefault(qid, set()).add(m.group(2))
    return out


def pool(log=print, results: dict[str, dict] | None = None) -> None:
    """Adds each run's top POOL_DEPTH to the sheet; trials already on it (and their grades) are kept.
    results: {run: {query: {"ranked": [...]}}} from other runs (e.g. the step-4 parser); default: POOL_RUNS."""
    queries = load_queries()
    index = SearchIndex()
    if results is None:
        results = _run_pool_runs(queries, index, POOL_RUNS, log)
    trials = {t["trial_id"]: t for name in index.shards_for(OPEN_STATUSES) for t in index.shard(name).trials}
    old, on_sheet = load_judgments(), _sheet_ids()
    lines = [
        "# Relevance judgments: Greek queries", "",
        "For each query, grade every trial by replacing `?` in `- [?]`:", "",
        "- **2**: relevant: right condition and the patient could plausibly be eligible",
        "- **1**: right condition or topic, but the patient is clearly excluded (age, stage, prior treatment, ...)",
        "- **0**: not relevant", "",
        "Leave `?` if unsure (it counts as not relevant). Trials are sorted by id, not by rank, so you can't tell which",
        "system found them. Region is shown but is not part of relevance (it's a separate filter in the UI).", "",
    ]
    total = added = 0
    for qid, q in queries.items():
        new = {tid for per in results.values() if qid in per for tid in per[qid]["ranked"][:POOL_DEPTH]}
        pooled = sorted(on_sheet.get(qid, set()) | new)
        total += len(pooled)
        added += len(new - on_sheet.get(qid, set()))
        lines += [f"## {qid} · {q['type']}", "", f"> {q['el']}", ">", f"> Intent: {q['intent']}", ""]
        for tid in pooled:
            g = old.get(qid, {}).get(tid)
            lines.append(f"- [{'?' if g is None else g}] {tid} — {_card(trials[tid])}")
        lines.append("")
    JUDGMENTS.write_text("\n".join(lines))
    log(f"[greek] {total} (query, trial) pairs for {len(queries)} queries, {added} new (to grade) → {JUDGMENTS}")


def evaluate(translators: list[str], log=print) -> None:
    queries = load_queries()
    qrels = load_judgments()
    missing = [q for q in queries if q not in qrels]
    if missing:
        raise SystemExit(f"no judgments yet for {', '.join(missing)} (grade evals/greek_judgments.md first)")
    index = SearchIndex()
    specs = [("A-intent", RunSpec("A-intent (English intent)", filters=True, multi=True), True),
             ("A-el", RunSpec("A-el (Greek as-is)", greek=True), False),
             ("C", RunSpec("C (Opus-MT)", greek=True, translator="opus-mt", filters=True, multi=True), False)]
    specs += [("B", RunSpec(f"B ({tr.split(':', 1)[1]})", greek=True, translator=tr, filters=True, multi=True), False)
              for tr in translators]
    results = {}
    for _, spec, use_intent in specs:
        topics = {q: (v["intent"] if use_intent else v["el"]) for q, v in queries.items()}
        results[spec.name] = run(spec, index, topics, qrels, log, statuses=OPEN_STATUSES)
    base = dict(results)
    for kind in ("patient", "clinician"):  # split: colloquial vs shorthand
        results.update({f"{name} [{kind}]": {q: r for q, r in per.items() if queries[q]["type"] == kind}
                        for name, per in base.items()})
    note = (f"{len(queries)} hand-written Greek queries against the real Greek index (open trials), judged by a native "
            f"speaker on a pool of the top {POOL_DEPTH} from {len(POOL_RUNS)} runs. Unjudged results count as not "
            "relevant. All translated runs use age/sex filters + multi-query.")
    path = REPORT_DIR / f"{time.strftime('%Y-%m-%d')}-greek-queries.md"
    print(report(results, {}, next(iter(results)), path, note))


def main() -> None:
    ap = argparse.ArgumentParser(description="Hand-written Greek queries: pooling and evaluation")
    ap.add_argument("action", choices=["pool", "eval"])
    ap.add_argument("--translators", default="ollama:qwen3.5:4b")
    a = ap.parse_args()
    if a.action == "pool":
        pool()
    else:
        evaluate(a.translators.split(","))


if __name__ == "__main__":
    main()
