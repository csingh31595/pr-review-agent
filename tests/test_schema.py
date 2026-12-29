import pytest
from pydantic import ValidationError

from pr_review_agent.schema import Finding, ReviewReport, Category, Severity


def make_finding(**overrides) -> Finding:
    defaults = dict(
        file="app/db.py",
        line=10,
        category=Category.SECURITY,
        severity=Severity.BLOCKING,
        explanation="SQL built via string interpolation of user input.",
        confidence=0.9,
    )
    defaults.update(overrides)
    return Finding(**defaults)


def test_valid_finding_constructs():
    f = make_finding()
    assert f.category == Category.SECURITY


def test_line_must_be_positive():
    with pytest.raises(ValidationError):
        make_finding(line=0)


def test_confidence_must_be_in_unit_interval():
    with pytest.raises(ValidationError):
        make_finding(confidence=1.5)
    with pytest.raises(ValidationError):
        make_finding(confidence=-0.1)


def test_explanation_rejects_multiline_code_dump():
    with pytest.raises(ValidationError):
        make_finding(explanation="line one\nline two\nline three\nline four\nline five\nline six\nline seven")


def test_unknown_category_rejected():
    with pytest.raises(ValidationError):
        make_finding(category="made_up_category")


def test_should_block_merge_true_with_blocking_finding():
    report = ReviewReport(
        findings=[make_finding(severity=Severity.BLOCKING)],
        files_reviewed=1,
        model="test",
        input_tokens=0,
        output_tokens=0,
    )
    assert report.should_block_merge is True
    assert len(report.blocking_findings) == 1


def test_should_block_merge_false_with_only_warnings():
    report = ReviewReport(
        findings=[make_finding(severity=Severity.WARNING), make_finding(severity=Severity.INFO)],
        files_reviewed=1,
        model="test",
        input_tokens=0,
        output_tokens=0,
    )
    assert report.should_block_merge is False
    assert report.blocking_findings == []


def test_should_block_merge_false_with_no_findings():
    report = ReviewReport(findings=[], files_reviewed=3, model="test", input_tokens=0, output_tokens=0)
    assert report.should_block_merge is False
