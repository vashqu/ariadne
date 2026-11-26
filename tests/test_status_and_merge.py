import datetime as dt

from ingest import normalize_ctgov, normalize_ctis
from ingest.merge import merge_records
from ingest.models import Site, TrialRecord

TODAY = dt.date(2026, 11, 27)


# --- ClinicalTrials.gov -------------------------------------------------------------------------

def test_ctgov_age_parsing():
    assert normalize_ctgov.parse_age("18 Years") == 18.0
    assert normalize_ctgov.parse_age("6 Months") == 0.5
    assert normalize_ctgov.parse_age(None) is None


def test_ctgov_greek_site_status_wins():
    assert normalize_ctgov.status_tag("RECRUITING", ["COMPLETED"])[0] == "closed"
    assert normalize_ctgov.status_tag("RECRUITING", ["NOT_YET_RECRUITING", None])[0] == "not_yet_recruiting"
    assert normalize_ctgov.status_tag("RECRUITING", ["COMPLETED", "RECRUITING"])[0] == "recruiting"


def test_ctgov_overall_closed_overrides_stale_site_status():
    assert normalize_ctgov.status_tag("COMPLETED", ["RECRUITING"])[0] == "closed"


def test_ctgov_no_site_status_uses_overall():
    assert normalize_ctgov.status_tag("NOT_YET_RECRUITING", [None]) == ("not_yet_recruiting", "NOT_YET_RECRUITING")


def test_ctgov_ignores_greece_new_york():
    study = {"protocolSection": {"contactsLocationsModule": {"locations": [{"city": "Greece", "country": "United States"}]}}}
    from ingest.fetch_ctgov import has_greek_site
    assert not has_greek_site(study)


# --- CTIS ---------------------------------------------------------------------------------------

def msc(status, started=False, periods=None):
    return {"trialStatus": status, "hasRecruitmentStarted": started, "trialRecruitmentPeriod": periods or []}


def test_ctis_status_mapping():
    st = normalize_ctis.status_tag
    assert st("Authorised", msc("Authorised", True, [{"recruitmentStartDate": "2026-01-01"}]), TODAY)[0] == "recruiting"
    assert st("Authorised", msc("Authorised", False), TODAY)[0] == "not_yet_recruiting"
    assert st("Authorised", msc("Authorised", True, [{"recruitmentEndDate": "2026-10-30"}]), TODAY)[0] == "closed"
    assert st("Authorised", msc("Authorised", True, [{"recruitmentEndDate": "2027-10-30"}]), TODAY)[0] == "recruiting"
    assert st("Ended", msc("Authorised", True), TODAY)[0] == "closed"
    assert st("Authorised", msc("Halted"), TODAY)[0] == "closed"
    # Trial-level "Under evaluation" (e.g. a modification) but authorised and recruiting in Greece.
    assert st("Under evaluation", msc("Authorised", True), TODAY)[0] == "recruiting"


def test_ctis_age_bands():
    pop = {"ageRanges": [{"ageRangeCategoryCode": "3"}, {"ageRangeCategoryCode": "4"}]}
    assert normalize_ctis._age_range(pop) == (18.0, None)
    assert normalize_ctis._age_range({"ageRanges": [{"ageRangeCategoryCode": "2"}]}) == (0.0, 17.999)


def test_ctis_greek_translation_pick():
    tr = [{"language": 10, "attributeTranslation": "Bonjour"}, {"language": "5", "attributeTranslation": "Γεια"}]
    assert normalize_ctis._greek(tr) == "Γεια"


def test_ctis_criteria_strip_numbering():
    items = [{"number": 2, "k": "2. Second"}, {"number": 1, "k": "1/First", "kTranslations": [{"language": 5, "attributeTranslation": "1/Πρώτο"}]}]
    en, el = normalize_ctis._criteria(items, "k")
    assert en == ["First", "Second"] and el == ["Πρώτο"]


# --- merge --------------------------------------------------------------------------------------

def rec(**kw):
    base = dict(status_tag="recruiting", status_raw="x", url="u")
    return TrialRecord(**{**base, **kw})


def test_merge_by_nct_keeps_ctgov_english_adds_greek():
    g = rec(source="ctgov", source_id="NCT1", nct_id="NCT1", summary_en="long EN", last_updated="2026-01-01",
            sites_gr=[Site(name="Attikon Hospital", city="Athens")], url="g")
    c = rec(source="ctis", source_id="2025-1", euct_id="2025-1", nct_id="NCT1", title_el="Τίτλος",
            inclusion_el=["Ενήλικες"], status_tag="closed", last_updated="2026-06-01",
            sites_gr=[Site(name="ATTIKON hospital", city="athens"), Site(name="AHEPA", city="Thessaloniki")], url="c")
    [m] = merge_records([g], [c])
    assert m.trial_id == "NCT1" and m.sources == ["ctgov", "ctis"]
    assert m.summary_en == "long EN" and m.title_el == "Τίτλος" and m.euct_id == "2025-1"
    assert m.status_tag == "closed" and m.status_conflict  # explicit closed wins
    assert len(m.sites_gr) == 2  # duplicate Attikon removed
    assert m.urls == {"ctgov": "g", "ctis": "c"}


def test_merge_closed_wins_even_if_other_registry_is_newer():
    g = rec(source="ctgov", source_id="NCT5", nct_id="NCT5", status_tag="closed", status_raw="ACTIVE_NOT_RECRUITING",
            last_updated="2025-01-01")
    c = rec(source="ctis", source_id="2023-5", euct_id="2023-5", nct_id="NCT5", status_tag="recruiting",
            last_updated="2026-06-01")
    [m] = merge_records([g], [c])
    assert m.status_tag == "closed" and m.status_raw == "ACTIVE_NOT_RECRUITING"


def test_merge_open_statuses_newer_wins():
    g = rec(source="ctgov", source_id="NCT6", nct_id="NCT6", status_tag="not_yet_recruiting", last_updated="2025-01-01")
    c = rec(source="ctis", source_id="2023-6", euct_id="2023-6", nct_id="NCT6", status_tag="recruiting",
            last_updated="2026-06-01")
    assert merge_records([g], [c])[0].status_tag == "recruiting"


def test_ctis_item_cleanup():
    assert normalize_ctis._clean_item("•\tΤεκμηριωμένο πολλαπλό\n μυέλωμα") == "Τεκμηριωμένο πολλαπλό μυέλωμα"


def test_merge_by_euct_number_from_ctgov_secondary_id():
    g = rec(source="ctgov", source_id="NCT2", nct_id="NCT2", euct_id="2024-500001-11-00")
    c = rec(source="ctis", source_id="2024-500001-11-00", euct_id="2024-500001-11-00")
    assert len(merge_records([g], [c])) == 1


def test_two_eu_applications_sharing_one_nct_get_unique_ids():
    g = rec(source="ctgov", source_id="NCT4", nct_id="NCT4")
    c1 = rec(source="ctis", source_id="2024-1", euct_id="2024-1", nct_id="NCT4")
    c2 = rec(source="ctis", source_id="2024-2", euct_id="2024-2", nct_id="NCT4")
    merged = merge_records([g], [c1, c2])
    assert sorted(m.trial_id for m in merged) == ["2024-2", "NCT4"]


def test_unmatched_records_stay_separate():
    g = rec(source="ctgov", source_id="NCT3", nct_id="NCT3")
    c = rec(source="ctis", source_id="2024-9", euct_id="2024-9")
    merged = merge_records([g], [c])
    assert sorted(m.trial_id for m in merged) == ["2024-9", "NCT3"]
