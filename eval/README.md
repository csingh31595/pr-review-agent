# Eval harness

## Running it

```bash
# Harness self-check — no API key needed, no network call. Run this
# first, and any time run_eval.py's scoring logic changes.
python eval/validate_harness.py

# Real eval against the live Claude API — costs tokens, needs
# ANTHROPIC_API_KEY set.
python eval/run_eval.py --mode live --save

# The two scripted demo scenarios behind EVAL_RESULTS.md, reproducible
# without an API key.
python eval/_record_demo_runs.py
```

## Adding a new labeled case

1. Create `eval/labeled_prs/pr_NNN_short_description.diff` — a real
   unified diff (`git diff` output, or hand-written — see the existing
   10 for the format).
2. Create the matching `.json` label file with the same base name:
   ```json
   {
     "pr_id": "pr_NNN_short_description",
     "description": "One sentence on what the diff does and why it matters.",
     "should_block_merge": true,
     "expected_findings": [
       {"file": "path/in/diff.py", "line": 42, "category": "security"}
     ]
   }
   ```
3. **Verify the line number against the actual diff**, not by counting in
   your head — this project's own first version had 5 of 10 cases with
   wrong expected line numbers, caught only by running the parser and
   checking its output directly (see `docs/adr/0004`). A quick way to
   check:
   ```bash
   python3 -c "
   import sys; sys.path.insert(0, 'src')
   from pr_review_agent.diff_parser import parse_diff
   chunks, _ = parse_diff(open('eval/labeled_prs/pr_NNN_short_description.diff').read())
   print(chunks)
   "
   ```
4. Run `validate_harness.py` — it will include your new case
   automatically (it loads every file in `labeled_prs/`) and should still
   report 100% if you also add it to `fixtures_perfect.py`'s logic (it's
   automatic — `build_perfect_fixture` reads straight from the label
   files).

## Why both a "scripted" and "live" mode exist

`--mode scripted` with an empty fixture is what a lightweight CI check on
*this* repo would run — it proves the harness code itself executes
without needing network access or an API key, which matters because this
repo is also meant to be clonable and runnable by someone without an
Anthropic API key just to read the code. `--mode live` is the one whose
numbers actually mean something about the agent's quality, and is what
belongs in `EVAL_RESULTS.md` as a real (not scripted-demo) entry.
