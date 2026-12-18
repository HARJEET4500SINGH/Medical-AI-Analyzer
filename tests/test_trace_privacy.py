import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from streamlit.testing.v1 import AppTest

from eval.local_trace import run
from src import config, telemetry
from src.extraction import load_report, sample_path, samples
from src.rag.retriever import Retriever
from src.telemetry import Trace, redact
from src.workflow import Pipeline


def test_sdk_previews_exclude_chat_and_measurements():
    spans = run()["spans"]
    roots = [s["attributes"] for s in spans if s["name"] == "report-explainer"]
    assert len(roots) == 3
    for root in roots:
        request = json.loads(root["langfuse.observation.input"])
        response = json.loads(root["langfuse.observation.output"])
        expected = {"report_id": "CBC-01", "report_type": "CBC", "source": "synthetic"}
        if "report" in root["langfuse.trace.tags"]:
            assert request == expected
            assert response == {
                "total_markers": 7,
                "normal": 5,
                "high": 1,
                "low": 1,
                "unclassified": 0,
            }
        else:
            assert request == {**expected, "operation": "chat"}
            refused = "safety_refusal" in root["langfuse.trace.tags"]
            assert response == {"status": "safety_refusal" if refused else "excerpt"}


def test_redaction_rebuilds_labels_and_limits_fields():
    unsafe = {
        "source": "synthetic",
        "report_id": "PrivateCanary.pdf",
        "operation": "PrivateCanary",
        "report_type": "PrivateCanary",
        "normal": "8.23",
        "high": -1,
        "low": True,
        "total_markers": 123456,
        "question": "PrivateCanary",
        "rows": [{"value": "8.23"}],
        "status": "PrivateCanary",
        "output": {"text": "PrivateCanary"},
    }
    assert redact(data=unsafe) == {}
    assert redact(data={**unsafe, "report_id": "LIP-02"}) == {
        "source": "synthetic",
        "report_id": "LIP-02",
        "report_type": "Lipid panel",
    }


def test_unverified_inputs_never_start_observations(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(telemetry, "cloud", lambda: client)
    monkeypatch.setattr(telemetry, "shared_callback", lambda: None)
    p = Pipeline(Retriever(), Trace(enabled=True))
    rows = load_report("CBC-01")
    rows[0] = rows[0].model_copy(update={"value": "11.234"})
    with pytest.raises(ValueError):
        p.run("PrivateCanary.pdf")
    with pytest.raises(ValueError):
        p.reviewed(rows)
    with pytest.raises(ValueError):
        p.ask("What is hemoglobin?", rows)
    with pytest.raises(ValueError):
        p.ask("What is hemoglobin?", rows, sample="CBC-01")
    client.start_as_current_observation.assert_not_called()


def test_upload_with_sample_filename_and_nvidia_enabled_never_traces(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "KEY", "")
    monkeypatch.setattr(config, "LF", True)
    cloud = MagicMock(side_effect=AssertionError("Unexpected Langfuse access"))
    monkeypatch.setattr(telemetry, "cloud", cloud)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "src/app.py"), default_timeout=90).run()
    app.segmented_control[0].set_value("Upload New Report").run()
    # Simulate configured services without making real network calls.
    monkeypatch.setattr(config, "KEY", "synthetic-test")
    index = tmp_path / "index.npz"
    monkeypatch.setattr(config, "INDEX", index)
    from src.rag import ingest

    def fake(endpoint, body):
        if endpoint == "embeddings":
            return {"data": [{"index": i, "embedding": [1.0]} for i in range(len(body["input"]))]}
        return {"choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr(ingest, "request", fake)
    ingest.build()
    app.file_uploader[0].set_value(
        ("CBC-01.pdf", sample_path("CBC-01").read_bytes(), "application/pdf")
    ).run()
    assert len(app.checkbox) == 2
    for box in app.checkbox:
        box.check()
    next(b for b in app.button if b.label == "Analyze reviewed results").click().run()
    assert not app.exception and app.session_state["use_cloud"]
    for q in ("PrivateCanary explain hemoglobin", "Do I have anemia?"):
        app.chat_input[0].set_value(q).run()
        assert not app.exception
    assert app.session_state["history"][-1][1].kind == "safety_refusal"
    cloud.assert_not_called()


@pytest.mark.parametrize("code", list(samples()))
def test_trace_totals_match_each_sample(monkeypatch, code):
    client = MagicMock()
    monkeypatch.setattr(telemetry, "cloud", lambda: client)
    monkeypatch.setattr(telemetry, "shared_callback", lambda: None)
    p = Pipeline(Retriever(), Trace(enabled=True))
    result = p.run(code)
    calls = client.start_as_current_observation
    assert calls.call_args_list[0].kwargs["input"]["report_id"] == code
    last_update = calls.return_value.__enter__.return_value.update.call_args
    output = last_update.kwargs["output"]
    assert output["total_markers"] == len(result["rows"])
    for flag in ("normal", "high", "low", "unclassified"):
        assert output[flag] == sum(r.flag.lower() == flag for r in result["rows"])
