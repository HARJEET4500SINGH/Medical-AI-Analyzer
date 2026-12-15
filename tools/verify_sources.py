"""Rebuild the reviewed health-topic extracts only from the pinned dataset."""

import hashlib
import json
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


def build():
    records = {}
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
            if r["id"] in {f"med_chunk_{i:06d}" for _, i, *_ in SPANS}:
                records[r["id"]] = r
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


if __name__ == "__main__":
    output = ROOT / "data" / "references.json"
    docs = build()
    output.write_text(json.dumps(docs, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"Verified {len(docs)} extracts")
