from typing import Literal

from pydantic import BaseModel, ConfigDict

# Only these canonical names may enter remote retrieval. Never use PDF text as a prompt.
ALIASES = {
    "Hemoglobin": ("hemoglobin", "hgb", "hb", "haemoglobin"),
    "Hematocrit": ("hematocrit", "hct", "haematocrit", "packed cell volume", "pcv"),
    "White blood cells": (
        "wbc",
        "white blood cells",
        "white blood cell count",
        "leukocytes",
        "leucocytes",
        "total leukocyte count",
        "total leucocyte count",
        "tlc",
        "wbc count",
    ),
    "Red blood cells": (
        "rbc",
        "red blood cells",
        "red blood cell count",
        "erythrocytes",
        "rbc count",
        "total rbc count",
    ),
    "Platelets": ("platelets", "plt", "platelet count"),
    "MCV": ("mcv", "mean corpuscular volume"),
    "RDW": ("rdw", "red cell distribution width", "rdw-cv"),
    "RDW-SD": ("rdw-sd", "rdw sd"),
    "MCH": ("mch", "mean corpuscular hemoglobin", "mean corpuscular haemoglobin"),
    "MCHC": (
        "mchc",
        "mean corpuscular hemoglobin concentration",
        "mean corpuscular haemoglobin concentration",
    ),
    "MPV": ("mpv", "mean platelet volume"),
    "Neutrophils": ("neutrophils", "neut"),
    "Lymphocytes": ("lymphocytes", "lymph"),
    "Monocytes": ("monocytes", "mono"),
    "Eosinophils": ("eosinophils", "eos"),
    "Basophils": ("basophils", "baso"),
    "Absolute neutrophils": ("absolute neutrophils", "absolute neutrophil count", "anc"),
    "Absolute lymphocytes": ("absolute lymphocytes", "absolute lymphocyte count", "alc"),
    "Absolute monocytes": ("absolute monocytes", "absolute monocyte count"),
    "Absolute eosinophils": ("absolute eosinophils", "absolute eosinophil count", "aec"),
    "Absolute basophils": ("absolute basophils", "absolute basophil count"),
    "VLDL cholesterol": ("vldl", "vldl cholesterol", "vldl-c"),
    "Cholesterol/HDL ratio": (
        "cholesterol/hdl ratio",
        "cholesterol hdl ratio",
        "total cholesterol hdl ratio",
        "tc hdl ratio",
    ),
    "LDL/HDL ratio": ("ldl/hdl ratio", "ldl hdl ratio"),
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


class RangeReference(BaseModel):
    model_config = ConfigDict(frozen=True)
    marker: str
    unit: str
    guidance: str
    sources: tuple[str, ...]
    url: str
    revision: str


class Answer(BaseModel):
    kind: str
    text: str
    sources: list[str] = []
    range_reference: RangeReference | None = None
