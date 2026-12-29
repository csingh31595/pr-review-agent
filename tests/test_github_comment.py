from pr_review_agent.github_comment import format_comment, COMMENT_MARKER
from pr_review_agent.schema import Finding, ReviewReport, Category, Severity


def test_no_findings_comment_is_reassuring_not_empty():
    report = ReviewReport(findings=[], files_reviewed=4, model="test", input_tokens=0, output_tokens=0)
    comment = format_comment(report)
    assert COMMENT_MARKER in comment
    assert "no issues flagged" in comment
    assert "4 file" in comment


def test_skipped_files_mentioned_when_present():
    report = ReviewReport(findings=[], files_reviewed=2, files_skipped=3, model="test", input_tokens=0, output_tokens=0)
    comment = format_comment(report)
    assert "3 file(s) skipped" in comment


def test_blocking_finding_surfaces_warning_banner():
    finding = Finding(
        file="app/db.py", line=10, category=Category.SECURITY, severity=Severity.BLOCKING,
        explanation="SQL injection risk.", confidence=0.9,
    )
    report = ReviewReport(findings=[finding], files_reviewed=1, model="test", input_tokens=0, output_tokens=0)
    comment = format_comment(report)
    assert "blocking finding" in comment
    assert "🛑" in comment
    assert "app/db.py" in comment
    assert "L10" in comment


def test_warning_only_report_has_no_blocking_banner():
    finding = Finding(
        file="app/reports.py", line=5, category=Category.PERFORMANCE, severity=Severity.WARNING,
        explanation="N+1 query pattern.", confidence=0.7,
    )
    report = ReviewReport(findings=[finding], files_reviewed=1, model="test", input_tokens=0, output_tokens=0)
    comment = format_comment(report)
    assert "blocking finding" not in comment
    assert "⚠️" in comment


def test_multiple_findings_grouped_by_file():
    findings = [
        Finding(file="a.py", line=1, category=Category.STYLE, severity=Severity.INFO,
                explanation="minor", confidence=0.5),
        Finding(file="b.py", line=2, category=Category.CORRECTNESS, severity=Severity.WARNING,
                explanation="check this", confidence=0.6),
    ]
    report = ReviewReport(findings=findings, files_reviewed=2, model="test", input_tokens=0, output_tokens=0)
    comment = format_comment(report)
    assert "`a.py`" in comment
    assert "`b.py`" in comment
