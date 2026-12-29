# PR Review Agent

An agent that reviews a pull request with Claude, posts its findings as one
comment, and fails the check when a finding is serious enough to block a merge.

**Contents:** [Purpose](#purpose) · [How it works](#how-it-works) ·
[Tech stack](#tech-stack) · [Design decisions](#design-decisions) ·
[Run it](#run-it) · [GitHub Actions](#github-actions) ·
[Manual review skill](#manual-review-skill) · [Test it](#test-it) ·
[Change the review rules](#change-the-review-rules) ·
[Scope and next steps](#scope-and-next-steps) · [Project layout](#project-layout)

## Purpose

Asking a model to "review this code" is easy. The design work is in making the
answer safe to act on in CI:

| What goes wrong | Risk | How this app handles it |
|---|---|---|
| The model answers in free text | Pipeline cannot act on it | Findings come back through a forced tool call with a fixed schema |
| It flags trivia | The team stops reading it | The prompt says what not to flag; only `blocking` findings fail the check |
| A large diff | High cost, wrong line numbers | Generated files are skipped and large files split into chunks |
| The API is down or the key is wrong | Every merge is blocked | It fails open: the job passes, with a warning and a "review skipped" comment |
| A prompt change makes it worse | Nobody notices | A labeled dataset scores precision, recall and the block decision |

The scoring harness is verified, but **the model's review quality has not been
measured yet**: no live evaluation run is recorded in
[`EVAL_RESULTS.md`](eval/results/EVAL_RESULTS.md).

## How it works

```mermaid
flowchart LR
    PR[PR opened or updated] --> GHA[GitHub Actions]
    GHA --> DIFF[git diff]
    DIFF --> PARSE[Filter and chunk]
    PARSE --> AGENT[Claude, one call per chunk]
    AGENT --> REPORT[ReviewReport]
    REPORT --> COMMENT[Post or update PR comment]
    REPORT --> GATE{Any blocking finding?}
    GATE -->|yes| FAIL[Job fails]
    GATE -->|no| PASS[Job passes]
```

1. The diff is parsed, skipped files are dropped and large files are split.
2. Each chunk goes to Claude with the review rules.
3. Claude returns findings: line, category, severity, explanation, confidence.
4. The findings are combined into one report and formatted as a comment.
5. A `blocking` finding makes the command exit with status 1.

## Tech stack

| Component | Role here |
|---|---|
| **Python 3.11+** | Language |
| **Anthropic SDK** | Calls Claude with a forced tool choice |
| **Pydantic** | Validates findings against the schema |
| **unidiff** | Parses diffs |
| **Click** | Command line |
| **pytest** | Unit tests |
| **GitHub Actions** | Runs the review on pull requests |

## Design decisions

Each has a longer record in [`docs/adr/`](docs/adr).

- **Structured output, not prose parsing** ([ADR-0001](docs/adr/0001-structured-output-not-free-text.md)).
- **Skip and chunk before calling the model** ([ADR-0002](docs/adr/0002-diff-chunking-and-file-filtering.md)).
- **Precision over recall** ([ADR-0003](docs/adr/0003-precision-over-recall.md)).
  A missed issue can still be caught by a human; noisy comments get the tool turned off.
- **A labeled dataset as a regression suite** ([ADR-0004](docs/adr/0004-eval-driven-development.md)).
- **Fail open on agent errors** ([ADR-0005](docs/adr/0005-fail-open-on-agent-errors.md)).

## Run it

**You need:** Python 3.11 or later, and an
[Anthropic API key](https://console.anthropic.com) for real reviews. On macOS:

```bash
brew install python@3.12
```

**Install** (from the project folder):

```bash
"$(brew --prefix python@3.12)/bin/python3.12" -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

**Review your local changes:**

```bash
read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY   # paste the key, press Enter
git diff main > pr.diff
pr-review-agent review --diff pr.diff --comment comment.md
cat comment.md
```

## GitHub Actions

The workflow is in [`.github/workflows/pr-review.yml`](.github/workflows/pr-review.yml).

### Set it up for this repository

1. Create an API key at [console.anthropic.com](https://console.anthropic.com)
   and add credit under **Billing**.
2. In the GitHub repository, open **Settings → Secrets and variables →
   Actions → New repository secret**. Name it `ANTHROPIC_API_KEY` and paste the
   key. With the GitHub CLI: `gh secret set ANTHROPIC_API_KEY`.
3. Push the workflow file to `main`.
4. Open a pull request from a branch in the same repository:

   ```bash
   git switch -c try-review
   # make a change
   git commit -am "Try the review agent"
   git push -u origin try-review
   gh pr create --fill
   ```

5. Check the **Actions** tab. The log of the "Run review" step should show
   `Reviewed N file(s), ...`. If the review could not run, the job still passes,
   but the run shows a "PR review skipped" warning and the PR gets a comment
   saying so.

The workflow already requests the permission it needs to comment
(`pull-requests: write`). Pull requests from forks do not receive repository
secrets, so they are not reviewed.

### Use it in another repository

1. Copy `.github/workflows/pr-review.yml` into that repository.
2. Replace the install command `pip install -e .` with:

   ```yaml
   run: pip install git+https://github.com/csingh31595/pr-review-agent.git
   ```

   This works as written only if this repository is public.
3. Add the `ANTHROPIC_API_KEY` secret there, as above.

### Roll it out gently

To comment without failing the check, add `--no-fail-on-blocking` to the
`pr-review-agent review` command. Once you trust the findings, remove it, and
require the `review` check in the branch protection rules for `main`.

## Manual review skill

`/pr-review` runs a similar review inside Claude Code. It needs no API key, only
a signed-in Claude Code, plus `gh` to read pull requests.

```
/pr-review 12          # PR #12 of this repo
/pr-review <PR URL>    # any PR your GitHub login can access
/pr-review             # local changes against main
```

It posts a comment only if you ask, and it does not gate merges. The eval
harness does not measure it. To use it from any project, copy
`.claude/skills/pr-review/` to `~/.claude/skills/`.

## Test it

None of these need an API key:

```bash
pytest tests/ -v                  # unit tests: schema, diff parsing, agent output, comment format
python eval/validate_harness.py   # checks the scoring logic
python eval/_record_demo_runs.py  # reproduces the scripted before/after runs
```

The live evaluation calls Claude on 10 labeled diffs and needs a key:

```bash
python eval/run_eval.py --mode live --save
```

## Change the review rules

| What to change | Agent | Skill |
|---|---|---|
| What to flag and what blocks | `SYSTEM_PROMPT` in `agent.py` | Section 3 of `SKILL.md` |
| Files to skip | `SKIP_PATTERNS` in `diff_parser.py` | Section 2 |
| Safety instructions | | Sections 1 and 5 |

The two sets of rules are separate, so update both to keep them in step. A new
category also goes in `schema.py` and the tool definition in `agent.py`. After
changing the agent, run the tests and `validate_harness.py`.

The skill's rules are written instructions, not enforced limits. To block
commands, use permission rules in `.claude/settings.json`.

## Scope and next steps

| Current scope | Next step |
|---|---|
| No live evaluation recorded | Run it and log the results |
| 10 labeled cases | Grow to 30–50 |
| A split hunk loses the context shared between its pieces | Overlap the pieces |
| A skipped review warns only on its own PR | Alert when reviews are repeatedly skipped |
| Skip patterns are fixed in code | Per-repository configuration |

## Project layout

```
src/pr_review_agent/       Schema, diff parsing, agent, CLI, comment formatting
tests/                     Unit tests
eval/labeled_prs/          10 labeled diffs with expected findings
eval/run_eval.py           Scoring harness
eval/results/              Run log
docs/DESIGN.md             Tradeoffs, scaling, rollout plan
docs/adr/                  Architecture Decision Records
.claude/skills/pr-review/  Manual review skill
.github/workflows/         GitHub Actions workflow
```
