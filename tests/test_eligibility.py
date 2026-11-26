from ingest.eligibility import split_eligibility


def test_standard_headers_and_bullets():
    text = "Inclusion Criteria:\n\n* Age ≥18 years\n* Diagnosis of COPD\n\nExclusion Criteria:\n\n* Asthma\n* Pregnancy"
    e = split_eligibility(text)
    assert e.split_ok
    assert e.inclusion == ["Age ≥18 years", "Diagnosis of COPD"]
    assert e.exclusion == ["Asthma", "Pregnancy"]


def test_markdown_escapes_are_removed():
    e = split_eligibility("Inclusion Criteria:\n\n* Age \\>65 years\n\nExclusion Criteria:\n\n* GFR \\<30")
    assert e.inclusion == ["Age >65 years"]
    assert e.exclusion == ["GFR <30"]


def test_nested_bullets_join_parent_item():
    text = "Inclusion Criteria:\n\n* Adequate organ function:\n\n  * ANC ≥1.5\n  * Platelets ≥100\n\nExclusion Criteria:\n\n* None of the above"
    e = split_eligibility(text)
    assert e.inclusion == ["Adequate organ function:; ANC ≥1.5; Platelets ≥100"]


def test_key_and_main_qualifiers():
    e = split_eligibility("Key Inclusion Criteria:\n* A\n\nMain Exclusion Criteria:\n* B")
    assert (e.inclusion, e.exclusion) == (["A"], ["B"])


def test_inline_header_content():
    e = split_eligibility("Inclusion Criteria:Uncomplicated cholelithiasis\nExclusion Criteria: Cholecystitis")
    assert e.inclusion == ["Uncomplicated cholelithiasis"]
    assert e.exclusion == ["Cholecystitis"]


def test_header_glued_to_previous_line():
    e = split_eligibility("Inclusion Criteria:\n* 1 psoriatic skin lesion. Exclusion Criteria:\n* Pregnancy")
    assert e.inclusion == ["1 psoriatic skin lesion."]
    assert e.exclusion == ["Pregnancy"]


def test_exclusion_none_is_dropped():
    e = split_eligibility("Inclusion Criteria:\n* Adults\n\nExclusion Criteria: None")
    assert e.exclusion == []


def test_protocol_note_is_not_an_item():
    text = "Inclusion Criteria:\n* Adults\n* Other protocol-defined inclusion/exclusion criteria may apply\n\nExclusion Criteria:\n* Pregnancy"
    assert split_eligibility(text).inclusion == ["Adults"]


def test_preamble_before_only_exclusion_header_is_inclusion():
    e = split_eligibility("Adults with type 2 diabetes.\n\nExclusion Criteria:\n* Type 1 diabetes")
    assert e.inclusion == ["Adults with type 2 diabetes."]
    assert e.exclusion == ["Type 1 diabetes"]


def test_unsplittable_text_never_lands_in_inclusion():
    # No headers but mentions exclusions → refuse to guess (inclusion is embedded, exclusions must not be).
    e = split_eligibility("Patients with X. Patients with Y are excluded.")
    assert not e.split_ok
    assert e.inclusion == []


def test_headerless_text_without_exclusions_is_inclusion():
    e = split_eligibility("Healthy adults aged 18-45")
    assert e.split_ok and e.inclusion == ["Healthy adults aged 18-45"]
