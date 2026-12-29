# ADR-0004: Eval-driven development — the labeled dataset is a regression suite, not a one-time demo

**Status:** Accepted
**Date:** 2026-11-11

## Context

Traditional unit tests don't work well for an LLM-backed component: the
same prompt and input can reasonably produce slightly different wording
across calls, and "does the output exactly equal this fixture" is both
too strict (penalizes harmless wording variation) and, if loosened
naively, too permissive (string-contains checks pass on trivially wrong
output). Without something in this gap, prompt changes get evaluated by
a developer eyeballing a handful of examples, which doesn't scale and
doesn't catch regressions on cases they didn't happen to re-check.

## Decision

The labeled dataset in `eval/labeled_prs/` plus `run_eval.py`'s scoring
(block-decision accuracy, finding-level precision/recall) function as a
regression suite: any change to `agent.py`'s system prompt, the schema,
or the chunking logic should be run through `eval/run_eval.py --mode
live` before merging, with the resulting precision/recall/accuracy
numbers compared against the last recorded run in `EVAL_RESULTS.md` —
the same discipline a normal regression suite gets, adapted to metrics
that are inherently probabilistic rather than pass/fail per case.

Additionally, `eval/validate_harness.py` is a true unit test — it checks
the harness's own scoring logic against a scripted, deterministic
reviewer, independent of model quality. This exists because an eval
harness with a scoring bug that happens to always report high numbers is
worse than no eval harness: it creates false confidence. This script
must pass before trusting any live run's numbers.

## Alternatives considered

- **Manual spot-checking of outputs on a handful of examples before
  shipping a prompt change (rejected as the sole method):** doesn't scale,
  doesn't catch regressions on cases outside what was manually spot-checked,
  and produces no artifact a reviewer can look at later to understand why
  a prompt was written the way it was.
- **Exact-match assertions on model output (rejected):** too brittle for
  non-deterministic text generation; would need constant maintenance
  disconnected from whether the tool is actually getting better or worse
  at its actual job.
- **LLM-as-judge scoring (considered, not used for this dataset size):**
  using a second model call to grade the first model's findings against
  a rubric is a reasonable approach at larger eval-set scale, but adds
  its own cost, latency, and judge-calibration problem for a 10-case
  set where exact structured-field matching (file + category + line
  within tolerance) is both sufficient and strictly more interpretable
  when a case fails.

## Consequences

- The labeled dataset needs to grow and stay representative as real
  false positives/negatives are found in production usage — treating it
  as "done" at 10 cases (as this sample currently is — see
  EVAL_RESULTS.md "Next steps") would let the eval harness quietly
  stop reflecting real-world PR shapes.
- Every new labeled case needs the same line-number care documented in
  `eval/labeled_prs/` — a label with an incorrect expected line number
  (an actual bug caught and fixed while building this dataset — the
  initial hand-written line numbers in 5 of the first 10 cases were
  wrong) silently corrupts the precision/recall numbers rather than
  failing loudly, which is exactly why `validate_harness.py` exists as a
  check on the harness math independent of label correctness.
