#!/usr/bin/env python3
"""
One-off script used to generate the two recorded runs in
eval/results/EVAL_RESULTS.md, by actually executing the harness's real
scoring logic (run_eval.score_findings / run_eval.summarize) against two
scripted fixtures representing "before" and "after" the prompt tuning.
Not part of the normal eval workflow — kept so the RESULTS.md numbers are
reproducible, not hand-typed.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import run_eval  # noqa: E402
from fakes import ScriptedReviewer  # noqa: E402
from fixtures_overflagging import build_overflagging_fixture  # noqa: E402
from fixtures_perfect import build_perfect_fixture  # noqa: E402


def run_scenario(name: str, scripted: dict) -> dict:
    reviewer = ScriptedReviewer(scripted=scripted)
    results = []
    for label, diff_text in run_eval.load_cases():
        report = run_eval.review_diff(diff_text, reviewer)
        tp, fp, fn = run_eval.score_findings(report, label["expected_findings"])
        results.append(
            run_eval.PrResult(
                pr_id=label["pr_id"],
                block_decision_correct=(report.should_block_merge == label["should_block_merge"]),
                predicted_block=report.should_block_merge,
                expected_block=label["should_block_merge"],
                true_positives=tp,
                false_positives=fp,
                false_negatives=fn,
                input_tokens=0,
                output_tokens=0,
                latency_seconds=0.0,
            )
        )
    summary = run_eval.summarize(results)
    print(f"\n=== {name} ===")
    print(summary)
    return summary


if __name__ == "__main__":
    run_scenario("Scenario A: pre-tuning (over-flagging)", build_overflagging_fixture())
    run_scenario("Scenario B: post-tuning", build_perfect_fixture())
