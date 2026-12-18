from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from streamlit.testing.v1 import AppTest

from src import config
from src.extraction import load_report, sample_path, samples
from src.rag.retriever import Retriever
from src.upload_ui import TEMPLATES, manual_entries, suggested_template
from src.uploads import UploadError, ocr_lines, parse_line, read_upload, render_page, reviewed_rows
from src.workflow import Pipeline


@pytest.mark.parametrize("code", list(samples()))
def test_digital_upload_matches_sample(code):
    draft = read_upload(sample_path(code).read_bytes())
    assert draft.methods == ["Digital text"]
    assert reviewed_rows(draft.records, 1) == load_report(code)


@pytest.mark.parametrize(
    "line,marker,flag",
    [
        ("Haemoglobin (Hb) 10.3 L g/dL 12 - 16", "Hemoglobin", "Low"),
        ("Total Leucocyte Count 7,500 4,000-11,000 /cumm", "White blood cells", "Normal"),
        ("LDL-C: 100 mg/dL <100", "LDL cholesterol", "High"),
        ("HDL 40 mg/dL >=40", "HDL cholesterol", "Normal"),
        ("PLT 350 10^3/uL 150-400", "Platelets", "Normal"),
        ("Triglycerides 108 mg/dL", "Triglycerides", "Unclassified"),
        ("HGB 12 g/dL 12-16 14-18", "Hemoglobin", "Unclassified"),
        ("MCV 89 fL 80–100", "MCV", "Normal"),
        ("MCHC 30 g/dL 31 - 34", "MCHC", "Low"),
        ("Hct <35 % 35-45", "Hematocrit", "Unclassified"),
        ("Non-HDL cholesteroll 162 mg/dL See note", "Non-HDL cholesterol", "Unclassified"),
        ("Cholesterol (HDL) 50 mg/dL >40", "HDL cholesterol", "Normal"),
        ("Basophils .5 % 0-1", "Basophils", "Unclassified"),
    ],
)
def test_common_layouts(line, marker, flag):
    result = reviewed_rows([parse_line(line, 1)], 1)[0]
    assert (result.marker, result.flag) == (marker, flag)


def test_duplicate_and_untrusted_markers():
    assert parse_line("Patient 1234", 1) is None
    assert parse_line("WBC -2 10^3/uL 4-11", 1) is None
    record = parse_line("WBC 4.5 10^3/uL 4-11", 1)
    for records in [
        [],
        [record, record],
        [dict(record, Marker="private notes")],
        [dict(record, Value="")],
    ]:
        with pytest.raises(UploadError):
            reviewed_rows(records, 1)


def test_invalid_inputs():
    for raw in (b"", b"broken PDF", b"%PDF-1.7\nnot a file", b"x" * (15 * 1024 * 1024 + 1)):
        with pytest.raises(UploadError):
            read_upload(raw)


def test_mixed_page_ocr():
    # Real image-only page, generated entirely in RAM.
    out = BytesIO()
    pdf = Canvas(out, pagesize=(595, 842))
    pdf.drawString(50, 700, "HGB 11.5 g/dL 12.0 - 16.0")
    pdf.showPage()
    image = render_page(sample_path("LIP-03").read_bytes(), 1)
    pdf.drawImage(ImageReader(image), 0, 0, 595, 842)
    pdf.save()
    draft = read_upload(out.getvalue())
    assert draft.methods == ["Digital text", "OCR"]
    rows = reviewed_rows(draft.records, 2)
    assert rows[0].flag == "Low"
    assert [(r.marker, r.value, r.flag, r.page) for r in rows[1:]] == [
        (r.marker, r.value, r.flag, 2) for r in load_report("LIP-03")
    ]


def test_photo_and_forced_ocr(monkeypatch):
    pdf = sample_path("CBC-02").read_bytes()
    buf = BytesIO()
    render_page(pdf, 1).save(buf, format="JPEG")
    fake = Mock(return_value=["HGB 14 g/dL 12-16"])
    monkeypatch.setattr("src.uploads.ocr_lines", fake)
    assert read_upload(buf.getvalue()).methods == ["OCR"]
    assert read_upload(pdf, True).methods == ["OCR"]
    assert fake.call_count == 2


def test_small_lipid_jpeg():
    image = render_page(sample_path("LIP-01").read_bytes(), 1)
    image = image.resize((680, round(680 * image.height / image.width)), Image.Resampling.LANCZOS)
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=88)
    draft = read_upload(buf.getvalue())
    assert draft.image_size == image.size
    actual = reviewed_rows(draft.records, 1)
    assert [(r.marker, r.value, r.unit, r.flag) for r in actual] == [
        (r.marker, r.value, r.unit, r.flag) for r in load_report("LIP-01")
    ]


def test_small_ocr_never_shifts_a_limit_into_the_result(monkeypatch):
    def cell(x, y, text, score):
        return [[[x, y], [x + 70, y], [x + 70, y + 40], [x, y + 40]], text, score]

    fake = Mock(
        return_value=(
            [
                cell(0, 0, "HDL", 0.99),
                cell(100, 0, "50", 0.51),
                cell(200, 0, "mg/dL >40", 0.99),
                cell(0, 80, "LDL", 0.97),
                cell(100, 80, "95 mg/dL <100", 0.99),
            ],
            None,
        )
    )
    monkeypatch.setattr("src.uploads._engine", lambda: fake)
    assert ocr_lines(Image.new("RGB", (300, 420), "white")) == ["LDL 95 mg/dL <100"]


def test_templates_need_explicit_results():
    assert suggested_template("lipid-panel.jpg") == "Lipid panel"
    assert suggested_template("CBC_04.png") == "CBC"
    assert suggested_template("page.png") == "Custom"
    records = [
        {"Page": 1, "Marker": m, "Value": "", "Unit": "", "Range": ""}
        for m in TEMPLATES["Lipid panel"]
    ]
    assert len(records) == 6
    with pytest.raises(UploadError):
        manual_entries(records)
    records[0].update(Unit="mg/dL", Range="<185")
    with pytest.raises(UploadError):
        reviewed_rows(manual_entries(records), 1)
    records[0].update(Value="195")
    rows = reviewed_rows(manual_entries(records), 1)
    assert len(rows) == 1 and rows[0].flag == "High"


def test_manual_lipid_entry_in_streamlit(monkeypatch):
    monkeypatch.setattr(config, "KEY", "")
    monkeypatch.setattr("src.uploads.ocr_lines", lambda _image: [])
    app = AppTest.from_file(str(Path(__file__).parents[1] / "src/app.py"), default_timeout=90).run()
    app.segmented_control[0].set_value("Upload New Report").run()
    buf = BytesIO()
    Image.new("RGB", (280, 400), "white").save(buf, format="JPEG")
    app.file_uploader[0].set_value(("lipid-sample.jpg", buf.getvalue(), "image/jpeg")).run()
    assert "280 × 400" in app.warning[0].value
    assert app.radio[0].value == "Lipid panel"
    assert len(app.dataframe[0].value) == 6
    editor_key = "rows-" + app.session_state["revision"] + "Lipid panel"
    app.session_state[editor_key] = {
        "edited_rows": {1: {"Value": "123", "Unit": "mg/dL", "Range": "<150"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.checkbox[-1].check()
    next(b for b in app.button if b.label == "Analyze reviewed results").click().run()
    assert not app.exception and not app.error
    assert [(r.marker, r.value, r.flag) for r in app.session_state["confirmed"]] == [
        ("Triglycerides", "123", "Normal")
    ]


def test_local_review_and_chat(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("The local upload sent a request")

    monkeypatch.setattr("src.rag.ingest.request", forbidden)
    monkeypatch.setattr("src.telemetry.cloud", forbidden)
    p = Pipeline(Retriever())
    draft = read_upload(sample_path("CBC-01").read_bytes())
    draft.records[0]["Value"] = "13.2"
    rows = reviewed_rows(draft.records, 1)
    assert set(p.reviewed(rows)["answers"]) == {"Platelets"}
    assert p.ask("Do I have anemia?", rows).kind == "safety_refusal"


def test_opt_in_payload_excludes_measurements_and_question(monkeypatch):
    import json

    import numpy as np

    def forbidden(*args, **kwargs):
        pytest.fail("Langfuse must remain disabled")

    monkeypatch.setattr("src.telemetry.cloud", forbidden)
    retriever = Retriever()
    retriever.live = True
    retriever.vectors = np.ones((len(retriever.docs), 1))
    requests = []

    def intercept(endpoint, body):
        requests.append((endpoint, body))
        if endpoint == "embeddings":
            return {"data": [{"index": 0, "embedding": [1.0]}]}
        return {"choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr("src.rag.ingest.request", intercept)
    pipeline = Pipeline(retriever)
    rows = reviewed_rows([parse_line("HGB 11.237 g/dL 12.357-16.321", 1)], 1)
    pipeline.reviewed(rows)
    pipeline.ask("PrivateQuestion about hemoglobin", rows)
    assert [endpoint for endpoint, _ in requests] == ["embeddings", "chat/completions"] * 2
    for private in ("11.237", "12.357", "16.321", "PrivateQuestion"):
        assert private not in json.dumps(requests)


def test_upload_confirm_edit_switch_clear(monkeypatch):
    monkeypatch.setattr(config, "KEY", "")
    app = AppTest.from_file(str(Path(__file__).parents[1] / "src/app.py"), default_timeout=90).run()

    def click(name):
        next(b for b in app.button if b.label == name).click().run()
        assert not app.exception

    def upload():
        app.segmented_control[0].set_value("Upload New Report").run()
        app.file_uploader[0].set_value(
            ("sample.pdf", sample_path("CBC-01").read_bytes(), "application/pdf")
        ).run()
        assert not app.exception and not app.chat_input

    upload()
    click("Analyze reviewed results")
    assert app.warning and not app.chat_input
    app.checkbox[-1].check()
    click("Analyze reviewed results")
    assert app.session_state["report"]["rows"] == load_report("CBC-01")
    app.chat_input[0].set_value("Explain hemoglobin").run()
    assert app.session_state["history"]
    click("Edit results")
    assert "history" not in app.session_state
    click("Clear report")
    assert "draft" not in app.session_state and app.file_uploader[0].value is None
    upload()
    app.segmented_control[0].set_value("Sample reports").run()
    assert "draft" not in app.session_state and app.selectbox[0].value == "CBC-01"
