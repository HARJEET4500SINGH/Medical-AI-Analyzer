import json
import re

import numpy as np
from langchain_core.runnables import RunnableLambda

from src import config
from src.guardrails import NO_SOURCE, UNAVAILABLE, UNSAFE
from src.models import ALIASES, Answer
from src.prompts import SYSTEM
from src.rag import ingest
from src.rag.ingest import ServiceError


def excerpt(d):
    return d["text"].replace(" .", ".").replace("( ", "(").replace(" )", ")").rstrip(".") + "."


def model_excerpt(doc):
    # The reviewed WBC passage has two clauses. Only the second is suitable
    # for generation under the no-illness rule. Keep the original for citations.
    if doc["marker"] == "White blood cells":
        return doc["text"].removeprefix("White blood cells (WBC) fight infection and ")
    return doc["text"]


def validate_output(raw, doc, stats=None):
    def reject(reason):
        if stats is not None:
            stats["rejection"] = reason
        return ""

    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return reject("invalid_json")
    if not isinstance(parsed, dict) or parsed.get("source_id") != doc["id"]:
        return reject("source_mismatch")
    text = parsed.get("definition")
    if not isinstance(text, str) or not text.strip() or len(text.split()) > 30:
        return reject("invalid_length")
    if re.search(r"[^a-zA-Z ,.'()\-]", text):
        return reject("invalid_characters")
    if UNSAFE.search(text):
        return reject("unsafe_wording")

    # Constrain paraphrases to vocabulary in the approved evidence.
    def words(s):
        return set(re.findall("[a-z]+", s.lower()))

    common = words(
        "the and a an of to from is are that in on as your our body blood helps help it this these a type cells carries carry move oxygen"
    )
    if words(text) - words(doc["text"]) - common:
        return reject("unsupported_vocabulary")
    if len(words(text) & (words(doc["text"]) - common)) < 2:
        return reject("insufficient_overlap")
    # Normalize subject-verb agreement and final punctuation only after validation.
    text = re.sub(r"^Triglycerides is\b", "Triglycerides are", text.strip())
    return text.rstrip(".") + "."


class Retriever:
    def __init__(self, live=False):
        self.docs = ingest.references()
        self.by_source = {f"{d['id']}@{d['offset']}": d for d in self.docs}
        self.live = live
        self.vectors = None
        if live and config.INDEX.exists():
            with np.load(config.INDEX, allow_pickle=False) as saved:
                if saved["digest"].item() == ingest.digest(self.docs):
                    self.vectors = saved["vectors"]

    def search(self, marker, trace):
        if marker not in ALIASES:
            return None
        matches = [i for i, d in enumerate(self.docs) if d["marker"] == marker]
        if not matches:
            return None
        if self.live:
            if self.vectors is None:
                raise ServiceError("Run ingestion first")
            with trace.step("query-embedding", "embedding", config.EMBED) as stats:
                query = ingest.embed([marker], "query", stats)[0]
                stats["status"] = "embedded"
            ranking = np.argsort(-(self.vectors @ query)).tolist()
            # Enforce exact marker identity before admitting a semantic neighbor.
            matches = [i for i in ranking if i in matches]
        return self.docs[matches[0]] if matches else None

    def answer(self, row, trace, definition=False):
        if row.marker not in ALIASES:
            return Answer(kind="gap", text=NO_SOURCE)
        try:
            with trace.step("reference-search", "retriever") as stats:
                # Trace only the public marker lookup, never the local graph.
                def lookup(request):
                    match = self.search(request["marker"], trace)
                    refs = [f"{match['id']}@{match['offset']}"] if match else []
                    return {"passages": refs}

                chain = RunnableLambda(lookup, name="medlineplus")
                result = chain.invoke(
                    {"operation": "medlineplus", "marker": row.marker},
                    config={"callbacks": [trace.callback] if trace.callback else []},
                )
                stats["passages"] = result["passages"]
                doc = self.by_source.get(result["passages"][0]) if result["passages"] else None
            if doc is None:
                return Answer(kind="gap", text=NO_SOURCE)
            source = doc["id"] + "@" + str(doc["offset"])
            if not self.live:
                return Answer(kind="excerpt", text=excerpt(doc), sources=[source])
            evidence = {"marker": row.marker, "source_id": doc["id"], "excerpt": model_excerpt(doc)}
            if row.flag in ("High", "Low") and not definition:
                evidence["flag"] = row.flag
            with trace.step(
                "explain", "generation", config.CHAT, preview={"passages": [source]}
            ) as stats:
                result = ingest.request(
                    "chat/completions",
                    {
                        "model": config.CHAT,
                        "messages": [
                            {"role": "system", "content": SYSTEM},
                            {"role": "user", "content": json.dumps(evidence)},
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0,
                        "max_tokens": 512,
                    },
                )
                usage = result.get("usage") or {}
                stats.update(
                    input_tokens=usage.get("prompt_tokens"),
                    output_tokens=usage.get("completion_tokens"),
                )
                try:
                    text = validate_output(result["choices"][0]["message"]["content"], doc, stats)
                except (ValueError, KeyError, TypeError, IndexError):
                    stats["rejection"] = "missing_response"
                    text = ""
                stats["status"] = "validated" if text else "source_only"
                if text:
                    return Answer(kind="generated", text=text, sources=[source])
                return Answer(kind="excerpt", text=excerpt(doc), sources=[source])
        except (ServiceError, KeyError, ValueError, TypeError, IndexError, AttributeError):
            return Answer(kind="outage", text=UNAVAILABLE)
