"""Use only the reference on this row. Refuse ambiguous comparisons."""

import re
from decimal import Decimal

from src.models import Row

NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"


def numeric(s):
    return Decimal(s.replace(",", ""))


def classify(value: str, bounds: str, unit: str):
    if not re.fullmatch(NUMBER, value):
        return "Unclassified", "The value is missing, qualified or unclear."
    if not unit or unit in ("-", "?"):
        return "Unclassified", "No reliable unit is printed."
    x = numeric(value)
    b = bounds.replace("–", "-").replace("−", "-").replace("≤", "<=").replace("≥", ">=").strip()
    if m := re.fullmatch(rf"({NUMBER})\s*(?:-|to)\s*({NUMBER})", b):
        low, high = map(numeric, m.groups())
        if high <= low:
            return "Unclassified", "The printed interval is unclear."
        if x < low:
            return "Low", f"{value} is below the lower limit of {m[1]} {unit}."
        if x > high:
            return "High", f"{value} is above the upper limit of {m[2]} {unit}."
        return "Normal", f"{value} falls within the printed interval of {bounds} {unit}."
    if m := re.fullmatch(rf"(<=|>=|<|>)\s*({NUMBER})", b):
        limit = numeric(m[2])
        ok = {"<": x < limit, ">": x > limit, "<=": x <= limit, ">=": x >= limit}[m[1]]
        status = "Normal" if ok else ("Low" if m[1].startswith(">") else "High")
        return (
            status,
            f"{value} {unit} {'meets' if ok else 'does not meet'} the printed rule {bounds}.",
        )
    return "Unclassified", "The report provides no clear, matching reference range."


def make_row(page, marker, value, unit, bounds):
    flag, reason = classify(value, bounds, unit)
    return Row(
        page=page, marker=marker, value=value, unit=unit, bounds=bounds, flag=flag, reason=reason
    )
