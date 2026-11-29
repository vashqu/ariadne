"""PatientProfile: the structured form of a patient description (DESIGN §5). Single source of truth.

`python -m core.schema` writes core/schema.json, used by the browser (step 6). The LLM gets `llm_schema()`, the
same fields minus `region`, which always comes from the city dictionary.
Every field defaults to empty: anything the user didn't state stays out. The fields only pre-fill the form, and the
user confirms them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.json"
NOT_FROM_LLM = {"region"}


class PatientProfile(BaseModel):
    text_en: str = Field("", description="Faithful English translation of the whole description (a copy if already English)")
    age: float | None = Field(None, ge=0, le=120, description="Age in years, if stated")
    sex: Literal["male", "female"] | None = Field(None, description="Only if stated")
    region: str | None = Field(None, description="Greek region id (ingest.regions), from the city dictionary")
    conditions: list[str] = Field(default_factory=list, description="Diagnoses, comorbidities, relevant exposures")
    biomarkers: list[str] = Field(default_factory=list, description="e.g. HER2-negative, EGFR exon 19 deletion, HbA1c 8.4%")
    stage: str | None = Field(None, description="Cancer stage or disease class, e.g. IV, NYHA III")
    ecog: int | None = Field(None, ge=0, le=5, description="ECOG performance status, if stated")
    prior_treatments: list[str] = Field(default_factory=list, description="Drugs, surgery, radiotherapy, transplants received")
    prior_lines: int | None = Field(None, ge=0, le=30, description="Number of prior lines of therapy, if stated")
    negated: list[str] = Field(default_factory=list, description="Findings stated as absent, e.g. brain metastases")


def llm_schema() -> dict:
    schema = PatientProfile.model_json_schema()
    for name in NOT_FROM_LLM:
        schema["properties"].pop(name)
    schema["required"] = list(schema["properties"])  # the model must emit every key (empty when not stated)
    return schema


def write_schema(path: Path = SCHEMA_PATH) -> None:
    path.write_text(json.dumps(PatientProfile.model_json_schema(), ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    write_schema()
    print(f"wrote {SCHEMA_PATH}")
