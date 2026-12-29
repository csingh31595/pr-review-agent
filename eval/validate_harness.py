#!/usr/bin/env python3
"""
Not a review of the model — a review of the eval harness itself.

Runs a scripted reviewer that returns exactly the expected findings (see
fixtures_perfect.py) and asserts the harness reports 100% on every
metric. If this script fails, the bug is in run_eval.py's scoring logic,
not in anything the model did — this is what should be run (and is, see
docs/adr/0004-eval-driven-development.md) any time run_eval.py's scoring
code changes, before trusting a live run's numbers again.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from fixtures_perfect import build_perfect_fixture  # noqa: E402
from fakes import ScriptedReviewer  # noqa: E402
import run_eval  # noqa: E402


def main() -> None:
    reviewer = ScriptedReviewer(scripted=build_perfect_fixture())

    results = []
    for label, diff_text in run_eval.load_cases():
        report = run_eval.review_diff(diff_text, reviewer)
        tp, fp, fn = run_eval.score_findings(report, label["expected_findings"])
        predicted_block = report.should_block_merge
        expected_block = label["should_block_merge"]
        results.append(
            run_eval.PrResult(
                pr_id=label["pr_id"],
                block_decision_correct=(predicted_block == expected_block),
                predicted_block=predicted_block,
                expected_block=expected_block,
                true_positives=tp,
                false_positives=fp,
                false_negatives=fn,
                input_tokens=0,
                output_tokens=0,
                latency_seconds=0.0,
            )
        )

    summary = run_eval.summarize(results)
    print("Harness self-check (scripted perfect reviewer):")
    print(summary)

    assert summary["block_decision_accuracy"] == 1.0, f"Expected 100% block accuracy, got {summary}"
    assert summary["finding_precision"] == 1.0, f"Expected 100% precision, got {summary}"
    assert summary["finding_recall"] == 1.0, f"Expected 100% recall, got {summary}"
    print("\nPASS: harness scoring is self-consistent.")


if __name__ == "__main__":
    main()
