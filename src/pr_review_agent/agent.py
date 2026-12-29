"""
Core review logic: sends diff chunks to Claude, enforces structured
output via tool-use (not prose parsing — see ADR-0001), and aggregates
results across chunks into one ReviewReport.
"""

from __future__ import annotations

import json
import os
from typing import Protocol

import anthropic

from .diff_parser import FileChunk, parse_diff
from .schema import Finding, ReviewReport

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 2048
MAX_EXPLANATION_CHARS = 500

SYSTEM_PROMPT = """\
You are a senior engineer doing a focused code review of a single file's \
diff. You review ONLY what changed (lines prefixed with + in the diff); \
do not comment on unchanged code you can see for context.

Flag only issues you are reasonably confident about. A missed issue is \
recoverable — a human reviewer still reads the PR. A wrong or trivial \
flag erodes trust in this tool and gets it turned off (see docs/adr/0003).

Specifically do NOT flag:
- Formatting/whitespace/naming that a linter would catch
- Missing tests (that's a separate, coarser CI gate, not this tool's job)
- Anything you are not confident is actually wrong, not just unusual

DO flag, when genuinely present:
- Security: injection, secrets, auth bypass, unsafe deserialization
- Correctness: logic bugs, off-by-one, null/None handling, race conditions
- Reliability: missing error handling, resource leaks, unbounded retries
- Performance: N+1 query patterns, unbounded loops over external calls
- Breaking changes: public API/schema changes with no migration path

Call the `report_findings` tool exactly once with your findings for this \
file (an empty findings list is a valid and common result — most diffs \
have nothing worth flagging).
"""

REPORT_FINDINGS_TOOL = {
    "name": "report_findings",
    "description": "Report code review findings for this diff chunk.",
    "input_schema": {
        "type": "object",
        "properties": {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "line": {"type": "integer", "description": "1-indexed line number in the new file version"},
                        "category": {
                            "type": "string",
                            "enum": ["security", "correctness", "reliability", "performance", "breaking_change", "style"],
                        },
                        "severity": {"type": "string", "enum": ["blocking", "warning", "info"]},
                        "explanation": {"type": "string", "maxLength": MAX_EXPLANATION_CHARS},
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    },
                    "required": ["line", "category", "severity", "explanation", "confidence"],
                },
            }
        },
        "required": ["findings"],
    },
}


def _fit_explanation(text: str) -> str:
    """
    The model does not always respect maxLength. Flatten and truncate, so that
    one wordy finding cannot fail validation and skip the whole review.
    """
    text = " ".join(text.split())
    if len(text) <= MAX_EXPLANATION_CHARS:
        return text
    return text[: MAX_EXPLANATION_CHARS - 3] + "..."


class ChunkReviewer(Protocol):
    """Abstraction so the eval harness can swap in a deterministic fake (see eval/fakes.py)."""

    def review_chunk(self, chunk: FileChunk) -> tuple[list[Finding], int, int]:
        ...


class ClaudeChunkReviewer:
    """Real implementation, calling the Anthropic API."""

    def __init__(self, client: anthropic.Anthropic | None = None, model: str = MODEL):
        self.client = client or anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.model = model

    def review_chunk(self, chunk: FileChunk) -> tuple[list[Finding], int, int]:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            tools=[REPORT_FINDINGS_TOOL],
            tool_choice={"type": "tool", "name": "report_findings"},
            messages=[
                {
                    "role": "user",
                    "content": f"File: {chunk.file_path}\n\n```diff\n{chunk.diff_text}\n```",
                }
            ],
        )

        findings: list[Finding] = []
        for block in response.content:
            if block.type == "tool_use" and block.name == "report_findings":
                for raw in block.input.get("findings", []):
                    findings.append(
                        Finding(
                            file=chunk.file_path,
                            line=raw["line"],
                            category=raw["category"],
                            severity=raw["severity"],
                            explanation=_fit_explanation(raw["explanation"]),
                            confidence=raw["confidence"],
                        )
                    )

        return findings, response.usage.input_tokens, response.usage.output_tokens


def review_diff(diff_text: str, reviewer: ChunkReviewer) -> ReviewReport:
    """
    Top-level entry point used by both the CLI and the eval harness, so
    the eval harness is exercising the exact same aggregation logic that
    runs in CI — not a parallel reimplementation that could silently
    drift from production behavior.
    """
    chunks, files_skipped = parse_diff(diff_text)

    all_findings: list[Finding] = []
    total_input_tokens = 0
    total_output_tokens = 0
    files_seen: set[str] = set()

    for chunk in chunks:
        files_seen.add(chunk.file_path)
        findings, in_tok, out_tok = reviewer.review_chunk(chunk)
        all_findings.extend(findings)
        total_input_tokens += in_tok
        total_output_tokens += out_tok

    return ReviewReport(
        findings=all_findings,
        files_reviewed=len(files_seen),
        files_skipped=files_skipped,
        model=getattr(reviewer, "model", "unknown"),
        input_tokens=total_input_tokens,
        output_tokens=total_output_tokens,
    )
