"""Normalized trial record shared by both sources (ClinicalTrials.gov and EU CTIS)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

StatusTag = Literal["recruiting", "not_yet_recruiting", "closed"]
Source = Literal["ctgov", "ctis"]


class Site(BaseModel):
    """A trial site in Greece."""

    name: str | None = None
    city: str | None = None
    postcode: str | None = None
    regions: list[str] = Field(default_factory=list)  # see regions.py; ["unknown"] if unresolved
    status: str | None = None  # source-specific raw site status, if any
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None


class Contact(BaseModel):
    name: str | None = None
    role: str | None = None
    phone: str | None = None
    email: str | None = None


class TrialRecord(BaseModel):
    """One trial from one source, normalized. `merge.py` combines records that are the same trial."""

    source: Source
    source_id: str  # NCT id or EU CT number
    nct_id: str | None = None
    euct_id: str | None = None  # EU CT number (CTIS), e.g. 2025-525048-16-00
    eudract_id: str | None = None  # legacy EudraCT number, e.g. 2019-001234-56

    title_en: str | None = None
    title_el: str | None = None
    brief_title_en: str | None = None
    conditions_en: list[str] = Field(default_factory=list)
    conditions_el: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    summary_en: str | None = None
    summary_el: str | None = None

    # Eligibility: inclusion is embedded/indexed; exclusion is kept apart and only used for warnings.
    inclusion_en: list[str] = Field(default_factory=list)
    exclusion_en: list[str] = Field(default_factory=list)
    inclusion_el: list[str] = Field(default_factory=list)
    exclusion_el: list[str] = Field(default_factory=list)
    eligibility_split_ok: bool = True  # False when free text could not be split into inclusion/exclusion

    min_age_years: float | None = None
    max_age_years: float | None = None
    age_is_approximate: bool = False  # True when derived from CTIS age bands
    sex: Literal["all", "male", "female"] = "all"
    healthy_volunteers: bool | None = None

    phase: list[str] = Field(default_factory=list)  # normalized: "early_1", "1", "2", "3", "4", "na"
    study_type: str | None = None
    interventions: list[str] = Field(default_factory=list)
    sponsor: str | None = None

    status_tag: StatusTag
    status_raw: str  # registry status that produced the tag (Greek-site level when available)
    last_updated: str | None = None  # ISO date of the last registry update

    sites_gr: list[Site] = Field(default_factory=list)
    contacts: list[Contact] = Field(default_factory=list)
    url: str


class MergedTrial(TrialRecord):
    """A trial after merging the ClinicalTrials.gov and CTIS records of the same study."""

    trial_id: str  # NCT id when known, else EU CT number; used in shareable links (#trial=<id>)
    sources: list[Source]
    urls: dict[str, str]  # {"ctgov": ..., "ctis": ...}
    status_by_source: dict[str, str] = Field(default_factory=dict)  # raw status per registry
    status_conflict: bool = False  # registries disagree → UI says "check the official page"
