"""Rebuild only the fictional training PDFs. Evaluation labels are maintained separately."""

import hashlib
import json
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CBC = [
    ("Hemoglobin", "g/dL", "12.0 - 16.0"),
    ("Hematocrit", "%", "36 - 46"),
    ("White blood cells", "10^3/uL", "4.0 - 11.0"),
    ("Red blood cells", "10^6/uL", "4.0 - 5.5"),
    ("Platelets", "10^3/uL", "150 - 400"),
    ("MCV", "fL", "80 - 100"),
    ("RDW", "%", "11 - 15"),
]
LIPID = [
    (m, "mg/dL", b)
    for m, b in [
        ("Total cholesterol", "< 200"),
        ("LDL cholesterol", "< 100"),
        ("HDL cholesterol", ">= 40"),
        ("Triglycerides", "< 150"),
        ("Non-HDL cholesterol", "< 130"),
    ]
]
REPORTS = [
    ("CBC-01", CBC, ["11.2", "38", "7.1", "4.2", "428", "87", "13"], {}),
    ("CBC-02", CBC, ["12.0", "46", "4.0", "5.5", "150", "100", "11"], {}),
    ("CBC-03", CBC, ["14.1", "40", "12.4", "3.8", "236", "75", "13"], {"RDW": ""}),
    ("LIP-01", LIPID, ["228", "152", "44", "160", "184"], {}),
    ("LIP-02", LIPID, ["163", "99", "40", "120", "123"], {}),
    ("LIP-03", LIPID, ["200", "132", "38", "150", "162"], {"Non-HDL cholesterol": "See note"}),
]


def draw(path, code, fields, values, overrides):
    c = Canvas(str(path), pagesize=(595, 842), invariant=True)
    c.setTitle("Synthetic teaching report " + code)

    def label(x, y, txt, size=11, color="#193149", bold=False):
        c.setFillColor(HexColor(color))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, txt)

    c.setFillColor(HexColor("#123548"))
    c.rect(0, 737, 595, 105, fill=1, stroke=0)
    label(44, 800, "LAB NOTES     /     TEACHING COLLECTION", 11, "#91E3D0", True)
    label(44, 763, "Synthetic report", 25, "#FFFFFF", True)
    label(477, 765, code, 14, "#FFFFFF", True)
    label(
        44, 687, "Complete blood count" if code.startswith("CBC") else "Lipid panel", 21, bold=True
    )
    label(
        44,
        661,
        "Fictional values and reference limits for software testing only. No patient data.",
        11,
    )
    cols = [44, 234, 319, 416, 551]
    rows = [("Marker", "Result", "Unit", "Reference")] + [
        (m, v, u, overrides.get(m, b)) for (m, u, b), v in zip(fields, values, strict=True)
    ]
    for i, row in enumerate(rows):
        y = 626 - i * 38
        c.setFillColor(HexColor("#D7EFEA" if i == 0 else "#FFFFFF" if i % 2 else "#F5F8FA"))
        c.rect(44, y - 38, 507, 38, fill=1, stroke=0)
        for x, t in zip(cols, row):
            label(x + 10, y - 23, t, 11, bold=i == 0)
    c.setStrokeColor(HexColor("#B9CBD2"))
    for x in cols:
        c.line(x, 626, x, 626 - 38 * len(rows))
    for i in range(len(rows) + 1):
        c.line(44, 626 - 38 * i, 551, 626 - 38 * i)
    label(44, 263, "Reading this sample", 13, bold=True)
    label(
        44,
        239,
        "The printed limits apply only to this example. Blank or unclear limits are intentional.",
    )
    label(
        44,
        221,
        "Use only the limits in the same row. A dash between numbers includes both endpoints.",
    )
    label(44, 57, "SYNTHETIC   /   NOT FOR CLINICAL USE", 10, "#14675F", True)
    label(495, 57, "1  of  1", 10)
    c.save()


if __name__ == "__main__":
    (DATA / "samples").mkdir(parents=True, exist_ok=True)
    manifest = {"source": "Synthetic teaching fixtures. No patient data.", "samples": {}}
    for code, fields, values, overrides in REPORTS:
        path = DATA / "samples" / (code + ".pdf")
        draw(path, code, fields, values, overrides)
        manifest["samples"][code] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "row_count": len(fields),
        }
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
