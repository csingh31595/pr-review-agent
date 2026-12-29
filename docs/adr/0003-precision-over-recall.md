# ADR-0003: Optimize for precision over recall, and make severity (not category) the thing that blocks merges

**Status:** Accepted
**Date:** 2026-11-11
**Related:** `eval/results/EVAL_RESULTS.md` (the over-flagging run)

## Context

A code review tool that a team doesn't trust gets its comments ignored,
then gets turned off — this is a known failure pattern for linters and
review bots generally, not specific to LLM-based ones, but LLMs make it
easy to generate large volumes of plausible-sounding-but-low-value
findings (a verbose model will readily produce a "correctness concern"
about a variable rename, as seen directly in the over-flagging scenario
recorded in `EVAL_RESULTS.md`). A tool with high recall but low precision
looks good on "did it ever mention the real bug" but is actually worse
than no tool, because it trains engineers to skim past its comments
entirely — including the one time it's right about something serious.

## Decision

Two separate mechanisms enforce this:

1. **The system prompt explicitly lists what NOT to flag** (style,
   missing tests, anything below genuine confidence) — see `agent.py`'s
   `SYSTEM_PROMPT`. This is a direct, continuously-tuned response to
   observed over-flagging, not a one-time setting.
2. **`severity`, not `category`, determines whether a finding blocks a
   merge** (`ReviewReport.should_block_merge` checks for `severity ==
   BLOCKING`, not for any particular category). This matters because it
   means a security finding the model is only lightly confident about
   can be surfaced as a `warning` rather than forced into a binary
   "security findings always block" rule that would otherwise push the
   model toward either never flagging security concerns under
   uncertainty, or over-blocking on low-confidence security guesses.

## Alternatives considered

- **Category-based blocking (e.g., "security and correctness always
  block, everything else is a warning") (rejected):** simpler to reason
  about, but conflates the model's confidence with the category label —
  a low-confidence security guess and a certain one would both force a
  merge block, which either makes blocking too trigger-happy or forces
  the model to suppress genuine-but-uncertain security findings entirely
  to avoid being a blocker on low-confidence output. Confidence-driven
  severity keeps these orthogonal.
- **Tune for recall instead, on the theory that a human reviewer filters
  false positives anyway (rejected):** this assumes reviewers will
  actually read every finding closely enough to filter it, which is
  exactly the assumption that breaks down once a tool has a reputation
  for noise — the EVAL_RESULTS.md over-flagging scenario is a small-scale
  demonstration of exactly this risk.

## Consequences

- This is a tradeoff, not a free win: a precision-optimized prompt will
  also suppress some genuinely borderline findings that a more
  aggressive prompt would have caught (lower recall as the direct cost
  of higher precision). The eval harness tracks both metrics
  specifically so this tradeoff is visible and adjustable, not accidental.
- Any future prompt change must be checked against
  `eval/run_eval.py --mode live` for *both* metrics, not just "did it
  still catch the known bugs" — a prompt change that pushes recall up by
  pushing precision down would look like an improvement on a
  recall-only readout and should not ship without the precision number
  alongside it.
