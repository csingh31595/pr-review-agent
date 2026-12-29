# ADR-0005: Fail open on agent errors; fail closed only on an actual blocking finding

**Status:** Accepted
**Date:** 2026-11-12

## Context

This tool sits in the CI path for every PR once enabled. It depends on
an external API (Anthropic's), which can be rate-limited, briefly
unavailable, or return a malformed response; the diff itself could also
be malformed in a way the parser can't handle. None of these situations
are the PR author's fault, and none of them indicate anything about
whether the PR's actual code is safe to merge — but a naive
implementation that lets any exception propagate and fail the CI job
would block merges on tool outages, which is a worse outcome for the
team than the tool simply not running that time.

## Decision

`cli.py`'s `review` command wraps the entire review call in a
try/except. On any exception (API error, timeout, diff parse failure),
it logs the error loudly to CI output and exits **0** (success) —
explicitly fail-open. The only thing that causes a non-zero exit is a
genuine `BLOCKING` severity finding the model actually returned — a
successful review that found a real problem, not a failure to review at
all.

A skipped review must not look like a clean one, so `cli.py` also emits
a GitHub Actions warning and writes a "review skipped" comment, which
replaces any earlier review comment on the PR. The error details stay in
the log. A failure to post the comment (for example on fork PRs, whose
token is read-only) does not fail the job.

An explanation from the model that is too long is truncated rather than
rejected, so that it cannot skip the whole review.

## Alternatives considered

- **Fail closed on any error (rejected):** the "safe-sounding" default,
  but wrong for this tool's actual risk profile — unlike a required test
  suite (where "tests didn't run" should genuinely block merge, because
  you've lost your only signal), this tool is additive on top of human
  review, which still happens regardless. Blocking merges on this tool's
  own infrastructure problems would make it a reliability liability
  rather than a review aid, and would be the fastest way to get it
  disabled by the team entirely.
- **Retry indefinitely instead of failing open quickly (rejected):**
  masks real outages behind a slow CI job instead of surfacing them
  immediately; a bounded retry already exists inside the Anthropic
  client's default behavior, layered underneath this fail-open boundary,
  rather than adding a second, unbounded retry loop on top.
- **Silent fail-open, no log output (rejected):** would make a sustained
  outage (e.g., an expired API key) invisible — nobody would notice this
  tool had stopped reviewing anything until someone happened to look. The
  loud stderr message is deliberate so this shows up in CI logs even
  though the job still passes.

## Consequences

- A sustained, unnoticed outage is a real risk this design accepts in
  exchange for never blocking unrelated merges — mitigated by the loud
  error logging, but a production deployment of this pattern would want
  an explicit alert (e.g., "this tool has failed open N times in the
  last hour") rather than relying on someone noticing each PR's warning. Noted as a
  production gap, not built in this sample.
- This is the opposite default from the resilient-order-pipeline
  project's DLQ/retry design, which fails toward never silently dropping
  a payment event — a reminder that "fail open vs. fail closed" is a
  per-system decision driven by what's actually at stake, not a
  one-size-fits-all engineering principle.
