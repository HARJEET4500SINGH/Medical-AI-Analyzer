"""Run Langfuse's actual callback and SDK with in-memory export, without network credentials."""

import json
from unittest.mock import patch

from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src import config, telemetry
from src.rag.retriever import Retriever
from src.workflow import Pipeline


def run():
    memory = InMemorySpanExporter()
    client = Langfuse(
        public_key="pk-lf-local-test",
        secret_key="local-test-only",
        base_url="http://127.0.0.1:1",
        span_exporter=memory,
        mask=telemetry.redact,
    )
    try:
        with patch.object(telemetry, "cloud", return_value=client):
            pipe = Pipeline(Retriever(), telemetry.Trace(enabled=True))
            result = pipe.run("CBC-01")
            pipe.ask(
                "My name is PrivateCanary, 11.2 g/dL. Is this a sign of lymphoma?", result["rows"]
            )
            pipe.ask("What is hemoglobin?", result["rows"])
            assert "safety_refusal" not in pipe.trace.tags
        client.flush()
        spans = memory.get_finished_spans()
        capture = [json.loads(s.to_json()) for s in spans]
        raw = json.dumps(capture)
        assert not any(
            s in raw for s in ("PrivateCanary", "lymphoma", "11.2 g/dL", "12.0 - 16.0", "g/dL")
        )
        assert "safety_refusal" in raw and "med_chunk_000178" in raw
        assert {"local-extraction", "medlineplus", "reference-search", "local-intent"} <= {
            s.name for s in spans
        }
        return {
            "mode": "Langfuse SDK with in-memory span exporter, no cloud calls",
            "spans": capture,
        }
    finally:
        client.shutdown()


if __name__ == "__main__":
    payload = run()
    path = config.ROOT / "docs/langfuse_traces/sdk-local.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf8")
    print(len(payload["spans"]), "verified SDK spans")
