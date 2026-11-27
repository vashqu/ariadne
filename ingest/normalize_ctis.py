"""EU CTIS trial JSON → TrialRecord. Uses the Greece part (Part II) for status and sites."""

from __future__ import annotations

import datetime as dt
import json
import re

from .models import Contact, Site, StatusTag, TrialRecord
from .regions import site_regions

GREEK_LANG = 5
EUDRACT_RE = re.compile(r"\b(\d{4}-\d{6}-\d{2})\b(?!-\d)")

# CTIS age range categories → (min years, max years). Verified by matching codes against the
# search listing's `ageGroup` text (e.g. "18-64 years, 65+ years") on 200 Greek trials.
AGE_BANDS: dict[str, tuple[float, float | None]] = {
    "1": (0.0, 0.0),  # in utero
    "2": (0.0, 17.999),  # 0-17 years
    "3": (18.0, 64.999),  # 18-64 years
    "4": (65.0, None),  # 65+ years
}
# CTIS trialPhase codes → normalized phases (same vocabulary as ClinicalTrials.gov). Verified against the
# listing's `trialPhase` text, except codes 2 and 8 (not seen yet; assumed to be the bioequivalence variants).
PHASES: dict[str, list[str]] = {
    "1": ["1"],  # Human Pharmacology (Phase I) - First administration to humans
    "2": ["1"],  # (assumed) Phase I - Bioequivalence study
    "3": ["1"],  # Human Pharmacology (Phase I) - Other
    "4": ["2"],  # Therapeutic exploratory (Phase II)
    "5": ["3"],  # Therapeutic confirmatory (Phase III)
    "6": ["4"],  # Therapeutic use (Phase IV)
    "7": ["1", "2"],  # Phase I and Phase II (Integrated) - First administration to humans
    "8": ["1", "2"],  # (assumed) Phase I and Phase II (Integrated) - Bioequivalence study
    "9": ["1", "2"],  # Phase I and Phase II (Integrated) - Other
    "10": ["2", "3"],  # Phase II and Phase III (Integrated)
    "11": ["3", "4"],  # Phase III and phase IV (Integrated)
}

_OPEN_STATUSES = {"authorised", "under evaluation"}
_NUM_PREFIX = re.compile(r"^\s*(?:\d{1,2}|[a-z])\s*[./)]\s*", re.IGNORECASE)


def _greek(translations: list[dict] | None) -> str | None:
    for t in translations or []:
        if str(t.get("language")) == str(GREEK_LANG) and t.get("attributeTranslation"):
            return t["attributeTranslation"].strip()
    return None


_BULLET_PREFIX = re.compile(r"^[\s•·▪*\-–]+")


def _clean_item(text: str) -> str:
    """Strip leading bullets/numbering ("•\\t", "1/", "2.") and collapse whitespace and line breaks."""
    text = _BULLET_PREFIX.sub("", text)
    text = _NUM_PREFIX.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def _criteria(items: list[dict], key: str) -> tuple[list[str], list[str]]:
    items = sorted(items or [], key=lambda c: c.get("number") or 0)
    en = [_clean_item(c[key]) for c in items if c.get(key)]
    el = [_clean_item(g) for c in items if (g := _greek(c.get(f"{key}Translations")))]
    return en, el


def greece_part(full: dict) -> dict | None:
    for part in full.get("authorizedApplication", {}).get("authorizedPartsII", []):
        if (part.get("mscInfo") or {}).get("countryName") == "Greece":
            return part
    return None


def status_tag(trial_status: str | None, greek_msc: dict | None, today: dt.date | None = None) -> tuple[StatusTag, str]:
    today = today or dt.date.today()
    trial_status = trial_status or "Unknown"
    if trial_status.lower() not in _OPEN_STATUSES:
        return "closed", trial_status
    if not greek_msc:
        return "not_yet_recruiting", f"{trial_status} (no Greek part)"
    gs = greek_msc.get("trialStatus") or "Unknown"
    if gs.lower() == "under evaluation":
        return "not_yet_recruiting", "Under evaluation (Greece)"
    if gs.lower() != "authorised":
        return "closed", f"{gs} (Greece)"
    if not greek_msc.get("hasRecruitmentStarted"):
        return "not_yet_recruiting", "Authorised, recruitment not started (Greece)"
    periods = greek_msc.get("trialRecruitmentPeriod") or []
    ends = [p.get("recruitmentEndDate") for p in periods]
    if periods and all(ends) and max(dt.date.fromisoformat(e[:10]) for e in ends) < today:
        return "closed", "Recruitment ended (Greece)"
    return "recruiting", "Recruiting (Greece)"


def _age_range(pop: dict) -> tuple[float | None, float | None]:
    bands = [AGE_BANDS[c] for r in pop.get("ageRanges", []) if (c := str(r.get("ageRangeCategoryCode"))) in AGE_BANDS]
    if not bands:
        return None, None
    lo = min(b[0] for b in bands)
    hi = None if any(b[1] is None for b in bands) else max(b[1] for b in bands)
    return lo, hi


def normalize(full: dict, today: dt.date | None = None) -> TrialRecord:
    ct = full["ctNumber"]
    app = full.get("authorizedApplication", {})
    p1 = app.get("authorizedPartI", {})
    td = p1.get("trialDetails", {})
    ids = td.get("clinicalTrialIdentifiers", {})
    info = td.get("trialInformation", {})
    sec = ids.get("secondaryIdentifyingNumbers") or {}

    nct = ((sec.get("nctNumber") or {}).get("number") or "").strip() or None
    m = EUDRACT_RE.search(json.dumps(sec))
    eudract = m.group(1) if m else None

    conds = (info.get("medicalCondition") or {}).get("partIMedicalConditions", [])
    objective = info.get("trialObjective") or {}
    elig = info.get("eligibilityCriteria") or {}
    pop = info.get("populationOfTrialSubjects") or {}
    inc_en, inc_el = _criteria(elig.get("principalInclusionCriteria"), "principalInclusionCriteria")
    exc_en, exc_el = _criteria(elig.get("principalExclusionCriteria"), "principalExclusionCriteria")

    male, female = pop.get("isMaleSubjects"), pop.get("isFemaleSubjects")
    sex = "male" if male and not female else "female" if female and not male else "all"
    groups = [str(g.get("name", "")).lower() for g in pop.get("clinicalTrialGroups", [])]
    healthy = any("healthy" in g for g in groups) if groups else None
    min_age, max_age = _age_range(pop)

    gr = greece_part(full)
    tag, raw = status_tag(full.get("ctStatus"), (gr or {}).get("mscInfo"), today)

    sites = []
    for s in (gr or {}).get("trialSites", []):
        oai = s.get("organisationAddressInfo") or {}
        addr = oai.get("address") or {}
        sites.append(Site(
            name=(oai.get("organisation") or {}).get("name"),
            city=addr.get("city"),
            postcode=addr.get("postcode"),
            regions=site_regions(addr.get("postcode"), addr.get("city")),
            contact_phone=s.get("phone") or oai.get("phone"),
            contact_email=s.get("email") or oai.get("email"),
        ))

    sponsors = p1.get("sponsors", [])
    primary = next((s for s in sponsors if str(s.get("primary")).lower() == "true"), sponsors[0] if sponsors else {})
    contacts = [
        Contact(name=c.get("functionalName"), role="Sponsor public contact",
                phone=c.get("telephone"), email=c.get("functionalEmailAddress"))
        for c in primary.get("publicContacts", [])
    ]

    interventions = []
    for p in p1.get("products", []):
        pdi = p.get("productDictionaryInfo") or {}
        name = pdi.get("prodName") or pdi.get("activeSubstanceName")
        if name and name not in interventions:
            interventions.append(name)

    phase_code = str((info.get("trialCategory") or {}).get("trialPhase") or "")

    return TrialRecord(
        source="ctis",
        source_id=ct,
        nct_id=nct,
        euct_id=ct,
        eudract_id=eudract,
        title_en=ids.get("fullTitle"),
        title_el=_greek(ids.get("fullTitleTranslations")),
        brief_title_en=ids.get("publicTitle") or ids.get("shortTitle"),
        conditions_en=[c["medicalCondition"] for c in conds if c.get("medicalCondition")],
        conditions_el=[g for c in conds if (g := _greek(c.get("medicalConditionTranslations")))],
        summary_en=objective.get("mainObjective"),
        summary_el=_greek(objective.get("mainObjectiveTranslations")),
        inclusion_en=inc_en,
        exclusion_en=exc_en,
        inclusion_el=inc_el,
        exclusion_el=exc_el,
        min_age_years=min_age,
        max_age_years=max_age,
        age_is_approximate=True,
        sex=sex,
        healthy_volunteers=healthy,
        phase=PHASES.get(phase_code, []),
        study_type="INTERVENTIONAL",  # CTIS covers interventional medicinal-product trials only
        interventions=interventions,
        sponsor=(primary.get("organisation") or {}).get("name"),
        status_tag=tag,
        status_raw=raw,
        last_updated=(full.get("publishDate") or "")[:10] or None,
        sites_gr=sites,
        contacts=contacts,
        url=f"https://euclinicaltrials.eu/search-for-clinical-trials/?lang=en&EUCT={ct}",
    )
