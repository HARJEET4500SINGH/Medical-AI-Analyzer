"""Build telemetry from approved fields. Keep raw LangGraph input and output untraced."""

from contextlib import contextmanager, nullcontext
from functools import lru_cache
from time import perf_counter
from uuid import uuid4

from src import config
from src.prompts import VERSION


@lru_cache(maxsize=1)
def cloud():
    if not config.LF:
        return None
    from langfuse import Langfuse

    return Langfuse(mask=redact)


def redact(*, data, **kwargs):
    import re

    if data is None:
        return None
    if not isinstance(data, dict):
        return "[filtered]"
    safe = {
        k: v
        for k, v in data.items()
        if k in ("input_tokens", "output_tokens", "latency_ms") and isinstance(v, (int, float))
    }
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
    ):
        safe["status"] = data["status"]
    return safe


def shared_callback():
    from langfuse.langchain import CallbackHandler

    return CallbackHandler()


class Trace:
    def __init__(self, enabled=False, session=None):
        self.client = cloud() if enabled else None
        self.session = session or uuid4().hex
        self.events = []
        self.tags = ["lab-report"]
        self.callback = shared_callback() if self.client else None

    @contextmanager
    def run(self, tags):
        self.tags = ["lab-report", *tags]
        if not self.client:
            yield
            return
        from langfuse import propagate_attributes

        with (
            self.client.start_as_current_observation(name="report-explainer", as_type="chain"),
            propagate_attributes(session_id=self.session, tags=self.tags, version=VERSION),
        ):
            yield

    @contextmanager
    def step(self, name, kind="span", model=None):
        entry = {"step": name, "input_tokens": 0, "output_tokens": 0}
        if model:
            entry.update(input_tokens=None, output_tokens=None)
        attrs = {"name": name, "as_type": kind}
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
                    meta = {
                        k: v
                        for k, v in entry.items()
                        if k
                        in ("latency_ms", "input_tokens", "output_tokens", "passages", "status")
                    }
                    update = {"metadata": meta}
                    if model:
                        update["usage_details"] = {
                            k: entry[k + "_tokens"]
                            for k in ("input", "output")
                            if entry[k + "_tokens"] is not None
                        }
                    span.update(**update)
