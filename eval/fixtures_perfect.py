"""
A scripted reviewer that returns exactly the expected findings for every
labeled PR (and nothing else) — used once, as a test of the eval harness
itself: if this doesn't score 100% precision/recall/accuracy, the scoring
logic in run_eval.py has a bug, independent of how good the real model is.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from pr_review_agent.schema import Finding  # noqa: E402


def build_perfect_fixture() -> dict[str, list[Finding]]:
    scripted: dict[str, list[Finding]] = {}
    for label_path in sorted((Path(__file__).parent / "labeled_prs").glob("*.json")):
        label = json.loads(label_path.read_text())
        for exp in label["expected_findings"]:
            finding = Finding(
                file=exp["file"],
                line=exp["line"],
                category=exp["category"],
                severity="blocking" if label["should_block_merge"] else "warning",
                explanation="scripted fixture finding",
                confidence=0.95,
            )
            scripted.setdefault(exp["file"], []).append(finding)
    return scripted
