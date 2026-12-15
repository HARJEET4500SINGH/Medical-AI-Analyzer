from typing import Literal

from pydantic import BaseModel, ConfigDict

# Only these canonical names may enter remote retrieval. Never use PDF text as a prompt.
ALIASES = {
    "Hemoglobin": ("hemoglobin", "hgb", "hb", "haemoglobin"),
    "Hematocrit": ("hematocrit", "hct", "haematocrit"),
    "White blood cells": ("wbc", "white blood cells", "white blood cell count", "leukocytes"),
    "Red blood cells": ("rbc", "red blood cells", "red blood cell count", "erythrocytes"),
    "Platelets": ("platelets", "plt", "platelet count"),
    "MCV": ("mcv", "mean corpuscular volume"),
    "RDW": ("rdw", "red cell distribution width"),
    "Total cholesterol": ("total cholesterol", "cholesterol total"),
    "LDL cholesterol": ("ldl", "ldl cholesterol", "ldl-c"),
    "HDL cholesterol": ("hdl", "hdl cholesterol", "hdl-c"),
    "Triglycerides": ("triglycerides", "triglyceride", "tg"),
    "Non-HDL cholesterol": ("non-hdl cholesterol", "non-hdl", "non hdl cholesterol"),
}


class Row(BaseModel):
    model_config = ConfigDict(frozen=True)
    page: int
    marker: str
    value: str
    unit: str
    bounds: str
    flag: Literal["Normal", "Low", "High", "Unclassified"]
    reason: str


class Answer(BaseModel):
    kind: str
    text: str
    sources: list[str] = []
