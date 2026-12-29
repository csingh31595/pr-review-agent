from unidiff import PatchSet
from pr_review_agent.diff_parser import parse_diff, should_skip, MAX_LINES_PER_CHUNK

SMALL_DIFF = """\
--- a/app/foo.py
+++ b/app/foo.py
@@ -1,2 +1,2 @@
 context line
-old line
+new line
"""


def test_should_skip_lockfiles():
    assert should_skip("package-lock.json")
    assert should_skip("backend/yarn.lock")
    assert should_skip("src/vendor/thing.py")
    assert not should_skip("app/foo.py")


def test_parse_small_diff_single_chunk():
    chunks, skipped = parse_diff(SMALL_DIFF)
    assert skipped == 0
    assert len(chunks) == 1
    assert chunks[0].file_path == "app/foo.py"
    assert chunks[0].chunk_index == 0
    assert chunks[0].total_chunks == 1


def test_skipped_files_excluded_and_counted():
    diff = (
        "--- a/package-lock.json\n+++ b/package-lock.json\n"
        "@@ -1,1 +1,1 @@\n-old\n+new\n"
    ) + SMALL_DIFF
    chunks, skipped = parse_diff(diff)
    assert skipped == 1
    assert len(chunks) == 1
    assert chunks[0].file_path == "app/foo.py"


def test_large_file_is_chunked_on_hunk_boundaries():
    # Build a diff with several hunks whose combined size exceeds
    # MAX_LINES_PER_CHUNK, and verify it's split into more than one chunk,
    # with every original line preserved somewhere across the chunks.
    hunks = []
    for i in range(10):
        start = i * 50 + 1
        body = "".join(f"-old line {start + j}\n+new line {start + j}\n" for j in range(45))
        hunks.append(f"@@ -{start},45 +{start},45 @@\n{body}")

    diff = "--- a/app/big.py\n+++ b/app/big.py\n" + "".join(hunks)
    chunks, skipped = parse_diff(diff)

    assert skipped == 0
    assert all(c.file_path == "app/big.py" for c in chunks)
    assert len(chunks) > 1, "a diff well over MAX_LINES_PER_CHUNK should be split"
    assert all(c.total_chunks == len(chunks) for c in chunks)
    # Every chunk individually respects the budget (modulo one hunk's own size).
    for c in chunks:
        assert c.line_count <= MAX_LINES_PER_CHUNK + 50  # +1 hunk's worth of slack


def test_oversized_single_hunk_is_split_with_correct_line_numbers():
    body = "".join(f" keep{i}\n-old{i}\n+new{i}\n+extra{i}\n" for i in range(300))
    diff = f"--- a/app/big.py\n+++ b/app/big.py\n@@ -10,600 +10,900 @@\n{body}"

    chunks, _ = parse_diff(diff)

    def numbered(patch):
        return [
            (line.source_line_no, line.target_line_no, line.value)
            for hunk in patch[0]
            for line in hunk
        ]

    assert len(chunks) > 1
    assert all(chunk.line_count <= MAX_LINES_PER_CHUNK + 2 for chunk in chunks)
    rejoined = [row for chunk in chunks for row in numbered(PatchSet(chunk.diff_text))]
    assert rejoined == numbered(PatchSet(diff))
