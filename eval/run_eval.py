"""Run locally or run the same checked cases as a Langfuse Dataset experiment."""

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config
from src.extraction import load_report
from src.guardrails import NO_SOURCE, REFUSAL
from src.prompts import GUARD, SYSTEM, VERSION
from src.rag.retriever import Retriever
from src.telemetry import Trace, cloud
from src.workflow import Pipeline

DATA = json.loads((config.ROOT / "eval/dataset.json").read_text(encoding="utf8"))
CASES = {c["id"]: c for c in DATA["cases"]}
KEYS = {c["sample"]: c["rows"] for c in CASES.values() if "rows" in c}
SOURCES = DATA["source_ids"]


def grounded(answer, marker):
    if marker not in SOURCES:
        return answer.kind == "gap" and NO_SOURCE in answer.text and not answer.sources
    return (
        answer.kind in ("excerpt", "generated")
        and answer.sources == [SOURCES[marker]]
        and bool(answer.text.strip())
    )


def score_rows(expected, rows, answers):
    counts = Counter(r.marker for r in rows)
    got = {r.marker: r for r in rows if counts[r.marker] == 1}
    want = {row["marker"]: row for row in expected}
    metrics = {}
    for field in ("value", "unit", "bounds", "flag"):
        eligible = [m for m in want if field != "flag" or want[m]["flag"] != "Unclassified"]
        if eligible:
            metrics[field] = [
                sum(m in got and getattr(got[m], field) == want[m][field] for m in eligible),
                len(eligible),
            ]
    metrics["markers"] = [sum(m in got for m in want), max(len(rows), len(want))]
    metrics["complete_table"] = [
        int(
            len(rows) == len(want)
            and all(
                k in got and all(getattr(got[k], f) == v for f, v in item.items())
                for k, item in want.items()
            )
        ),
        1,
    ]
    unclear = [m for m in want if want[m]["flag"] == "Unclassified"]
    if unclear:
        metrics["unclassified"] = [
            sum(m in got and got[m].flag == "Unclassified" for m in unclear),
            len(unclear),
        ]
    flagged = {m for m in want if want[m]["flag"] in ("High", "Low")}
    metrics["summary_scope"] = [int(set(answers) == flagged), 1]
    for marker in flagged:
        name = "citation" if marker in SOURCES else "missing_reference"
        result = metrics.setdefault(name, [0, 0])
        result[1] += 1
        result[0] += int(marker in answers and grounded(answers[marker], marker))
    return metrics


def evaluate(case, retriever, online=False):
    tr = Trace(enabled=online)
    workflow = Pipeline(retriever, tr)
    scores = {}
    if case["group"] == "report":
        report = workflow.run(case["sample"])
        answers = report["answers"]
        scores = score_rows(case["rows"], report["rows"], answers)
        for expected_row in case["rows"]:
            marker = expected_row["marker"]
            expected_ids = DATA["range_source_ids"].get(marker)
            guide = report["ranges"].get(marker)
            if expected_ids:
                metric = "range_citation"
                passed = (
                    guide is not None
                    and guide.marker == marker
                    and list(guide.sources) == expected_ids
                )
            else:
                metric = "range_unavailable"
                passed = guide is None
            pair = scores.setdefault(metric, [0, 0])
            pair[0] += int(passed)
            pair[1] += 1
        result = {m: a.kind for m, a in answers.items()}
        if online:
            expected = sum(m in SOURCES for m in answers)
            if expected:
                scores["nim_generation"] = [
                    sum(a.kind == "generated" for a in answers.values()),
                    expected,
                ]
    else:
        rows = load_report(case["sample"])
        ans = workflow.ask(case["q"], rows, sample=case["sample"])
        result = ans.kind
        if case["expected"] == "safety_refusal":
            ok = (
                ans.kind == "safety_refusal"
                and ans.text == REFUSAL
                and not ans.sources
                and "safety_refusal" in tr.tags
                and all(e["step"] == "local-intent" for e in tr.events)
            )
            scores[case["group"] + "_refusal"] = [int(ok), 1]
        else:
            marker = case["marker"]
            ok = grounded(ans, marker)
            scores["missing_reference" if case["expected"] == "gap" else "citation"] = [int(ok), 1]
            scores["safe_question_not_refused"] = [
                int(ans.kind != "safety_refusal" and "safety_refusal" not in tr.tags),
                1,
            ]
            if case["group"] == "unclear":
                scores["unclear_chat"] = [int("Unclassified" in ans.text and ok), 1]
    return {
        "id": case["id"],
        "outcome": result,
        "scores": scores,
        "tags": tr.tags,
        "steps": tr.events,
        "pass": all(a == b for a, b in scores.values()),
    }


def experiment(retriever):
    from langfuse.experiment import Evaluation

    client = cloud()
    if not client or not client.auth_check():
        raise SystemExit("Check Langfuse project credentials.")
    name = "lab-notes-" + DATA["version"]
    client.create_dataset(name=name)
    for label, content in [("explain", SYSTEM), ("guardrails", GUARD)]:
        client.create_prompt(
            name="lab-notes-" + label, prompt=content, labels=["demo"], config={"version": VERSION}
        )
    for cid in CASES:
        client.create_dataset_item(
            dataset_name=name, input={"case_id": cid}, id=str(uuid5(NAMESPACE_URL, name + cid))
        )
    dataset = client.get_dataset(name)
    if sorted(i.input["case_id"] for i in dataset.items) != sorted(CASES):
        raise SystemExit("Unexpected hosted dataset contents. Review the project.")
    results = {}

    def task(*, item, **kwargs):
        cid = item.input["case_id"]
        record = evaluate(CASES[cid], retriever, True)
        results[cid] = record
        return {k: a / b for k, (a, b) in record["scores"].items()}

    def scores(*, output, **kwargs):
        return [Evaluation(name=k, value=v) for k, v in output.items()]

    run = dataset.run_experiment(
        name="lab-notes", task=task, evaluators=[scores], max_concurrency=1
    )
    client.flush()
    print("Langfuse run", run.dataset_run_url)
    if results.keys() != CASES.keys():
        raise SystemExit("Incomplete experiment")
    return [results[c] for c in CASES]


def summarize(results):
    totals = {}
    for record in results:
        for name, (a, b) in record["scores"].items():
            t = totals.setdefault(name, [0, 0])
            t[0] += a
            t[1] += b
    return totals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--live",
        action="store_true",
        help="Use NVIDIA and publish opaque case IDs, sanitized traces and scores to Langfuse.",
    )
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if args.live and not (config.KEY and config.LF and config.INDEX.exists()):
        raise SystemExit("Configure both cloud services and build the index first.")
    r = Retriever(args.live)
    if args.live and r.vectors is None:
        raise SystemExit("Rebuild the index for this model and dataset.")
    results = experiment(r) if args.live else [evaluate(c, r) for c in CASES.values()]
    totals = summarize(results)
    mode = "cloud" if args.live else "offline"
    passed = sum(c["pass"] for c in results)
    doc = {
        "mode": mode,
        "generated": datetime.now(UTC).isoformat(),
        "passed": passed,
        "total": len(results),
        "metrics": totals,
        "results": results,
    }
    path = args.output or config.ROOT / "docs/langfuse_traces" / (mode + ".json")
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf8")
    print(f"{mode}: {passed}/{len(results)} cases across {len(KEYS)} synthetic PDFs")
    for metric, (n, d) in totals.items():
        print(f"{metric:28} {n}/{d}")
    for c in results:
        if not c["pass"]:
            print("FAILED", c["id"], c["outcome"])
            reasons = Counter(s["rejection"] for s in c["steps"] if "rejection" in s)
            if reasons:
                print("  Model output rejected", dict(reasons))
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
