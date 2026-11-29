import json

from core import glossary
from core.demographics import age_sex, region_from_text
from core.parse import parse, positive_text, profile_queries
from core.schema import SCHEMA_PATH, PatientProfile, llm_schema
from core.translate import OllamaUnavailable

# --- glossary ---


def test_glossary_expands_and_hints():
    text = "Α 55 ετών, ΣΔ2, ΔΜΣ 36, ΑΥ, ΔΛ."
    hits = glossary.find(text)
    assert [h.abbr for h in hits] == ["ΣΔ2", "ΔΜΣ", "ΑΥ", "ΔΛ"]
    assert glossary.expand(text, hits) == ("Α 55 ετών, σακχαρώδης διαβήτης τύπου 2, δείκτης μάζας σώματος 36, "
                                           "αρτηριακή υπέρταση, δυσλιπιδαιμία.")
    assert "ΑΥ = αρτηριακή υπέρταση = hypertension" in glossary.hints(hits)


def test_glossary_longest_match_and_ambiguity():
    hits = glossary.find("Γ 45 ετών, ΥΔ-ΠΣ, και ΚΑ με ΚΕ 30%")
    by = {h.abbr: h for h in hits}
    assert by["ΥΔ-ΠΣ"].reading.english == "relapsing-remitting multiple sclerosis"
    assert by["ΚΑ"].reading is None and len(by["ΚΑ"].options) == 2  # heart failure / family history
    assert "ΚΑ" in glossary.expand("ΚΑ με ΚΕ 30%", glossary.find("ΚΑ με ΚΕ 30%"))  # ambiguous: left for Opus-MT


def test_glossary_before_number_rule():
    vitals = {h.abbr: h.reading for h in glossary.find("ΑΠ 150/85, ΣΦ 115, ΑΣ 15, Ca 9.2")}
    assert vitals["ΑΣ"].english == "respiratory rate" and vitals["Ca"].english == "calcium"
    disease = glossary.find("Ca μαστού")
    assert disease[0].reading.english == "cancer"
    assert glossary.find("ιστορικό ΑΣ")[0].reading is None  # ankylosing spondylitis or aortic stenosis


def test_glossary_whole_words_only_and_latin_lookalikes():
    assert glossary.find("Μα δεν είναι") == []  # lowercase words never match
    assert glossary.find("ΣΔ2x") == []
    assert [h.abbr for h in glossary.find("Ασθενής με AY και ΧΑΠ")] == ["ΑΥ", "ΧΑΠ"]  # Latin A, Y typed


# --- demographics ---


def test_bare_age_and_relatives():
    assert age_sex("Έχω ελκώδη κολίτιδα από τα 25 μου, τώρα είμαι 34, και δεν έχω βελτίωση")[0] == 34.0
    assert age_sex("Η γιαγιά μου είναι 76 και τον τελευταίο χρόνο ξεχνάει") == (76.0, "female")
    assert age_sex("Ο άντρας μου έπαθε εγκεφαλικό. Είναι 63 χρονών") == (63.0, "male")
    assert age_sex("HbA1c είναι 8,4%")[0] is None
    assert age_sex("I'm 52 and have fibromyalgia") == (52.0, None)


def test_region_from_text_needs_a_lives_in_cue():
    assert region_from_text("Μένουμε στη Θεσσαλονίκη.") == "central_macedonia"
    assert region_from_text("Είμαι 41 χρονών και μένω στο Ηράκλειο.") == "crete"
    assert region_from_text("Μένω στην Πάτρα.") == "western_greece"
    assert region_from_text("We live in Athens") == "attica"
    assert region_from_text("Έχει πόνο στο δράμα της ζωής του") is None  # a city name as an ordinary word


# --- schema ---


def test_schema_file_in_sync():
    assert json.loads(SCHEMA_PATH.read_text()) == PatientProfile.model_json_schema(), "run: python -m core.schema"
    assert "region" not in llm_schema()["properties"]


# --- parse (fake LLM, no Ollama needed) ---

GOOD = {"text_en": "71-year-old female with heart failure", "age": 71, "sex": "female", "conditions": ["heart failure"],
        "biomarkers": ["ejection fraction 30%"], "stage": "NYHA III", "ecog": None, "prior_treatments": [],
        "prior_lines": None, "negated": ["brain metastases"]}


def test_parse_llm_keeps_regex_sex_and_glossary_hints():
    seen = {}

    def llm(system, user, schema, retry):
        seen["system"] = system
        return "```json\n" + json.dumps(GOOD) + "\n```"

    r = parse("Α 71 ετών, ΚΑ με ΚΕ 30%, NYHA III.", llm=llm)
    assert r.mode == "llm" and r.profile.sex == "male" and r.sources["sex"] == "regex"  # translation said female
    assert r.profile.conditions == ["heart failure"] and r.profile.stage == "NYHA III"
    assert "Α = άνδρας (man)" in seen["system"] and "ΚΕ = κλάσμα εξώθησης" in seen["system"]


def test_parse_llm_fills_sex_when_regex_cannot():
    out = {**GOOD, "sex": "female", "age": None}
    r = parse("Μου βρήκαν καρκίνο στις ωοθήκες.", llm=lambda *a: json.dumps(out))
    assert r.profile.sex == "female" and r.sources["sex"] == "llm"


def test_parse_retries_invalid_json_then_falls_back():
    calls = []

    def flaky(system, user, schema, retry):
        calls.append(retry)
        return "not json" if len(calls) == 1 else json.dumps(GOOD)

    assert parse("Γ 50 ετών, ΧΑΠ.", llm=flaky).mode == "llm" and len(calls) == 2 and calls[1]

    r = parse("Γ 50 ετών, ΧΑΠ, χωρίς πυρετό.", llm=lambda *a: "{broken", translate=lambda t: "50-year-old, COPD, no fever.")
    assert r.mode == "no-llm" and "invalid" in r.notes[0]
    assert r.profile.negated == ["fever"] and r.profile.age == 50.0 and r.profile.sex == "female"


def test_parse_without_ollama_uses_no_llm_mode_and_glossary():
    seen = {}

    def down(*a):
        raise OllamaUnavailable("not running")

    def opus(text):
        seen["input"] = text
        return "translated"

    r = parse("Α 64 ετών, ΜΜΚΠ σταδίου IV.", llm=down, translate=opus)
    assert r.mode == "no-llm" and "unavailable" in r.notes[0]
    assert "μη μικροκυτταρικός καρκίνος του πνεύμονα" in seen["input"]


def test_english_input_is_not_translated():
    r = parse("62 year old woman with HER2-negative breast cancer, no brain metastases", use_llm=False,
              translate=lambda t: 1 / 0)
    assert r.language == "en" and r.profile.text_en.startswith("62 year old") and r.profile.negated == ["brain metastases"]


def test_positive_text_and_queries():
    p = PatientProfile(text_en="64-year-old man with NSCLC, no brain metastases. Progressed on osimertinib after a year.",
                       conditions=["non-small cell lung cancer"], biomarkers=["EGFR exon 19 deletion"],
                       negated=["brain metastases"])
    assert "brain" not in positive_text(p, "llm") and "brain" not in positive_text(p, "rule")
    assert "brain" in positive_text(p, "none")
    q = profile_queries(p, extra="fields", negation="llm")
    assert q[1:] == ["non-small cell lung cancer", "EGFR exon 19 deletion"]
    assert len(profile_queries(p, extra="sentences")) == 3


# --- eval helpers ---


def test_gold_labels_parse():
    from evals.run_parse import load_gold

    gold = load_gold()
    assert len(gold) == 156
    assert gold["gq03"]["prior_lines"] == 3 and gold["gq03"]["sex"] == "male"
    assert abs(gold["2021-39"]["age"] - 3 / 365) < 1e-9  # "3 days"
    assert "brain metastases" in gold["gq16"]["negated"] and gold["gq16"]["ecog"] == 1


def test_list_matching_by_word_overlap():
    from evals.run_parse import list_counts

    pred = ["HER2-negative", "bone metastases from breast cancer", "fatigue"]
    gold = ["metastatic breast cancer", "bone metastases", "HER2-negative"]
    ok_pred, n_pred, found, n_gold = list_counts(pred, gold)
    assert (n_pred, n_gold) == (3, 3) and found == 3 and ok_pred == 2  # "fatigue" matches no label


def test_stage_scoring_roman_numerals_and_classes():
    from evals.run_parse import _scalar

    assert _scalar("1B", "IB", "stage")[0] and _scalar("I", "Hoehn-Yahr stage I", "stage")[0]
    assert _scalar("NYHA III", "NYHA III; CKD stage 3", "stage")[0]
    assert _scalar("metastatic", "metastatic (lymph nodes, adrenal glands)", "stage")[0]
    assert not _scalar("IIa", "class IV", "stage")[0] and not _scalar("IV", "metastatic", "stage")[0]


def test_negation_union_skips_overlaps():
    from evals.run_parse import union

    assert union(["brain metastases"], ["metastases", "fever"]) == ["brain metastases", "fever"]


def test_stage_items_move_out_of_biomarkers():
    out = {**GOOD, "biomarkers": ["ejection fraction 30%", "NYHA III"], "stage": None, "conditions": ["heart failure", "stage 3"]}
    p = parse("Α 71 ετών, ΚΑ με ΚΕ 30%, NYHA III.", llm=lambda *a: json.dumps(out)).profile
    assert p.stage == "NYHA III; stage 3" and p.biomarkers == ["ejection fraction 30%"] and p.conditions == ["heart failure"]
