"""Two local graph steps; remote clients receive only explicitly constructed fields."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.extraction import load_report
from src.guardrails import route
from src.models import Answer, Row
from src.telemetry import Trace


class State(TypedDict, total=False):
    sample: str
    rows: list[Row]
    answers: dict[str, Answer]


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
        with self.trace.step("local-extraction"):
            return {"rows": load_report(state["sample"])}

    def _explain(self, state):
        with self.trace.step("grounded-summary", "chain"):
            return {
                "answers": {
                    r.marker: self.retriever.answer(r, self.trace)
                    for r in state["rows"]
                    if r.flag in ("High", "Low")
                }
            }

    def run(self, sample):
        with self.trace.run(["report"]):
            return self.graph.invoke({"sample": sample}, config={"callbacks": []})

    def ask(self, question, rows):
        decision = route(question, rows)
        refused = isinstance(decision, Answer) and decision.kind == "safety_refusal"
        with self.trace.run(["safety_refusal"] if refused else ["chat"]):
            with self.trace.step("local-intent", "guardrail") as meta:
                if isinstance(decision, Answer):
                    meta["status"] = decision.kind
                    return decision
                meta["status"] = "allowed"
            ans = self.retriever.answer(decision, self.trace, definition=True)
            ans.text = f"{decision.marker} · {decision.flag}. {decision.reason}\n\n{ans.text}"
            return ans
