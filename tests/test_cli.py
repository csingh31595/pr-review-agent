from click.testing import CliRunner

from pr_review_agent import cli


def test_failed_review_passes_but_says_it_was_skipped(tmp_path, monkeypatch):
    def boom():
        raise RuntimeError("secret detail")

    monkeypatch.setattr(cli, "ClaudeChunkReviewer", boom)
    diff, comment = tmp_path / "pr.diff", tmp_path / "comment.md"
    diff.write_text("")

    result = CliRunner().invoke(cli.main, ["review", "--diff", str(diff), "--comment", str(comment)])

    assert result.exit_code == 0
    assert "::warning" in result.output
    assert "review skipped" in comment.read_text()
    assert "secret detail" not in comment.read_text()
