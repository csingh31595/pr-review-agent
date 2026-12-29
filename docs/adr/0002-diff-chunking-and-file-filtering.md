# ADR-0002: Diff chunking by hunk boundary, and file-pattern filtering

**Status:** Accepted
**Date:** 2026-11-10

## Context

Two distinct cost/quality problems show up on real PRs, not the small
labeled examples in `eval/labeled_prs/`:

1. **Noise files.** A dependency lockfile update or a generated migration
   can be thousands of lines of diff that no human reviewer would read
   line-by-line either — sending it to the model wastes tokens reviewing
   content that isn't meaningfully "authored" and won't produce useful
   findings.
2. **Large genuine files.** A large, legitimately-authored file change
   (a big refactor, a new module) can exceed what the model can
   attend to reliably in one call — in practice, line-number attribution
   gets less reliable as a single context window holds more unrelated
   hunks, because the model has to track position across a longer
   input.

## Decision

- Files matching a maintained skip-list of patterns (lockfiles, `.min.*`,
  `/vendor/`, `/node_modules/`, `/dist/`, `/build/`, generated-file
  markers) are excluded before any model call, and counted in
  `files_skipped` so this is visible in the report rather than silent.
- Files whose diff exceeds `MAX_LINES_PER_CHUNK` (400) are split into
  multiple review calls, chunked on hunk boundaries where possible. A
  single hunk too large for one call is split, and each piece gets its
  own hunk header, so line numbers stay unambiguous. (Originally hunks
  were never split, which let an oversized hunk through whole.)

## Alternatives considered

- **Review every file unconditionally (rejected):** the simplest option,
  but burns cost on lockfiles/generated code for zero review value, and
  degrades line-attribution reliability on genuinely large diffs.
- **Truncate large files instead of chunking (rejected):** silently
  reviewing only the first N lines of a large file means the back half
  of a large, risky change gets no review at all, with no visible signal
  that this happened — the same "confidently wrong" failure mode ADR-0001
  is trying to avoid, just at the file-selection layer instead of the
  output-parsing layer.
- **A configurable, per-repo skip-list instead of a hardcoded one
  (deferred, noted as a production gap):** a real deployment across
  multiple repos would want this list to be per-repo configurable (one
  team's "generated" directory convention isn't universal) — not
  implemented here to keep the sample's cost/behavior easy to reason
  about end to end.

## Consequences

- The pieces of a split hunk are reviewed separately, so a problem that
  spans the boundary between two pieces can be missed.
- `files_skipped` must be surfaces in the PR comment (it is — see
  `github_comment.py`) so "the tool didn't comment on anything in this
  PR" is distinguishable from "the tool reviewed this file and found
  nothing," which are very different levels of assurance.
- The skip-list is a point of trust: adding a real source file to it
  by mistake means that file silently never gets reviewed. Changes to
  `SKIP_PATTERNS` should get the same scrutiny as a change to the
  system prompt.
