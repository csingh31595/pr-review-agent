"""
CLI entry point, used directly in local dev and from the GitHub Actions
workflow (.github/workflows/pr-review.yml).

Usage:
    pr-review-agent review --diff path/to.diff [--output report.json] [--comment comment.md]
"""

from __future__ import annotations

import json
import sys

import click

from .agent import ClaudeChunkReviewer, review_diff
from .github_comment import format_comment, format_skipped_comment
from .schema import ReviewReport


@click.group()
def main() -> None:
    pass


@main.command()
@click.option("--diff", "diff_path", required=True, type=click.Path(exists=True), help="Path to a unified diff file")
@click.option("--output", "output_path", type=click.Path(), help="Write the raw JSON report here")
@click.option("--comment", "comment_path", type=click.Path(), help="Write a formatted GitHub comment here")
@click.option(
    "--fail-on-blocking/--no-fail-on-blocking",
    default=True,
    help="Exit non-zero if any blocking finding is present (see ADR-0005 on fail-open design)",
)
def review(diff_path: str, output_path: str | None, comment_path: str | None, fail_on_blocking: bool) -> None:
    with open(diff_path, encoding="utf-8") as f:
        diff_text = f.read()

    try:
        reviewer = ClaudeChunkReviewer()
        report = review_diff(diff_text, reviewer)
    except Exception as exc:
        # Fail open, not closed: an agent error (API outage, malformed
        # diff, rate limit) must never block a merge on its own — see
        # ADR-0005. We print loudly so it's visible in CI logs and still
        # exit 0.
        click.echo(f"pr-review-agent: error during review, skipping (fail-open): {exc}", err=True)
        # A skipped review must not look like a clean one: flag it on the
        # workflow run, and replace any earlier comment on the PR.
        click.echo("::warning title=PR review skipped::Nothing was reviewed. See the step log.")
        if comment_path:
            with open(comment_path, "w", encoding="utf-8") as f:
                f.write(format_skipped_comment())
        sys.exit(0)

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(report.model_dump_json(indent=2))

    if comment_path:
        with open(comment_path, "w", encoding="utf-8") as f:
            f.write(format_comment(report))

    click.echo(
        f"Reviewed {report.files_reviewed} file(s), {report.files_skipped} skipped, "
        f"{len(report.findings)} finding(s), {report.input_tokens + report.output_tokens} tokens used."
    )

    if fail_on_blocking and report.should_block_merge:
        click.echo(f"{len(report.blocking_findings)} blocking finding(s) — failing build.", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
