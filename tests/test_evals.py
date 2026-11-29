import math

from evals import metrics
from core.demographics import age_sex
from evals.run_eval import load_greek
from core.translate import split_sentences as _split_sentences


def test_ndcg_perfect_and_empty():
    judged = {"a": 2, "b": 1, "c": 0}
    assert metrics.ndcg(["a", "b", "c"], judged) == 1.0
    assert metrics.ndcg(["c", "x"], judged) == 0.0
    assert metrics.ndcg(["a"], {}) == 0.0


def test_ndcg_order_matters():
    judged = {"a": 2, "b": 1}
    assert metrics.ndcg(["b", "a"], judged) < metrics.ndcg(["a", "b"], judged)


def test_precision_and_recall_count_eligible_only():
    judged = {"a": 2, "b": 1, "c": 2}
    assert metrics.precision(["a", "b"], judged, k=2) == 0.5
    assert metrics.recall(["a", "b"], judged) == 0.5
    assert metrics.recall(["a"], {"a": 1}) is None  # no eligible trials: left out of the average


def test_mean_skips_none():
    assert metrics.mean([1.0, None, 0.0]) == 0.5
    assert math.isnan(metrics.mean([None]))


def test_paired_bootstrap_detects_consistent_gain():
    a = [0.1 * (i % 5) for i in range(50)]
    b = [x + 0.1 for x in a]
    d, lo, hi = metrics.paired_bootstrap(a, b)
    assert abs(d - 0.1) < 1e-9 and lo > 0


def test_chrf():
    assert metrics.chrf("breast cancer", "breast cancer") == 100.0
    assert metrics.chrf("", "breast cancer") == 0.0
    assert 0 < metrics.chrf("breast carcinoma", "breast cancer") < 100


def test_term_preservation():
    assert metrics.term_preservation("HER2-negative breast cancer", ["her2neg", "breast"]) == 1.0
    assert metrics.term_preservation("breast cancer", ["her2neg", "breast"]) == 0.5
    assert metrics.term_preservation("x", []) is None


def test_age_sex_from_trec_styles():
    assert age_sex("Patient is a 45-year-old man with a history of") == (45.0, "male")
    assert age_sex("48 M with a h/o HTN") == (48.0, "male")
    assert age_sex("74M hx of CAD") == (74.0, "male")
    assert age_sex("Pt is a 22yo F otherwise healthy") == (22.0, "female")
    assert age_sex("A 32 yo woman who presents") == (32.0, "female")
    assert age_sex("A 5 months old male brought to") == (5 / 12, "male")
    assert age_sex("70 y/o with COPD") == (70.0, None)


def test_long_sentences_are_split_for_translation():
    long = "Ιστορικό: " + ", ".join(f"νόσος {i}" for i in range(60)) + "."
    parts = _split_sentences("Πρώτη πρόταση. " + long)
    assert parts[0] == "Πρώτη πρόταση."
    assert all(len(p.split()) <= 41 for p in parts)
    assert " ".join(parts[1:]) == long


def test_greek_topics_file_parses():
    drafts = load_greek(include_drafts=True)
    assert len(drafts) == 125
    assert all(not v.startswith(">") and "Patient" not in v[:20] for v in drafts.values())


def test_age_sex_greek():
    assert age_sex("Άνδρας 45 ετών με ιστορικό αναπλαστικού αστροκυτώματος") == (45.0, "male")
    assert age_sex("Γυναίκα 32 ετών που προσέρχεται") == (32.0, "female")
    assert age_sex("Άρρεν βρέφος 5 μηνών προσήλθε") == (5 / 12, "male")
    assert age_sex("Η ασθενής είναι κορίτσι 15 ετών") == (15.0, "female")
    assert age_sex("A 43-year-old woman, gravida 3 para 3, comes in. Urine β-hCG is negative.") == (43.0, "female")


def test_age_sex_greek_clinician_and_relatives():
    assert age_sex("Α 64 ετών, ΜΜΚΠ σταδίου IV") == (64.0, "male")
    assert age_sex("Γ 58 ετών, μεταστατικό Ca μαστού") == (58.0, "female")
    assert age_sex("Η μητέρα μου είναι 68 χρονών και έχει καρκίνο") == (68.0, "female")
    assert age_sex("Ο πατέρας μου είναι 72 χρονών") == (72.0, "male")
