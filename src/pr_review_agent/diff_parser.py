"""
Parses a unified diff into per-file hunks, with filtering and chunking
rules that exist specifically to control LLM cost and avoid context
overflow on large PRs — see docs/adr/0002-diff-chunking-and-file-filtering.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from unidiff import PatchSet

# Files matching these patterns are never sent to the model: reviewing them
# wastes tokens on content that's either not human-authored (lockfiles,
# generated code) or not meaningfully reviewable as a diff (binaries,
# minified assets). This list is intentionally conservative — it's cheaper
# to miss reviewing a vendored file than to silently skip something that
# should have been checked, so additions to this list should be reviewed
# the same way a production config change would be.
SKIP_PATTERNS = (
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Cargo.lock",
    ".min.js",
    ".min.css",
    ".generated.",
    "/vendor/",
    "/node_modules/",
    "/dist/",
    "/build/",
)

# A single file's diff beyond this many changed lines is chunked into
# multiple review calls rather than sent whole. Large rewrites and
# generated migrations are exactly the files most likely to blow past a
# model's effective attention budget for a single call, producing findings
# anchored to the wrong line numbers — chunking keeps each call's context
# small enough that line-number attribution stays reliable.
MAX_LINES_PER_CHUNK = 400


@dataclass(frozen=True)
class FileChunk:
    file_path: str
    chunk_index: int
    total_chunks: int
    diff_text: str
    line_count: int


def should_skip(file_path: str) -> bool:
    return any(pattern in file_path for pattern in SKIP_PATTERNS)


def parse_diff(diff_text: str) -> tuple[list[FileChunk], int]:
    """
    Returns (chunks, files_skipped). Raises ValueError on a diff unidiff
    can't parse at all — callers should treat that as "nothing to review"
    rather than crash CI; see cli.py's handling.
    """
    patch = PatchSet(diff_text)
    chunks: list[FileChunk] = []
    files_skipped = 0

    for patched_file in patch:
        file_path = patched_file.path
        if should_skip(file_path):
            files_skipped += 1
            continue
        if patched_file.is_binary_file:
            files_skipped += 1
            continue

        file_diff_lines = str(patched_file).splitlines(keepends=True)
        total_lines = len(file_diff_lines)

        if total_lines <= MAX_LINES_PER_CHUNK:
            chunks.append(FileChunk(file_path, 0, 1, str(patched_file), total_lines))
            continue

        # Chunk on hunk boundaries where possible. A hunk too large for one
        # chunk is split, and each piece gets its own header so that line
        # numbers stay unambiguous.
        hunk_groups = _group_hunks_by_size(patched_file, MAX_LINES_PER_CHUNK)
        total = len(hunk_groups)
        for i, group_text in enumerate(hunk_groups):
            chunks.append(FileChunk(file_path, i, total, group_text, len(group_text.splitlines())))

    return chunks, files_skipped


def _group_hunks_by_size(patched_file, max_lines: int) -> list[str]:
    groups: list[str] = []
    current: list[str] = []
    current_size = 0

    header = f"--- {patched_file.source_file}\n+++ {patched_file.target_file}\n"

    hunk_texts = (text for hunk in patched_file for text in _split_hunk(hunk, max_lines))
    for hunk_text in hunk_texts:
        hunk_lines = len(hunk_text.splitlines())
        if current and current_size + hunk_lines > max_lines:
            groups.append(header + "".join(current))
            current = []
            current_size = 0
        current.append(hunk_text)
        current_size += hunk_lines

    if current:
        groups.append(header + "".join(current))

    return groups or [header]


def _split_hunk(hunk, max_lines: int) -> list[str]:
    """Returns the hunk as one or more hunks of at most max_lines, header included."""
    if len(str(hunk).splitlines()) <= max_lines:
        return [str(hunk)]

    lines = list(hunk)
    body_size = max_lines - 1
    # An empty side is numbered from the line *before* the hunk.
    source_line = hunk.source_start + (hunk.source_length == 0)
    target_line = hunk.target_start + (hunk.target_length == 0)

    pieces = []
    for start in range(0, len(lines), body_size):
        body = lines[start : start + body_size]
        source_length = sum(line.is_context or line.is_removed for line in body)
        target_length = sum(line.is_context or line.is_added for line in body)
        header = (
            f"@@ -{source_line - (source_length == 0)},{source_length} "
            f"+{target_line - (target_length == 0)},{target_length} @@\n"
        )
        pieces.append(header + "".join(str(line) for line in body))
        source_line += source_length
        target_line += target_length

    return pieces
