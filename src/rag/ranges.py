"""Exact, local retrieval of reviewed MedlinePlus numbers. Never assign flags here."""

import hashlib
import json
import re
import unicodedata
from functools import lru_cache

from src import config
from src.models import RangeReference

DIGEST = "053ec871db9aaabcec2dab5f66f39ba3733af9efb37480a5f78cb32b3e221b15"
NO_RANGE = "No reviewed MedlinePlus range is available for this marker and unit."
RANGE_QUERY = re.compile(
    r"\b(?:medlineplus|reference|ranges?|limits?|bounds?|normal|thresholds?|intervals?)\b",
    re.IGNORECASE,
)


def unit_key(unit):
    # 10^3 per microliter and 10^9 per liter have the same numeric scale.
    # Preserve SI prefixes and powers. Never infer a unit from the marker.
    unit = unit.replace("³", "^3").replace("⁹", "^9")
    key = "".join(unicodedata.normalize("NFKC", unit).replace("μ", "u").split())
    if key in {"mg/dL", "mg/dl", "MG/DL"}:
        return "mg/dL"
    if key in {
        "cells/uL",
        "cells/ul",
        "/uL",
        "/ul",
        "/cumm",
        "cells/mm3",
        "cells/mm^3",
        "/mm3",
        "/mm^3",
    }:
        return "cells/µL"
    if re.fullmatch(r"[x×]?10(?:\^|\*\*)(?:3/u[Ll]|9/[Ll])", key):
        return "10^9/L"
    return None


@lru_cache(maxsize=1)
def index():
    raw = (config.DATA / "ranges.json").read_text(encoding="utf8")
    if hashlib.sha256(raw.encode()).hexdigest() != DIGEST:
        raise ValueError("Reference range data changed. Verify the source snapshot.")
    records = [RangeReference.model_validate(record) for record in json.loads(raw)]
    return {(record.marker, record.unit): record for record in records}


def retrieve_ranges(rows, trace):
    """Only verified public passage identifiers can enter sample telemetry."""
    with trace.step("range-search", "retriever") as stats:
        records = index()
        found = {}
        for row in rows:
            match = records.get((row.marker, unit_key(row.unit)))
            if match:
                found[row.marker] = match
        stats["passages"] = [source for match in found.values() for source in match.sources]
        return found
