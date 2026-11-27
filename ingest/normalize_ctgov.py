"""ClinicalTrials.gov study JSON → TrialRecord."""

from __future__ import annotations

import re

from .eligibility import split_eligibility
from .models import Contact, Site, StatusTag, TrialRecord
from .regions import site_regions

EUCT_RE = re.compile(r"\b(\d{4}-\d{6}-\d{2}-\d{2})\b")
EUDRACT_RE = re.compile(r"\b(\d{4}-\d{6}-\d{2})\b(?!-\d)")

_UNIT_YEARS = {"year": 1.0, "month": 1 / 12, "week": 7 / 365.25, "day": 1 / 365.25, "hour": 1 / (24 * 365.25),
               "minute": 1 / (60 * 24 * 365.25)}
_PHASE = {"EARLY_PHASE1": "early_1", "PHASE1": "1", "PHASE2": "2", "PHASE3": "3", "PHASE4": "4", "NA": "na"}

OPEN = {"RECRUITING": "recruiting", "NOT_YET_RECRUITING": "not_yet_recruiting"}
_RANK = {"recruiting": 0, "not_yet_recruiting": 1, "closed": 2}


def parse_age(value: str | None) -> float | None:
    """'18 Years' → 18.0, '6 Months' → 0.5"""
    if not value:
        return None
    m = re.match(r"\s*([\d.]+)\s*([A-Za-z]+)", value)
    if not m:
        return None
    unit = m.group(2).lower().rstrip("s")
    factor = _UNIT_YEARS.get(unit)
    return round(float(m.group(1)) * factor, 3) if factor else None


def status_tag(overall: str, greek_site_statuses: list[str | None]) -> tuple[StatusTag, str]:
    """Greek-site status wins when available, but a closed trial overall is always closed."""
    if overall not in OPEN:
        return "closed", overall
    known = [s for s in greek_site_statuses if s]
    if not known:
        return OPEN[overall], overall
    best = min(known, key=lambda s: _RANK[OPEN.get(s, "closed")])
    return OPEN.get(best, "closed"), f"{best} (Greek site)"


def normalize(study: dict) -> TrialRecord:
    ps = study["protocolSection"]
    ident = ps["identificationModule"]
    nct = ident["nctId"]

    euct = eudract = None
    for sid in ident.get("secondaryIdInfos", []):
        raw = (sid.get("id") or "").strip()
        if m := EUCT_RE.search(raw):
            euct = euct or m.group(1)
        elif (m := EUDRACT_RE.search(raw)) and (sid.get("type") in ("EUDRACT_NUMBER", "REGISTRY", "OTHER", None)):
            eudract = eudract or m.group(1)

    cond = ps.get("conditionsModule", {})
    desc = ps.get("descriptionModule", {})
    elig = ps.get("eligibilityModule", {})
    design = ps.get("designModule", {})
    status = ps.get("statusModule", {})
    locs = ps.get("contactsLocationsModule", {})

    split = split_eligibility(elig.get("eligibilityCriteria"))

    sites = []
    for loc in locs.get("locations", []):
        if (loc.get("country") or "").strip().lower() != "greece":
            continue
        c0 = (loc.get("contacts") or [{}])[0]
        sites.append(Site(name=loc.get("facility"), city=loc.get("city"), postcode=loc.get("zip"),
                          regions=site_regions(loc.get("zip"), loc.get("city")), status=loc.get("status"),
                          contact_name=c0.get("name"), contact_phone=c0.get("phone"), contact_email=c0.get("email")))

    tag, raw = status_tag(status.get("overallStatus", "UNKNOWN"), [s.status for s in sites])

    interventions = [
        f"{i.get('type', '').title()}: {i['name']}" if i.get("type") else i["name"]
        for i in ps.get("armsInterventionsModule", {}).get("interventions", []) if i.get("name")
    ]

    return TrialRecord(
        source="ctgov",
        source_id=nct,
        nct_id=nct,
        euct_id=euct,
        eudract_id=eudract,
        title_en=ident.get("officialTitle") or ident.get("briefTitle"),
        brief_title_en=ident.get("briefTitle"),
        conditions_en=cond.get("conditions", []),
        keywords=cond.get("keywords", []),
        summary_en=desc.get("briefSummary"),
        inclusion_en=split.inclusion,
        exclusion_en=split.exclusion,
        eligibility_split_ok=split.split_ok,
        min_age_years=parse_age(elig.get("minimumAge")),
        max_age_years=parse_age(elig.get("maximumAge")),
        sex={"MALE": "male", "FEMALE": "female"}.get(elig.get("sex", "ALL"), "all"),
        healthy_volunteers=elig.get("healthyVolunteers"),
        phase=[_PHASE.get(p, p.lower()) for p in design.get("phases", [])],
        study_type=design.get("studyType"),
        interventions=interventions,
        sponsor=ps.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name"),
        status_tag=tag,
        status_raw=raw,
        last_updated=status.get("lastUpdatePostDateStruct", {}).get("date"),
        sites_gr=sites,
        contacts=[Contact(name=c.get("name"), role=c.get("role"), phone=c.get("phone"), email=c.get("email"))
                  for c in locs.get("centralContacts", [])],
        url=f"https://clinicaltrials.gov/study/{nct}",
    )
