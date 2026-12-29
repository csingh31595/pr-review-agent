"""
A scripted "before tuning" scenario, not recorded model output: it catches
every real issue but also flags two clean/style-only diffs with spurious
non-blocking findings. It shows that the harness's precision metric exposes
over-flagging (see docs/adr/0003 and eval/results/EVAL_RESULTS.md).
"""

from __future__ import annotations

from fixtures_perfect import build_perfect_fixture
from pr_review_agent.schema import Finding


def build_overflagging_fixture() -> dict[str, list[Finding]]:
    scripted = build_perfect_fixture()

    # pr_005_clean_refactor: spurious style nit on a correct, well-scoped change.
    scripted.setdefault("app/utils/strings.py", []).append(
        Finding(
            file="app/utils/strings.py",
            line=5,
            category="style",
            severity="warning",
            explanation="Consider a docstring explaining the unicode normalization step.",
            confidence=0.4,
        )
    )

    # pr_009_style_only: spurious "correctness" flag on a pure rename, no behavior change.
    scripted.setdefault("app/pricing.py", []).append(
        Finding(
            file="app/pricing.py",
            line=6,
            category="correctness",
            severity="warning",
            explanation="Renamed parameters could affect callers using keyword arguments.",
            confidence=0.35,
        )
    )

    return scripted
