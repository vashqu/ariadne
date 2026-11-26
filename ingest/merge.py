"""Combine ClinicalTrials.gov and CTIS records of the same trial into one MergedTrial."""

from __future__ import annotations

import json
import re
import sqlite3

from . import normalize_ctgov, normalize_ctis
from .common import decompress
from .models import MergedTrial, Site, TrialRecord


def _site_key(s: Site) -> tuple[str, str]:
    name = re.sub(r"\W+", " ", (s.name or "").lower()).strip()[:25]
    return (s.city or "").lower().strip(), name


def merge_pair(ctgov: TrialRecord | None, ctis: TrialRecord | None) -> MergedTrial:
    if ctgov is None and ctis is None:
        raise ValueError("need at least one record")
    base = ctgov or ctis
    data = base.model_dump()
    sources, urls, statuses = [], {}, {}
    for rec in (ctgov, ctis):
        if rec:
            sources.append(rec.source)
            urls[rec.source] = rec.url
            statuses[rec.source] = rec.status_raw

    if ctgov and ctis:
        # Greek text only exists in CTIS.
        for f in ("title_el", "conditions_el", "summary_el", "inclusion_el", "exclusion_el"):
            data[f] = getattr(ctis, f)
        data["euct_id"] = ctis.euct_id
        data["eudract_id"] = ctgov.eudract_id or ctis.eudract_id
        # Status: an explicit "closed" in either registry wins. CTIS often shows a trial as recruiting only
        # because no recruitment end date was entered, while ClinicalTrials.gov says "Active, not recruiting".
        # Otherwise (recruiting vs not yet recruiting) trust the registry updated most recently.
        closed = next((r for r in (ctgov, ctis) if r.status_tag == "closed"), None)
        newer = ctis if (ctis.last_updated or "") > (ctgov.last_updated or "") else ctgov
        chosen = closed or newer
        data["status_tag"], data["status_raw"] = chosen.status_tag, chosen.status_raw
        data["status_conflict"] = ctgov.status_tag != ctis.status_tag
        data["last_updated"] = max(ctgov.last_updated or "", ctis.last_updated or "") or None
        # Union of Greek sites, without obvious duplicates.
        seen, sites = set(), []
        for s in ctgov.sites_gr + ctis.sites_gr:
            if (k := _site_key(s)) not in seen:
                seen.add(k)
                sites.append(s)
        data["sites_gr"] = sites
        if not ctgov.eligibility_split_ok and ctis.inclusion_en:
            # CTIS lists are already split — use them when the free text couldn't be split safely.
            data.update(inclusion_en=ctis.inclusion_en, exclusion_en=ctis.exclusion_en, eligibility_split_ok=True)
        data["contacts"] = ctgov.contacts or ctis.contacts
        data["interventions"] = ctgov.interventions or ctis.interventions

    data.update(
        trial_id=base.nct_id or base.euct_id or base.source_id,
        sources=sources,
        urls=urls,
        status_by_source=statuses,
    )
    return MergedTrial.model_validate(data)


def merge_records(ctgov_recs: list[TrialRecord], ctis_recs: list[TrialRecord]) -> list[MergedTrial]:
    by_euct, by_nct, by_eudract = {}, {}, {}
    for r in ctis_recs:  # first record wins when several share an id
        if r.euct_id:
            by_euct.setdefault(r.euct_id, r)
        if r.nct_id:
            by_nct.setdefault(r.nct_id, r)
        if r.eudract_id:
            by_eudract.setdefault(r.eudract_id, r)
    used: set[str] = set()
    out = []
    for g in ctgov_recs:
        # Most specific link first: the exact EU CT number listed on ClinicalTrials.gov.
        match = ((by_euct.get(g.euct_id) if g.euct_id else None) or by_nct.get(g.nct_id)
                 or (by_eudract.get(g.eudract_id) if g.eudract_id else None))
        if match and match.source_id in used:
            match = None  # one CTIS record links to at most one ClinicalTrials.gov record
        if match:
            used.add(match.source_id)
        out.append(merge_pair(g, match))
    # One study can have several EU applications (e.g. platform sub-studies) sharing an NCT id.
    # Only one links to the ClinicalTrials.gov record; the others stay separate trials keyed by EU CT number.
    taken = {m.trial_id for m in out}
    for r in ctis_recs:
        if r.source_id in used:
            continue
        m = merge_pair(None, r)
        if m.trial_id in taken:
            m.trial_id = r.euct_id or r.source_id
        taken.add(m.trial_id)
        out.append(m)
    return out


def build(conn: sqlite3.Connection, log=print) -> dict[str, int]:
    ctgov = [normalize_ctgov.normalize(json.loads(decompress(z))) for (z,) in conn.execute("SELECT json_z FROM raw_ctgov")]
    ctis = [normalize_ctis.normalize(json.loads(decompress(z))) for (z,) in conn.execute("SELECT json_z FROM raw_ctis")]
    merged = merge_records(ctgov, ctis)

    conn.execute("DELETE FROM trials")
    conn.executemany(
        "INSERT INTO trials(trial_id,nct_id,euct_id,sources,status_tag,record_json) VALUES (?,?,?,?,?,?)",
        [(m.trial_id, m.nct_id, m.euct_id, json.dumps(m.sources), m.status_tag, m.model_dump_json()) for m in merged],
    )
    conn.commit()
    stats = {
        "ctgov_records": len(ctgov),
        "ctis_records": len(ctis),
        "merged_trials": len(merged),
        "in_both": sum(len(m.sources) == 2 for m in merged),
        "recruiting": sum(m.status_tag == "recruiting" for m in merged),
        "not_yet_recruiting": sum(m.status_tag == "not_yet_recruiting" for m in merged),
        "closed": sum(m.status_tag == "closed" for m in merged),
        "with_greek_text": sum(bool(m.title_el or m.inclusion_el) for m in merged),
    }
    for k, v in stats.items():
        log(f"[merge] {k}: {v}")
    return stats
