# Design: PR Review Agent

## Context

LLM review bots in CI are easy to prototype and hard to trust. In this one, an
LLM reviews a diff and produces structured, confidence-scored findings, and the
part that is hardest to get right is made visible: **how do you know if it's
actually good, not just plausible?**

## The core problem this design solves

Anyone can prompt an LLM to "review this code and point out problems."
The hard parts, in order of how often they're skipped:

1. **Getting structured, reliable output** the rest of a CI pipeline can
   act on (ADR-0001).
2. **Controlling cost and preserving line-attribution accuracy** on real,
   large PRs rather than small demo diffs (ADR-0002).
3. **Measuring whether it's actually any good** — not "I tried it on
   three PRs and it seemed smart," but a labeled dataset and a repeatable
   score (ADR-0004).
4. **Tuning for precision over recall**, because an LLM reviewer's
   default failure mode is confidently flagging harmless things, and
   that failure mode is what gets a tool disabled, not missed bugs
   (ADR-0003, and the recorded over-flagging run in EVAL_RESULTS.md).
5. **Deciding what happens when the tool itself fails** — a question
   every CI integration has to answer and most don't answer deliberately
   (ADR-0005).

## Architecture

```mermaid
flowchart LR
    PR[PR opened/updated] --> GHA[GitHub Actions]
    GHA --> DIFF[git diff]
    DIFF --> PARSE[diff_parser.py<br/>filter + chunk]
    PARSE --> AGENT[agent.py<br/>Claude tool-use call, per chunk]
    AGENT --> REPORT[ReviewReport<br/>aggregated findings]
    REPORT --> COMMENT[github_comment.py]
    REPORT --> GATE{should_block_merge?}
    COMMENT --> PRC[Posted/updated PR comment]
    GATE -->|yes| FAIL[CI job fails]
    GATE -->|no| PASS[CI job passes]
```

## Manual path: the `/pr-review` skill

`.claude/skills/pr-review/SKILL.md` applies the same kind of review rules
inside a Claude Code session, for use without an API key or CI setup. It is a
companion to the agent, not a substitute: it has no enforced output schema, it
does not gate merges, and the eval harness does not measure it.

## Why this matters more than the code itself

The single most important file in this repo, for anyone evaluating
whether I understand how to ship LLM-based tooling responsibly, is
`eval/results/EVAL_RESULTS.md` — not `agent.py`. Anyone can write a
system prompt that sounds reasonable. The eval harness is what turns
"sounds reasonable" into a measurement, on a dataset where the harness's own
scoring logic is independently verified. The precision and recall figures
recorded so far come from scripted reviewers; the model itself has not been
measured yet. Keeping that distinction clear is the
actual skill this repo is trying to demonstrate.

## What I'd do differently at scale

- **Eval dataset needs to grow past 10 cases** (noted directly in
  EVAL_RESULTS.md) — enough to validate harness mechanics, not enough to
  trust a small metric delta between two prompt versions as meaningful.
  30–50 cases, several per category, would be the right size before using
  eval results to gate a prompt change in CI for real.
- **Per-repo configurable file-skip patterns** (ADR-0002) — a real
  multi-repo deployment needs this to be configuration, not a hardcoded
  list in the tool itself.
- **An LLM-as-judge second pass for borderline findings**, once the
  labeled set is large enough that exact structured-field matching
  becomes the bottleneck rather than the clearest signal (noted in
  ADR-0004 as not worth the added complexity yet, at this dataset size).
- **Outage alerting for the fail-open path** (ADR-0005) — a skipped
  review is flagged on its own PR, but nothing aggregates them, so a
  sustained API outage has to be noticed by hand; production use needs an explicit alert on a rising
  fail-open rate.
- **Cost tracking dashboard** — `ReviewReport` already tracks
  input/output tokens per run; a real deployment across many repos needs
  this rolled up somewhere visible (cost per PR, cost per team) rather
  than only visible in each individual report.

## How I'd roll this out to a 14-person team

1. **Ship it in "comment only" mode first** (`--no-fail-on-blocking`) for
   2–3 weeks before letting it block any merge. The goal of this phase is
   collecting real precision data on the team's actual PRs, not CI
   enforcement — which is exactly why the eval harness exists
   independent of live usage: you want the *labeled* precision number
   from `run_eval.py`, and the *felt* precision from engineers' reactions
   to real comments, to roughly agree before trusting either.
2. **Make it trivially easy to report a bad finding** — a thumbs-down
   reaction on the PR comment, tracked and periodically turned into new
   labeled eval cases (closing the loop between production usage and
   `eval/labeled_prs/`, per ADR-0004's point about the dataset needing to
   grow from real findings, not just stay static).
3. **Only enable `--fail-on-blocking` once two consecutive weeks show
   zero engineer complaints about a specific finding being wrong** — and
   announce the change explicitly, rather than silently flipping a flag,
   since "a bot can now block my merge" is a meaningfully bigger ask of
   the team's trust than "a bot leaves comments."
4. **Review prompt changes in the same PR process as any other
   production change** — a system prompt is production logic, and ADR-0004
   says explicitly that a prompt change needs a before/after eval run
   attached to its PR, the same way a performance-sensitive change would
   need a benchmark attached.
