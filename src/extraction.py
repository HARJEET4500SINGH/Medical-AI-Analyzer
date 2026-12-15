"""Local extraction for the approved digital training layouts."""

import hashlib
import json
from pathlib import Path

import pdfplumber

from src.config import DATA
from src.flags import make_row


def samples():
    return json.loads((DATA / "manifest.json").read_text(encoding="utf8"))["samples"]


def sample_path(sample):
    entry = samples()[sample]
    path = DATA / "samples" / (sample + ".pdf")
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError("The report has changed. Check the sample manifest.")
    return path


def extract(path: Path):
    rows = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            if not page.chars:
                raise ValueError("This page needs local OCR. No results were inferred.")
            tables = page.extract_tables()
            if not tables:
                raise ValueError("No supported results table on this page.")
            for table in tables:
                if table[0] != ["Marker", "Result", "Unit", "Reference"]:
                    raise ValueError("Review the table headings before interpreting this report.")
                for cells in table[1:]:
                    if len(cells) != 4:
                        raise ValueError("Review this row layout.")
                    name, val, unit, bounds = [(s or "").strip() for s in cells]
                    if not name or any(r.marker == name for r in rows):
                        raise ValueError("Missing or repeated marker. Review the report.")
                    rows.append(make_row(i, name, val, unit, bounds))
    if not rows:
        raise ValueError("This report has no results.")
    return rows


def load_report(sample):
    rows = extract(sample_path(sample))
    if len(rows) != samples()[sample]["row_count"]:
        raise ValueError("Incomplete table. Review the source document.")
    return rows
