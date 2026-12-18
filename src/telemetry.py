"""Build telemetry from approved fields. Keep raw LangGraph input and output untraced."""

import re
from contextlib import contextmanager, nullcontext
from functools import lru_cache
from time import perf_counter
from uuid import uuid4

from src import config
from src.extraction import samples
from src.prompts import VERSION

_FIXTURES = samples()
SAMPLE_TYPES = {
    code: "CBC" if code.startswith("CBC") else "Lipid panel"
    for code in _FIXTURES
    if re.fullmatch(r"(CBC|LIP)-0[123]", code)
}
_MAX_ROWS = max(_FIXTURES[code]["row_count"] for code in SAMPLE_TYPES)
COUNT_KEYS = (
    "total_markers",
    "normal",
    "high",
    "low",
    "unclassified",
    "generated",
    "excerpt",
    "gap",
    "outage",
)
OPERATIONS = (
    "chat",
    "local-extraction",
    "grounded-summary",
    "local-intent",
    "reference-search",
    "range-search",
    "medlineplus",
    "query-embedding",
    "explain",
)

REJECTION_CODES = (
    "invalid_json",
    "source_mismatch",
    "invalid_length",
    "invalid_characters",
    "unsafe_wording",
    "unsupported_vocabulary",
    "insufficient_overlap",
    "missing_response",
)


@lru_cache(maxsize=1)
def cloud():
    if not config.LF:
        return None
    from langfuse import Langfuse

    return Langfuse(mask=redact)


def redact(*, data, **kwargs):
    if data is None:
        return None
    if not isinstance(data, dict):
        return "[filtered]"
    safe = {
        k: v
        for k, v in data.items()
        if k in ("input_tokens", "output_tokens", "latency_ms") and isinstance(v, (int, float))
    }
    # Rebuild the source label and panel type from a known fixture ID. Never
    # accept an arbitrary filename, nested payload, question or answer text.
    code = data.get("report_id")
    if isinstance(code, str) and code in SAMPLE_TYPES and data.get("source") == "synthetic":
        safe.update(report_id=code, report_type=SAMPLE_TYPES[code], source="synthetic")
    if data.get("operation") in OPERATIONS:
        safe["operation"] = data["operation"]
    for key in COUNT_KEYS:
        count = data.get(key)
        if type(count) is int and 0 <= count <= _MAX_ROWS:
            safe[key] = count
    if isinstance(data.get("passages"), list):
        safe["passages"] = [
            x
            for x in data["passages"]
            if isinstance(x, str) and re.fullmatch(r"med_chunk_\d{6}@\d+", x)
        ]
    if data.get("status") in (
        "allowed",
        "safety_refusal",
        "outside",
        "clarify",
        "validated",
        "source_only",
        "generated",
        "excerpt",
        "gap",
        "outage",
        "embedded",
        "range",
    ):
        safe["status"] = data["status"]
    if data.get("rejection") in REJECTION_CODES:
        safe["rejection"] = data["rejection"]
    return safe


def shared_callback():
    from langfuse.langchain import CallbackHandler

    return CallbackHandler()


class Trace:
    def __init__(self, enabled=False, session=None):
        self.client = cloud() if enabled else None
        self.session = session or uuid4().hex
        self.events = []
        self.trace_id = None
        self.tags = ["lab-report"]
        self.callback = shared_callback() if self.client else None

    @contextmanager
    def run(self, tags, *, sample=None):
        self.tags = ["lab-report", *tags]
        output = {}
        if not self.client:
            yield output
            return
        if sample not in SAMPLE_TYPES:
            raise ValueError("Cloud traces require a built-in synthetic sample.")
        from langfuse import propagate_attributes

        preview = redact(data={"report_id": sample, "source": "synthetic"})
        if "report" not in tags:
            preview["operation"] = "chat"
        with (
            self.client.start_as_current_observation(
                name="report-explainer", as_type="chain", input=preview
            ) as root,
            propagate_attributes(session_id=self.session, tags=self.tags, version=VERSION),
        ):
            self.trace_id = root.trace_id
            yield output
            root.update(output=redact(data=output))

    @contextmanager
    def step(self, name, kind="span", model=None, *, preview=None):
        entry = {"step": name, "input_tokens": 0, "output_tokens": 0}
        if model:
            entry.update(input_tokens=None, output_tokens=None)
        attrs = {
            "name": name,
            "as_type": kind,
            "input": redact(data={"operation": name, **(preview or {})}),
        }
        if model:
            attrs["model"] = model
        cm = self.client.start_as_current_observation(**attrs) if self.client else nullcontext()
        start = perf_counter()
        with cm as span:
            try:
                yield entry
            finally:
                entry["latency_ms"] = round((perf_counter() - start) * 1000, 2)
                self.events.append(entry)
                if span:
                    # Never record raw inputs, answers, exceptions, values, or question text.
                    meta = redact(data=entry)
                    update = {
                        "metadata": meta,
                        "output": {k: v for k, v in meta.items() if k != "latency_ms"},
                    }
                    if model:
                        update["usage_details"] = {
                            k: entry[k + "_tokens"]
                            for k in ("input", "output")
                            if entry[k + "_tokens"] is not None
                        }
                    span.update(**update)
