---
title: "Record copilot ai credits"
date: "2026-12-29T16:22:28+01:00"
started: "2026-12-29T15:59:12+01:00"
sessions: ["01a2c24c-e216-7742-a82e-072a16d0aa50"]
clients: ["codex"]
notes: []
models: ["gpt-6.3-astra"]
codex_version: "0.180.0-alpha.5.1"
effort: "high"
human_edits: "unspecified"
human_edits_measured: "no staged file to compare with AI edits"
prompts: 3
decisions:
  answers: 0
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 56
subagent_api_calls: 0
tool_calls: 61
tokens:
  input: 110370
  output: 17439
  cache_write: 0
  cache_read: 4611797
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 3.4252
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Record copilot ai credits

| | |
|---|---|
| Session(s) | `01a2c24c-e216-7742-a82e-072a16d0aa50` |
| Time | 2026-12-29 15:59 – 2026-12-29 16:22 |
| Model(s) | gpt-6.3-astra |
| Codex | 0.180.0-alpha.5.1 |
| Effort | high |
| Prompts | 3 |
| Other user decisions | none recorded |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 56 (+ 0 by subagents) |
| Tool calls | exec × 53, apply_patch × 8 |
| **Estimated cost** | **$3.43** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 17,439 | $0.70 |
| Input (uncached) | 110,370 | $0.88 |
| Cache writes | 0 | $0.00 |
| Cache reads | 4,611,797 | $1.84 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 15:59

I've added GitHub Copilot support as a new client that is supported by the `ai-commit`skill.



- Review the updates
- Would it be preferable if instead of displaying the estimated costs and `cost_usd_estimate` as "Estimated Credits" in the case of GitHub Copilot? I think this is what is actually already done right now, but we still label it as "USD" when in reality it's "Credits". Would it be a lot of effort or introduce a lot of complexity if we try to reflect the correct labels?

### 🤖 Codex · 15:59

I’ll review the Copilot changes, trace how the exporter calculates and labels costs, and check GitHub’s billing documentation before recommending a format.

The exporter converts credits to USD at GitHub’s published rate of $0.01 per credit. I also found that it rebuilds the charge from token details and ignores the recorded total. I’ll test what happens when those disagree and check a few ways the reader could lose conversation.

## Review

I reviewed commit `3aecb56`, including the Copilot reader, exporter changes, pricing, documentation and tests.

The overall design is good. Copilot-specific behavior stays in the client module, the shared exporter remains client-independent, and the new client participates in the existing integration tests.

**The full test suite passed**, with 323 tests passing and 11 skipped. I also ran additional dry-run exports using synthetic Copilot sessions and found several issues worth addressing.

### Findings

| Priority | Finding |
|---|---|
| High | **The recorded cost is ignored.** [copilot.py:146–163](template/.ai-commit/clients/copilot.py#L146-L163) reconstructs charges from `tokenDetails`, although GitHub supplies `totalNanoAiu`. A complete charge without itemized details becomes unavailable. Inconsistent details can produce an incorrect estimate. |
| High | **Older subagent conversations can leak into the log.** [copilot.py:212](template/.ai-commit/clients/copilot.py#L212) checks only `agentId`. GitHub also documents the older `parentToolCallId` field. I reproduced a child reply appearing as a regular Copilot reply. |
| Medium | **Recorded answers can disappear silently.** [copilot.py:262–277](template/.ai-commit/clients/copilot.py#L262-L277) requires a corresponding `tool.execution_complete` event. An interrupted session containing a recorded human answer without that event exports `(no answer)` without a warning. |
| Medium | **Unrelated skills can suppress conversation.** [copilot.py:244](template/.ai-commit/clients/copilot.py#L244) uses `endswith("ai-commit")`. Invoking a skill named `review-ai-commit` silently removes its entire turn. |
| Medium | **Ambiguous patches can produce incorrect human-edit measurements.** [copilot.py:341](template/.ai-commit/clients/copilot.py#L341) uses `str.count()`, which misses overlapping matches. A patch replacing one of two consecutive identical lines is incorrectly considered unambiguous. |
| Low | **Unrecorded plan decisions lose their result.** [copilot.py:453–460](template/.ai-commit/clients/copilot.py#L453-L460) omits the recorded tool result when a structured response is missing, despite the documentation promising to preserve it. |

GitHub's [SDK event definitions](https://github.com/github/copilot-sdk/blob/main/nodejs/src/generated/session-events.ts) confirm that `totalNanoAiu` represents the request's total charge and that itemized details are optional. The [streaming event documentation](https://docs.github.com/en/copilot/how-tos/copilot-sdk/features/streaming-events) also confirms the older subagent attribution field.

I'd address the first two findings before releasing.

## USD versus AI credits

**I would display both, keeping USD as the common unit across clients.**

The current implementation actually performs a conversion to USD. It doesn't simply label credits as dollars.

In [copilot.py:322–327](template/.ai-commit/clients/copilot.py#L322-L327), the recorded units are converted into AI credits and multiplied by `ai_credit_usd`, currently `0.01`. This agrees with [GitHub's official pricing](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing).

For example, the existing synthetic session used by the tests produces:

| Measurement | Value |
|---|---:|
| AI credits | 3.10 |
| USD equivalent | $0.031 |
| Current displayed estimate | $0.03 |
| Current `cost_usd_estimate` | 0.031 |

The existing USD label is therefore correct. However, credits are more meaningful to a Copilot subscriber who wants to understand their remaining allowance.

### What I'd recommend

For Copilot-only logs, display:

| | |
|---|---:|
| **Estimated AI credits** | **3.10** |
| Estimated cost | $0.03 |

Keep the existing front matter and add one optional field.

```yaml
cost_usd_estimate: 0.031
copilot_ai_credits: 3.1
```

Likewise, preserve the existing trailer and add another when applicable.

```text
AI-Cost-Estimate: 0.03 USD
AI-Copilot-Credits: 3.10
```

For mixed-client exports, the USD estimate would continue to cover all clients, while the credits field would cover only Copilot.

This preserves compatibility with existing logs, Git queries and the planned timeline page.

### How much complexity would this introduce?

| Approach | Effort | Complexity |
|---|---|---|
| Keep USD, clarify the existing footnote | Very small | Negligible |
| Add credits alongside USD | Small | Low |
| Replace USD with credits for Copilot-only exports | Moderate | Higher, particularly for mixed exports |
| Generalize the entire pricing system to support multiple currencies and units | Considerable | Unnecessary for now |

I'd choose the second option. The client interface could expose an optional additional usage measurement, keeping the exporter independent of Copilot-specific details.

I'd also use this opportunity to make `totalNanoAiu` authoritative for the overall charge, retaining `tokenDetails` for the category breakdown where available. That is the more important pricing correction.

**My recommendation is to add credits alongside USD, fix the recorded-charge handling, and leave the existing USD fields and trailers intact.**

I haven't changed any files. This was a review and design assessment, and all additional verification used synthetic transcripts.

### 🧑 User · 16:14

- Fix all findings if it can be done with low effort/complexity.
- Add credits alongside USD
- Fix recorded-charge handling
- Leave existing USD fields and trailers intact.

### 🤖 Codex · 16:14

I’ll add regression tests for the six findings first, then update the reader and exporter. I’ll keep the USD fields and trailers intact and verify that mixed logs count only Copilot usage toward credits.

The commit tests moved into separate client files in the latest commit. I’ll put the Copilot cases in the new file and keep the shared checks for Claude and Codex. I’m also testing zero charges separately from missing charges so the log can distinguish them.

The new tests reproduced all six findings. The mixed-session dry run also established a baseline of $0.0989 across all three clients. I’ll use that to check that adding Copilot’s 3.10 credits leaves the USD total unchanged.

The first implementation passed all but one test. The restored plan result exposed a gap in the existing redaction rules for short inline passwords. I’ll cover that case and check that similar ordinary code stays unchanged.

The dry runs now show 3.10 Copilot credits in both the Copilot-only and mixed logs. The mixed USD estimate stayed at $0.0989. I also checked missing and conflicting breakdowns, partial charges, and recorded zeroes. The full suite is running again.

Fixed all six review findings and added Copilot credits alongside USD.

- GitHub’s recorded `totalNanoAiu` is now authoritative.
- Missing or inconsistent breakdowns retain the recorded total.
- Mixed-client logs report Copilot credits separately.
- Existing USD fields and trailers remain intact.

The resulting metadata and trailers look like this:

```yaml
cost_usd_estimate: 0.031
copilot_ai_credits: 3.1
```

```text
AI-Cost-Estimate: 0.03 USD
AI-Copilot-Credits: 3.10
```

I also fixed a short inline password redaction gap discovered during testing and updated the documentation and changelog.

**Verification:** 336 tests passed, 11 skipped. Synthetic dry-run exports confirmed the expected results, including mixed-client logs.

Nothing was staged or committed.

### 🧑 User · 16:21

The plan in [2026-12-29-copilot-credits-and-review-fixes.md](doc/plans/2026-12-29-copilot-credits-and-review-fixes.md) doesn't contain a plan - can you still restore it? Otherwise, delete the file.

### 🤖 Codex · 16:21

I’ll check the file and its Git history for an earlier plan. If there’s no original to restore, I’ll delete the file as requested.

I deleted the file. It contained only your instructions, and there was no original plan to restore.

All 336 tests passed, with 11 skipped.
