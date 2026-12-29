---
name: update-ai-pricing
description: Update ai-commit prices from official provider sources and add supported models. Only for the text-first-starter repository. Never commits.
disable-model-invocation: true
---

# Update ai-commit prices

Use this only when the user explicitly invokes it: `/update-ai-pricing` in Claude Code and GitHub Copilot,
`$update-ai-pricing` in Codex. Work through the steps without asking for approval except where a change conflicts
with the user's work. The user reviews the uncommitted result.

## 1. Prepare

Check `git status --short` and the relevant diffs. Do not overwrite pre-existing changes to prices or related tests;
if your changes would conflict, ask the user before proceeding.

Read [pricing.json](../../../template/.ai-commit/pricing.json), the cost section of
[the log guide](../../../template/doc/ai-log/README.md#tokens-and-cost), and the pricing functions in
[`claude.py`](../../../template/.ai-commit/clients/claude.py),
[`codex.py`](../../../template/.ai-commit/clients/codex.py), and
[`copilot.py`](../../../template/.ai-commit/clients/copilot.py).
Edit the file in `template/`, not through the `.ai-commit` link.

## 2. Verify and update

Read the current official pages linked by each provider's `source` and `model_sources`, and official model or
pricing pages needed to verify individual entries. Use official archived information for older models where available.
If a page cannot be accessed or a rate is absent, report it. Do not use memory, search-result snippets or a similar
model's price as evidence. Record the source URL for each finding.

For each provider:

1. Check every existing rate and applicable condition, including historical models. Preserve existing model IDs
   and unverifiable values; never silently remove them. Apply independently verified changes even if another
   entry cannot be verified.
2. Discover new models relevant to Claude Code or Codex from official client and provider documentation. Add a
   model only when official evidence identifies the exact client model ID and every rate and condition needed
   to price it correctly. Report candidates that cannot be verified or represented by the current estimator;
   do not guess or change the estimator's semantics. Update source links if official evidence warrants it.
3. Use USD per million tokens and preserve the existing schema, including cache reads and writes, fast mode,
   long-prompt thresholds and rates. Respect each client's model matching and pricing rules. In particular,
   GitHub prices recorded Copilot charges using `ai_credit_usd`; verify that credit price independently,
   not a per-model token price.
4. If the entire provider block has been verified, set its `as_of` to today's verification date even when
   no rates changed. A second run on the same day keeps the same date. If any existing rate or other required
   information cannot be verified, keep the previous `as_of` date. Report the missing evidence and explain
   that the date is not a full verification of any newly changed rates.

## 3. Test and report

Update price-sensitive expectations in [`test_cost.py`](../../../tests/skills/ai-commit/test_cost.py) when
prices change. Add focused cost tests for new pricing shapes or edge cases when needed. Run the entire test suite
as described in [AGENTS.md](../../../AGENTS.md).

Report each provider's date, changed rates with old and new values, added models, evidence URLs, and anything
unverified or unsupported. Include the test results and any failures. If nothing changed besides verified dates,
say so. Never stage or commit changes.
