from types import SimpleNamespace

from pr_review_agent.agent import ClaudeChunkReviewer
from pr_review_agent.diff_parser import FileChunk


def test_overlong_multiline_explanation_is_kept_not_rejected():
    raw = {
        "line": 3,
        "category": "security",
        "severity": "blocking",
        "explanation": "SQL injection\n" * 100,
        "confidence": 0.9,
    }
    block = SimpleNamespace(type="tool_use", name="report_findings", input={"findings": [raw]})
    response = SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: response))

    findings, _, _ = ClaudeChunkReviewer(client=client).review_chunk(
        FileChunk("app/db.py", 0, 1, "", 0)
    )

    assert findings[0].severity.value == "blocking"
    assert len(findings[0].explanation) == 500
    assert "\n" not in findings[0].explanation
