#!/usr/bin/env python3
"""
Eval harness for the PR review agent.

Loads every (diff, label) pair in eval/labeled_prs/, runs the agent
against each diff, and scores it two ways:

1. PR-level "block decision" accuracy: did the agent's should_block_merge
   match the label's should_block_merge? This is the metric that actually
   matters in CI — it's the one decision the agent makes that affects a
   merge.
2. Finding-level precision/recall: did reported findings actually match
   the expected (file, category, approximate line) the label specifies?
   This is the diagnostic metric — it tells you *why* the block-decision
   metric moved, not just that it did.

A finding counts as a match to an expected_finding if it's in the same
file, the same category, and within LINE_TOLERANCE lines — diffs
sometimes shift line numbers by a line or two depending on how the model
counts context lines, and penalizing that specifically would make the
eval noisy without measuring anything we actually care about.

Usage:
    python eval/run_eval.py --mode live        # real Claude calls, costs tokens
    python eval/run_eval.py --mode scripted    # deterministic, for testing the harness itself
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from pr_review_agent.agent import ClaudeChunkReviewer, review_diff  # noqa: E402
from pr_review_agent.schema import Finding, ReviewReport  # noqa: E402

LINE_TOLERANCE = 2
LABELED_DIR = Path(__file__).parent / "labeled_prs"
RESULTS_DIR = Path(__file__).parent / "results"


@dataclass
class PrResult:
    pr_id: str
    block_decision_correct: bool
    predicted_block: bool
    expected_block: bool
    true_positives: int
    false_positives: int
    false_negatives: int
    input_tokens: int
    output_tokens: int
    latency_seconds: float
    findings: list = field(default_factory=list)


def load_cases() -> list[tuple[dict, str]]:
    cases = []
    for label_path in sorted(LABELED_DIR.glob("*.json")):
        diff_path = label_path.with_suffix(".diff")
        if not diff_path.exists():
            raise FileNotFoundError(f"Label {label_path} has no matching diff file {diff_path}")
        label = json.loads(label_path.read_text())
        diff_text = diff_path.read_text()
        cases.append((label, diff_text))
    return cases


def score_findings(report: ReviewReport, expected: list[dict]) -> tuple[int, int, int]:
    matched_expected = set()
    matched_reported = set()

    for ei, exp in enumerate(expected):
        for ri, finding in enumerate(report.findings):
            if ri in matched_reported:
                continue
            if (
                finding.file == exp["file"]
                and finding.category.value == exp["category"]
                and abs(finding.line - exp["line"]) <= LINE_TOLERANCE
            ):
                matched_expected.add(ei)
                matched_reported.add(ri)
                break

    true_positives = len(matched_expected)
    false_negatives = len(expected) - true_positives
    # Only blocking/warning findings count against precision — an info/style
    # note alongside a correctly-identified bug isn't a false positive in
    # any sense that matters to a reviewer deciding whether to trust this tool.
    actionable_unmatched = [
        f for ri, f in enumerate(report.findings)
        if ri not in matched_reported and f.severity.value in ("blocking", "warning")
    ]
    false_positives = len(actionable_unmatched)

    return true_positives, false_positives, false_negatives


def run(mode: str) -> list[PrResult]:
    if mode == "live":
        reviewer = ClaudeChunkReviewer()
    else:
        from fakes import ScriptedReviewer  # local import: only needed in scripted mode

        reviewer = ScriptedReviewer(scripted={})  # see eval/README.md for recording scripted fixtures

    results = []
    for label, diff_text in load_cases():
        start = time.monotonic()
        report = review_diff(diff_text, reviewer)
        latency = time.monotonic() - start

        tp, fp, fn = score_findings(report, label["expected_findings"])
        predicted_block = report.should_block_merge
        expected_block = label["should_block_merge"]

        results.append(
            PrResult(
                pr_id=label["pr_id"],
                block_decision_correct=(predicted_block == expected_block),
                predicted_block=predicted_block,
                expected_block=expected_block,
                true_positives=tp,
                false_positives=fp,
                false_negatives=fn,
                input_tokens=report.input_tokens,
                output_tokens=report.output_tokens,
                latency_seconds=latency,
                findings=[f.model_dump() for f in report.findings],
            )
        )
    return results


def summarize(results: list[PrResult]) -> dict:
    total_tp = sum(r.true_positives for r in results)
    total_fp = sum(r.false_positives for r in results)
    total_fn = sum(r.false_negatives for r in results)

    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 1.0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    block_accuracy = sum(r.block_decision_correct for r in results) / len(results)
    total_tokens = sum(r.input_tokens + r.output_tokens for r in results)
    total_latency = sum(r.latency_seconds for r in results)

    return {
        "n_cases": len(results),
        "block_decision_accuracy": round(block_accuracy, 3),
        "finding_precision": round(precision, 3),
        "finding_recall": round(recall, 3),
        "finding_f1": round(f1, 3),
        "total_tokens": total_tokens,
        "total_latency_seconds": round(total_latency, 2),
        "misclassified_prs": [r.pr_id for r in results if not r.block_decision_correct],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["live", "scripted"], default="scripted")
    parser.add_argument("--save", action="store_true", help="Write a timestamped JSON result file")
    args = parser.parse_args()

    results = run(args.mode)
    summary = summarize(results)

    print(f"\n=== Eval run ({args.mode} mode, {summary['n_cases']} cases) ===")
    print(f"Block-decision accuracy : {summary['block_decision_accuracy']:.0%}")
    print(f"Finding precision       : {summary['finding_precision']:.0%}")
    print(f"Finding recall          : {summary['finding_recall']:.0%}")
    print(f"Finding F1              : {summary['finding_f1']:.2f}")
    print(f"Total tokens            : {summary['total_tokens']}")
    print(f"Total latency (s)       : {summary['total_latency_seconds']}")
    if summary["misclassified_prs"]:
        print(f"Misclassified PRs       : {', '.join(summary['misclassified_prs'])}")

    if args.save:
        RESULTS_DIR.mkdir(exist_ok=True)
        out_path = RESULTS_DIR / f"eval_run_{int(time.time())}.json"
        out_path.write_text(json.dumps({"summary": summary, "cases": [r.__dict__ for r in results]}, indent=2))
        print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
