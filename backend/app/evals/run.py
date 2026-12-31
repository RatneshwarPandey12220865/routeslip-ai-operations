"""Scores the document agent against labelled cases.

    python -m app.evals.run --min-extract 0.8 --min-classify 0.8

exits with an error when a score is under its threshold, which is how CI uses it.
"""

import argparse
import json
import sys
from pathlib import Path

from app.llm import get_llm
from app.llm.base import FieldSpec, LabelSpec
from app.templates import load_templates

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


def _step(workflow: str, step: str) -> dict:
    template = next(item for item in load_templates() if item["key"] == workflow)
    return next(item for item in template["definition"]["steps"] if item["key"] == step)


def _same(found: str | None, expected: str | None) -> bool:
    if found is None or expected is None:
        return found == expected
    try:
        return float(found) == float(expected)
    except ValueError:
        return found.strip().lower() == expected.strip().lower()


def evaluate() -> dict:
    llm = get_llm()
    cases, cost = [], 0.0

    # The specs come from the shipped workflows, so the score covers what customers run.
    specs = [FieldSpec.model_validate(f) for f in _step("invoice_processing", "read")["fields"]]
    right = wanted = 0
    for case in CASES["extract"]:
        fields = [spec for spec in specs if spec.name in case["expected"]]
        result, usage = llm.extract(case["document"], fields)
        found = {field.name: field.value for field in result.fields}
        misses = {
            name: {"expected": value, "found": found.get(name)}
            for name, value in case["expected"].items()
            if not _same(found.get(name), value)
        }
        right += len(case["expected"]) - len(misses)
        wanted += len(case["expected"])
        cost += usage.cost_usd
        cases.append(
            {"task": "extract", "name": case["name"], "passed": not misses, "misses": misses}
        )

    labels = [LabelSpec.model_validate(x) for x in _step("customer_support", "sort")["labels"]]
    correct = 0
    for case in CASES["classify"]:
        result, usage = llm.classify(case["text"], labels)
        passed = result.label == case["expected"]
        correct += passed
        cost += usage.cost_usd
        miss = {} if passed else {"label": {"expected": case["expected"], "found": result.label}}
        cases.append({"task": "classify", "name": case["name"], "passed": passed, "misses": miss})

    scores = {
        "extract": round(right / wanted, 3),
        "classify": round(correct / len(CASES["classify"]), 3),
        "cost_usd": round(cost, 4),
    }
    return {"model": llm.name, "scores": scores, "cases": cases}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-extract", type=float, default=0.0)
    parser.add_argument("--min-classify", type=float, default=0.0)
    options = parser.parse_args()
    result = evaluate()
    for case in result["cases"]:
        print(f"{'pass' if case['passed'] else 'MISS'}  {case['task']:<9} {case['name']}")
        for field, miss in case["misses"].items():
            print(f"        {field}: expected {miss['expected']!r}, found {miss['found']!r}")
    scores = result["scores"]
    print(
        f"\n{result['model']}: extract {scores['extract']:.1%}, classify {scores['classify']:.1%}"
    )
    low = scores["extract"] < options.min_extract or scores["classify"] < options.min_classify
    return 1 if low else 0


if __name__ == "__main__":
    sys.exit(main())
