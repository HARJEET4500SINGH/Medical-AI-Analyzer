"""Two local graph steps; remote clients receive only explicitly constructed fields."""

from collections import Counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.extraction import load_report
from src.guardrails import route
from src.models import Answer, RangeReference, Row
from src.rag.ranges import NO_RANGE, RANGE_QUERY, retrieve_ranges
from src.telemetry import SAMPLE_TYPES, Trace


def flag_counts(rows):
    counts = Counter(row.flag for row in rows)
    return {
        "total_markers": len(rows),
        **{flag.lower(): counts[flag] for flag in ("Normal", "High", "Low", "Unclassified")},
    }


class State(TypedDict, total=False):
    sample: str
    rows: list[Row]
    answers: dict[str, Answer]
    ranges: dict[str, RangeReference]


class Pipeline:
    def __init__(self, retriever, trace=None):
        self.retriever = retriever
        self.trace = trace or Trace()
        graph = StateGraph(State)
        graph.add_node("extract", self._extract)
        graph.add_node("explain", self._explain)
        graph.add_edge(START, "extract")
        graph.add_edge("extract", "explain")
        graph.add_edge("explain", END)
        self.graph = graph.compile()

    def _extract(self, state):
        with self.trace.step(
            "local-extraction", preview={"report_id": state["sample"], "source": "synthetic"}
        ) as stats:
            rows = load_report(state["sample"])
            stats.update(flag_counts(rows))
            return {"rows": rows}

    def _explain(self, state):
        with self.trace.step(
            "grounded-summary", "chain", preview=flag_counts(state["rows"])
        ) as stats:
            ranges = retrieve_ranges(state["rows"], self.trace)
            answers = {
                r.marker: self.retriever.answer(r, self.trace)
                for r in state["rows"]
                if r.flag in ("High", "Low")
            }
            counts = Counter(answer.kind for answer in answers.values())
            stats.update({k: counts[k] for k in ("generated", "excerpt", "gap", "outage")})
            return {"answers": answers, "ranges": ranges}

    def run(self, sample):
        with self.trace.run(["report"], sample=sample) as output:
            result = self.graph.invoke({"sample": sample}, config={"callbacks": []})
            output.update(flag_counts(result["rows"]))
            return result

    def reviewed(self, rows):
        """Uploads are already parsed and checked. Keep raw data outside the traced graph."""
        if self.trace.client is not None:
            raise ValueError("Disable cloud tracing for uploaded reports.")
        with self.trace.run(["reviewed"]):
            return {"rows": rows, **self._explain({"rows": rows})}

    def ask(self, question, rows, *, sample=None):
        if self.trace.client is not None and (
            sample not in SAMPLE_TYPES or rows != load_report(sample)
        ):
            raise ValueError("Cloud chat traces require verified sample rows.")
        decision = route(question, rows)
        refused = isinstance(decision, Answer) and decision.kind == "safety_refusal"
        with self.trace.run(["safety_refusal"] if refused else ["chat"], sample=sample) as output:
            with self.trace.step("local-intent", "guardrail") as meta:
                if isinstance(decision, Answer):
                    meta["status"] = decision.kind
                    output["status"] = decision.kind
                    return decision
                meta["status"] = "allowed"
            if RANGE_QUERY.search(question):
                # Numerical guidance never enters the model prompt or changes a flag.
                guide = retrieve_ranges([decision], self.trace).get(decision.marker)
                reference = (
                    f"MedlinePlus general guidance · {guide.guidance}" if guide else NO_RANGE
                )
                printed = (
                    " ".join(x for x in (decision.bounds, decision.unit) if x)
                    if decision.bounds
                    else "Missing"
                )
                ans = Answer(
                    kind="range" if guide else "gap",
                    range_reference=guide,
                    text=f"Printed range · {printed}\n\n{reference}\nThe flag uses only the report's printed limits.",
                )
            else:
                ans = self.retriever.answer(decision, self.trace, definition=True)
            output["status"] = ans.kind
            ans.text = f"{decision.marker} · {decision.flag}. {decision.reason}\n\n{ans.text}"
            return ans
