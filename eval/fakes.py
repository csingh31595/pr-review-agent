"""
A deterministic stand-in for ClaudeChunkReviewer, used two ways:

1. `ScriptedReviewer` replays pre-recorded model outputs for a specific
   eval run (see run_eval.py --mode scripted) — lets the harness mechanics
   (scoring, aggregation, reporting) be exercised and tested without an
   API key or network access, e.g. in a lightweight CI check on this repo
   itself.
2. In `--mode live`, run_eval.py uses the real ClaudeChunkReviewer instead
   — that's the mode whose results are recorded in EVAL_RESULTS.md, since
   a fake reviewer's precision/recall against labeled data would be
   trivially 100% by construction and would prove nothing.
"""

from __future__ import annotations

from pr_review_agent.diff_parser import FileChunk
from pr_review_agent.schema import Finding


class ScriptedReviewer:
    """Returns pre-recorded findings keyed by file path, ignoring chunk content."""

    def __init__(self, scripted: dict[str, list[Finding]]):
        self.scripted = scripted
        self.model = "scripted-fake"

    def review_chunk(self, chunk: FileChunk) -> tuple[list[Finding], int, int]:
        return self.scripted.get(chunk.file_path, []), 0, 0
