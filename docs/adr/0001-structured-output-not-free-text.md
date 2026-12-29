# ADR-0001: Structured output via tool-use, not free-text parsing

**Status:** Accepted
**Date:** 2026-11-10

## Context

An LLM-based review tool needs to turn findings into decisions: does this
block a merge, what does the PR comment say, does the eval harness count
it as a true or false positive. All of that requires parsing the model's
output into typed fields (file, line, category, severity). Asking the
model to write prose ("I found an issue on line 12 where...") and
regex-parsing it back out is fragile in a specific way: any prompt change
or model update can shift phrasing just enough to break the regex
silently, and a silently-broken parser means zero findings ever reach the
PR comment — a false negative that looks, from the outside, like
"the tool reviewed this and found nothing," which is the worst possible
failure mode for a review tool (confidently wrong, not visibly broken).

## Decision

Use Claude's tool-use feature: define a `report_findings` tool with a
strict JSON schema (see `schema.py`), force the model to call it
(`tool_choice={"type": "tool", "name": "report_findings"}`), and parse the
tool's structured `input` directly into Pydantic models. There is no
free-text parsing step anywhere in the pipeline.

## Alternatives considered

- **Prompt the model to output JSON directly in its text response
  (rejected):** better than prose, but still requires string-finding the
  JSON block and handling cases where the model adds commentary before or
  after it, or produces near-valid JSON with a trailing comma. Tool-use
  with a forced tool choice eliminates this category of failure
  entirely — the API guarantees the tool call's `input` matches the
  schema's required fields.
- **A second LLM call to "extract structured data from this review"
  (rejected):** doubles cost and latency for a problem tool-use already
  solves in one call.

## Consequences

- The system prompt and the tool schema must stay in sync by hand (there
  is no single source of truth generating both) — a mismatch (e.g. a
  category in the prompt's "DO flag" list that isn't in the schema's
  enum) would silently fail validation. Added as an explicit check in
  code review for any change to `agent.py` or `schema.py`.
- Pydantic validation (e.g. `Category` enum, `confidence` bounds) gives a
  second layer of defense: even if the model's tool call somehow produced
  an out-of-schema value, Pydantic raises rather than silently accepting
  it, which surfaces as a visible error in CI rather than a silently
  malformed finding.
