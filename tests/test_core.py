import numpy as np
import pytest

from core import bm25, text
from core.embed import quantize
from core.negation import detect
from core.search import Filters, check_filters, notices
from ingest.regions import region_from_city, region_from_postcode, site_regions


# --- regions ------------------------------------------------------------------------------------

@pytest.mark.parametrize("pc,region", [("124 61", "attica"), ("18536", "attica"), ("54636", "central_macedonia"),
                                       ("41 110", "thessaly"), ("71500", "crete"), ("26504", "western_greece"),
                                       ("45500", "epirus"), ("68100", "eastern_macedonia_thrace"),
                                       ("GR-26500", "western_greece"), ("Thiseos 70, Kallithea 176 71", "attica")])
def test_postcodes(pc, region):
    assert region_from_postcode(pc) == region


@pytest.mark.parametrize("city,region", [("Chaïdári", "attica"), ("Haidari", "attica"), ("Νikaia", "attica"),
                                         ("Pátrai", "western_greece"), ("Heraklion, Crete", "crete"),
                                         ("Irakleio Attikis", "attica"), ("Nea Raidestos, Thessaloniki", "central_macedonia"),
                                         ("Αθήνα", "attica"), ("Loannina", "epirus"), ("Alexandroup", "eastern_macedonia_thrace"),
                                         ("Crete", "crete")])
def test_cities(city, region):
    assert region_from_city(city) == region


def test_unknown_and_disagreement():
    assert site_regions(None, "Multiple Locations") == ["unknown"]
    assert site_regions("54642", "Athens") == ["central_macedonia", "attica"]  # data error → keep both


# --- tokenizer ----------------------------------------------------------------------------------

@pytest.mark.parametrize("s,expected", [
    ("HER2-negative", ["her2neg"]), ("HER2 (-)", ["her2neg"]), ("HR+/HER2-", ["hrpos", "her2neg"]),
    ("ER/PR-positive", ["erpos", "prpos"]), ("EGFR-mutant", ["egfrpos"]), ("KRAS wild-type", ["krasneg"]),
    ("PD-L1 positive", ["pdl1pos"]), ("BRCA1/2 mutations", ["brca1pos", "brca2pos"]), ("HER2-low", ["her2low"]),
    ("HER2 status", ["her2", "status"]), ("μετάλλαξη EGFR", ["egfrpos"]), ("HER2 αρνητικός", ["her2neg"]),
    ("triple-negative", ["triplenegative"]), ("criteria met.", ["criteria", "met"]),
])
def test_biomarker_tokens(s, expected):
    assert text.tokenize(s) == expected


def test_greek_accents_and_stemming():
    assert text.tokenize("Καρκίνος") == text.tokenize("καρκινου")


def test_contains_phrase():
    assert text.contains_phrase(["a", "b", "c"], ["b", "c"])
    assert not text.contains_phrase(["a", "b", "c"], ["c", "b"])


# --- negation -----------------------------------------------------------------------------------

def test_negation_english():
    r = detect("62yo woman, HER2-negative breast cancer, no brain metastases, no prior immunotherapy")
    assert r.positive_text == "62yo woman, HER2-negative breast cancer"
    assert r.negated == ["brain metastases", "immunotherapy"]


def test_negation_joined_list_and_terminator():
    r = detect("No diabetes or hypertension but has CKD stage 3.")
    assert r.negated == ["diabetes or hypertension"]
    assert "CKD stage 3" in r.positive_text


def test_negation_greek_and_non_small_cell_is_not_negated():
    r = detect("Άνδρας 60 ετών, μη μικροκυτταρικός καρκίνος πνεύμονα, μη καπνιστής, χωρίς μεταστάσεις")
    assert "μη μικροκυτταρικός καρκίνος πνεύμονα" in r.positive_text
    assert r.negated == ["καπνιστής", "μεταστάσεις"]


def test_biomarker_status_is_not_negation():
    r = detect("αρνητικό για HIV, negative for HER2")
    assert r.negated == [] and "HER2" in r.positive_text


# --- BM25 / quantization ------------------------------------------------------------------------

def test_bm25_global_idf_across_shards():
    a = bm25.build([["lung", "cancer"], ["breast", "cancer"]])
    b = bm25.build([["lung", "nodule"]])
    s = bm25.BM25Shards([a, b])
    scores = s.scores(["lung"])
    assert scores[0][0] > 0 and scores[0][1] == 0 and scores[1][0] > 0
    assert s.idf("cancer") < s.idf("breast")


def test_int8_quantization_preserves_ranking():
    rng = np.random.default_rng(0)
    docs, q = rng.normal(size=(200, 768)).astype(np.float32), rng.normal(size=768).astype(np.float32)
    qi, scales = quantize(docs)
    exact = docs @ q
    approx = (qi.astype(np.float32) @ q) * scales
    assert np.corrcoef(exact, approx)[0, 1] > 0.999
    assert len(set(np.argsort(-exact)[:10]) & set(np.argsort(-approx)[:10])) >= 9


# --- filters & notices --------------------------------------------------------------------------

def trial(**kw):
    base = {"trial_id": "T", "status_tag": "recruiting", "sex": "all", "min_age_years": 18.0, "max_age_years": 75.0,
            "phase": ["3"], "study_type": "INTERVENTIONAL", "sites_gr": [{"regions": ["attica"]}]}
    return {**base, **kw}


def test_age_filter_and_fail_open():
    assert not check_filters(trial(), Filters(age=80))[0]
    ok, flags = check_filters(trial(min_age_years=None, max_age_years=None), Filters(age=80))
    assert ok and "age_unspecified" in flags


def test_region_fail_open_on_unknown():
    assert not check_filters(trial(), Filters(regions=["crete"]))[0]
    ok, flags = check_filters(trial(sites_gr=[{"regions": ["unknown"]}]), Filters(regions=["crete"]))
    assert ok and "region_unknown" in flags


def test_phase_filter_excludes_observational_keeps_missing_interventional():
    assert not check_filters(trial(phase=[], study_type="OBSERVATIONAL"), Filters(phases=["3"]))[0]
    ok, flags = check_filters(trial(phase=[]), Filters(phases=["3"]))
    assert ok and "phase_unspecified" in flags
    assert not check_filters(trial(phase=["2"]), Filters(phases=["3"]))[0]


def test_closed_trials_excluded_by_default():
    assert not check_filters(trial(status_tag="closed"), Filters())[0]


def test_notices_exclusion_and_negation_suppression():
    t = trial(exclusion_en=["Type 2 diabetes mellitus requiring insulin", "Known brain metastases"],
              inclusion_en=["Patients with brain metastases are eligible if treated"])
    ns = notices(t, ["type 2 diabetes", "brain metastases"], negated=["brain metastases"])
    kinds = {(n.kind, n.term) for n in ns}
    assert ("exclusion_mention", "type 2 diabetes") in kinds
    assert ("exclusion_mention", "brain metastases") not in kinds  # negated → no exclusion notice
    assert ("inclusion_mentions_negated", "brain metastases") in kinds


def test_pseudo_negation_is_kept():
    for s in ["severe plaque psoriasis not responding to methotrexate", "asthma not well controlled on ICS",
              "ψωρίαση που δεν ανταποκρίνεται στη μεθοτρεξάτη"]:
        r = detect(s)
        assert r.negated == [] and r.positive_text == s
    assert detect("not responding to methotrexate, no prior biologics").negated == ["biologics"]
