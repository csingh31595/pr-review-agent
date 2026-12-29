"""Formats a ReviewReport as Markdown for a GitHub PR comment."""

from __future__ import annotations

from .schema import ReviewReport, Severity

SEVERITY_EMOJI = {
    Severity.BLOCKING: "🛑",
    Severity.WARNING: "⚠️",
    Severity.INFO: "ℹ️",
}

# Marker so a later run can find and update its own prior comment instead
# of piling up a new one on every push to the PR.
COMMENT_MARKER = "<!-- pr-review-agent -->"


def format_skipped_comment() -> str:
    # The error itself stays in the CI log: PR comments can be public.
    return (
        f"{COMMENT_MARKER}\n"
        "⚠️ **PR Review Agent: review skipped.** Nothing was reviewed for the latest "
        "run, so a passing check says nothing about this change. See the workflow log.\n"
    )


def format_comment(report: ReviewReport) -> str:
    if not report.findings:
        return (
            f"{COMMENT_MARKER}\n"
            f"**PR Review Agent:** no issues flagged across {report.files_reviewed} "
            f"file(s) reviewed"
            + (f" ({report.files_skipped} file(s) skipped, e.g. lockfiles/generated)" if report.files_skipped else "")
            + ".\n"
        )

    lines = [
        COMMENT_MARKER,
        f"**PR Review Agent:** {len(report.findings)} finding(s) across "
        f"{report.files_reviewed} file(s) reviewed"
        + (f", {report.files_skipped} skipped" if report.files_skipped else "")
        + ".",
        "",
    ]

    if report.should_block_merge:
        lines.append(
            f"🛑 **{len(report.blocking_findings)} blocking finding(s) — "
            f"review before merging.**"
        )
        lines.append("")

    by_file: dict[str, list] = {}
    for f in report.findings:
        by_file.setdefault(f.file, []).append(f)

    for file, findings in sorted(by_file.items()):
        lines.append(f"### `{file}`")
        for f in sorted(findings, key=lambda x: x.line):
            emoji = SEVERITY_EMOJI[f.severity]
            lines.append(
                f"- {emoji} **L{f.line}** [{f.category.value}] {f.explanation} "
                f"_(confidence: {f.confidence:.0%})_"
            )
        lines.append("")

    lines.append(
        "<sub>Flags things it's reasonably confident about; it will miss "
        "things too — this doesn't replace a human reviewer. "
        "[Feedback?](https://github.com/csingh31595/pr-review-agent/issues)</sub>"
    )

    return "\n".join(lines)
