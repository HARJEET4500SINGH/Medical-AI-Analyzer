"""Rebuild reviewed definitions and numerical facts from the pinned dataset."""

import hashlib
import json
import re
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
REV = "dda0c4fcc9e74b9660be7fffeb66409b0ae3f2f3"
BASE = f"https://huggingface.co/datasets/joecwales/whiteglove-medical-medlineplus-2025/resolve/{REV}/data"
DIGEST = {
    "train": "0ecfed0f57c6a3700159d6989eae029896d9d8713323b539cb4d6b628ab282e1",
    "validation": "6b1fd7af60d0cdd98421fa529fb08f64a05b284d85da0d9dc42eec49a072de51",
}
# Beginning and end anchors select only reviewed sentences in NLM health topic summaries.
SPANS = [
    ("Hemoglobin", 178, "Hemoglobin is an iron-rich", "rest of the body."),
    ("White blood cells", 360, "White blood cells (WBC)", "your immune system."),
    ("Red blood cells", 360, "Red blood cells (RBC)", "tissues and organs."),
    ("Platelets", 360, "Platelets help blood", "cut or wound."),
    ("Total cholesterol", 605, "Total cholesterol .", "( HDL ) cholesterol."),
    ("LDL cholesterol", 605, "LDL cholesterol. LDL", "blockage in the arteries."),
    ("HDL cholesterol", 605, "HDL cholesterol. HDL", "from your arteries."),
    ("Non-HDL cholesterol", 605, "Non-HDL. This number", "lipoprotein)."),
    ("Triglycerides", 605, "Triglycerides . This", "your blood"),
]


def read_records():
    records = {}
    wanted = {f"med_chunk_{i:06d}" for _, i, *_ in SPANS}
    wanted.update({"med_chunk_000606", "med_chunk_020573", "med_chunk_020585"})
    for split, digest in DIGEST.items():
        path = ROOT / ".local" / (split + ".jsonl")
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            res = httpx.get(f"{BASE}/{path.name}", follow_redirects=True, timeout=120)
            res.raise_for_status()
            if hashlib.sha256(res.content).hexdigest() != digest:
                raise ValueError("Download mismatch")
            path.write_bytes(res.content)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Snapshot mismatch")
        for line in raw.splitlines():
            r = json.loads(line)
            if r["id"] in wanted:
                records[r["id"]] = r
    if records.keys() != wanted:
        raise ValueError("Missing reviewed MedlinePlus chunks")
    return records


def build(records=None):
    records = read_records() if records is None else records
    texts = []
    for marker, n, start, end in SPANS:
        item = records[f"med_chunk_{n:06d}"]
        txt = item["text"]
        offset = txt.index(start)
        excerpt = txt[offset : txt.index(end, offset) + len(end)]
        texts.append(
            {
                "marker": marker,
                "id": item["id"],
                "offset": offset,
                "text": excerpt,
                "url": "https://" + item["path"],
                "revision": REV,
            }
        )
    return texts


def build_ranges(records):
    """Extract only reviewed numeric fields. Every value must have a source offset."""
    results = []

    def add(marker, unit, guidance, spans):
        urls = {records[chunk]["path"] for chunk, _ in spans}
        if len(urls) != 1:
            raise ValueError("Mismatched range sources")
        results.append(
            {
                "marker": marker,
                "unit": unit,
                "guidance": guidance,
                "sources": [f"{chunk}@{offset}" for chunk, offset in spans],
                "url": "https://" + urls.pop(),
                "revision": REV,
            }
        )

    for marker, chunk, cell in [
        ("White blood cells", "med_chunk_020573", "WBCs"),
        ("Platelets", "med_chunk_020585", "platelets"),
    ]:
        text = records[chunk]["text"]
        start = text.index("Normal Results")
        # Both scales are printed by the source. No patient values are converted.
        raw = re.search(rf"([\d,]+) to ([\d,]+) {cell} per microliter", text[start:])
        scaled = re.search(r"([\d.]+) to ([\d.]+) × 10 9 /L", text[start:])
        if not raw or not scaled:
            raise ValueError(f"Check source units for {marker}")
        for m, unit in ((raw, "cells/µL"), (scaled, "10^9/L")):
            add(marker, unit, f"{m[1]}–{m[2]} {unit}", [(chunk, start + m.start())])

    # The women's HDL entry continues across the adjacent source chunks.
    first, second = "med_chunk_000605", "med_chunk_000606"
    left, right = records[first]["text"], records[second]["text"]
    text = left + " " + right
    groups = [
        text.index(title)
        for title in (
            "Anyone age 19 or younger:",
            "Men age 20 or older:",
            "Women age 20 or older:",
            "Triglycerides are not a type of cholesterol",
        )
    ]
    for marker, label in (
        ("Total cholesterol", "Total Cholesterol"),
        ("Non-HDL cholesterol", "Non-HDL"),
        ("LDL cholesterol", "LDL"),
        ("HDL cholesterol", "HDL"),
    ):
        spans, values = [], []
        for i, start in enumerate(groups[:-1]):
            block = text[start : groups[i + 1]]
            pattern = r"Less than (\d+) mg/dL"
            if label == "HDL":
                pattern = (
                    r"More than (\d+) mg/dL"
                    if i == 0
                    else r"Greater than or equal to (\d+) mg/dL is best\. Levels less than (\d+) mg/dL are considered low"
                )
            match = re.search(rf"(?<![-\w]){label} {pattern}", block)
            if not match:
                raise ValueError(f"Missing range for {marker} in group {i}")
            spans.append((first, start + match.start()))
            if start + match.end() > len(left):
                spans.append((second, 0))
            values.append(match.groups())
        youth, men, women = values
        if men[0] != women[0]:
            raise ValueError("Check adult guidance separately")
        if label == "HDL":
            guidance = (
                f"Age 19 or younger >{youth[0]} mg/dL. Age 20 or older ≥{men[0]} mg/dL is listed as best. "
                f"Low HDL in adults aged 20+ is <{men[1]} mg/dL for men and <{women[1]} mg/dL for women."
            )
        else:
            guidance = f"Age 19 or younger <{youth[0]} mg/dL. Age 20 or older <{men[0]} mg/dL."
        add(marker, "mg/dL", guidance, spans)
    tg = re.search(r"normal triglyceride level is below (\d+) mg/dL", right)
    if not tg:
        raise ValueError("Missing triglyceride reference")
    add("Triglycerides", "mg/dL", f"<{tg[1]} mg/dL", [(second, tg.start())])
    return results


if __name__ == "__main__":
    output = ROOT / "data" / "references.json"
    records = read_records()
    docs = build(records)
    ranges = build_ranges(records)
    output.write_text(json.dumps(docs, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    output.with_name("ranges.json").write_text(
        json.dumps(ranges, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(f"Verified {len(docs)} extracts and {len(ranges)} range records")
