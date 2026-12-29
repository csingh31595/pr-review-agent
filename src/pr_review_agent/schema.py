"""
The structured output contract between the LLM and everything downstream
(the GitHub comment formatter, the eval harness, CI pass/fail logic).

See docs/adr/0001-structured-output-not-free-text.md for why this exists
as a strict schema rather than parsing prose with regex. Every field here
is deliberately minimal: category and severity drive automated decisions
(does this block merge, does this count against eval precision), while
`explanation` is the only free-text field, reserved for the one thing a
human reviewer actually needs that a category label can't convey.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Category(str, Enum):
    """
    Closed set, deliberately small. An open-ended category field invites
    the model to invent plausible-sounding-but-inconsistent labels across
    runs, which breaks both eval scoring (ADR-0004) and any automation
    that branches on category (e.g. "security findings always block
    merge, style findings never do").
    """

    SECURITY = "security"  # injection, secrets, auth/authz bypass, unsafe deserialization
    CORRECTNESS = "correctness"  # logic bugs, off-by-one, null handling, race conditions
    RELIABILITY = "reliability"  # missing error handling, resource leaks, timeout gaps
    PERFORMANCE = "performance"  # N+1 queries, unbounded loops, missing indexes implied by query shape
    BREAKING_CHANGE = "breaking_change"  # public API/schema/contract changes without a migration path
    STYLE = "style"  # naming, formatting, convention — never blocks merge, see ADR-0003


class Severity(str, Enum):
    """
    Drives automated merge-blocking behavior (see ADR-0003 for the
    precision/recall tradeoff behind where these thresholds sit).
    """

    BLOCKING = "blocking"  # should not merge without a human looking at this
    WARNING = "warning"  # merge is fine, but flag for the author/reviewer
    INFO = "info"  # informational only, e.g. a style note


class Finding(BaseModel):
    file: str
    line: int = Field(ge=1, description="1-indexed line number in the NEW version of the file")
    category: Category
    severity: Severity
    explanation: str = Field(min_length=1, max_length=500)
    confidence: float = Field(ge=0.0, le=1.0, description="Model's own confidence; see ADR-0003")

    @field_validator("explanation")
    @classmethod
    def no_quoted_code_dump(cls, v: str) -> str:
        # Guard against the model pasting large verbatim code blocks into
        # the explanation instead of describing the issue — keeps PR
        # comments readable and keeps this from becoming a second copy of
        # the diff.
        if v.count("\n") > 5:
            raise ValueError("explanation should be a short description, not a code block")
        return v


class ReviewReport(BaseModel):
    """The full output for one PR review run."""

    findings: list[Finding]
    files_reviewed: int
    files_skipped: int = Field(
        default=0,
        description="Files excluded from review, e.g. generated files, lockfiles, binaries — see ADR-0002",
    )
    model: str
    input_tokens: int
    output_tokens: int

    @property
    def blocking_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == Severity.BLOCKING]

    @property
    def should_block_merge(self) -> bool:
        return len(self.blocking_findings) > 0
