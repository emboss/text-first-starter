---
title: "Explain why plans appear twice"
date: "2026-12-29T15:05:22+01:00"
started: "2026-12-29T15:00:43+01:00"
sessions: ["01a2c219-4639-70d0-9395-6ff211ff332a"]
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
api_calls: 11
subagent_api_calls: 0
tool_calls: 9
tokens:
  input: 19484
  output: 1501
  cache_write: 0
  cache_read: 248164
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 0.3152
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Explain why plans appear twice

| | |
|---|---|
| Session(s) | `01a2c219-4639-70d0-9395-6ff211ff332a` |
| Time | 2026-12-29 15:00 – 2026-12-29 15:05 |
| Model(s) | gpt-6.3-astra |
| Codex | 0.180.0-alpha.5.1 |
| Effort | high |
| Prompts | 3 |
| Other user decisions | none recorded |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 11 (+ 0 by subagents) |
| Tool calls | exec × 8, apply_patch × 1 |
| **Estimated cost** | **$0.32** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 1,501 | $0.06 |
| Input (uncached) | 19,484 | $0.16 |
| Cache writes | 0 | $0.00 |
| Cache reads | 248,164 | $0.10 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 15:00

There is some redundancy when a conversation in plan mode generates a plan - we see it in the `ai-log` but also as the persisted plan under `plans`. Do you think it would be worth cutting the redundancy? Or is the duplication worth it, because it can also show how a plan evolved through iterations?

### 🤖 Codex · 15:00

I’ll check how the exporter records plans and what the repository promises readers, then weigh the duplication against the value of keeping revisions visible.

I'd **keep the duplication**. The two files serve different purposes, even when their contents overlap.

- **`doc/plans/`** answers “What did we agree to implement?” It's a convenient, standalone snapshot of the approved plan.
- **`doc/ai-log/`** answers “How did we arrive at that decision?” It preserves the proposals, objections, revisions and eventual approval.

I think your point about iterations is particularly compelling. Imagine a conversation like this:

1. AI proposes a plan.
2. You reject it because it introduces unnecessary complexity.
3. AI proposes a simpler plan.
4. You approve it.

Removing the final plan from the log would leave out precisely the part that shows how your feedback improved the proposal. A reader would have to switch files to understand the outcome.

There are also a few practical reasons to keep both:

- `ai-commit` should work independently of the starter's plan-saving convention.
- Plans can be deleted when no longer useful, as their README explicitly encourages.
- Logs undergo automatic redaction, while persisted plans are saved unchanged.
- Neither copy needs to be kept in sync. Both are historical records, so the usual maintenance cost of duplication doesn't apply.

**If readability becomes an issue**, I'd consider folding plans into a Markdown `<details>` section in the log, retaining their full text while making the conversation easier to skim.

But I wouldn't introduce that complexity yet. This seems like one of the cases where duplication is worth its cost.

### 🧑 User · 15:03

Can we document this as a result in `doc`? I think it helps to remember this. It's only redundant if the plan is a one-shot effort. But even then it serves different purposes and I think the most compelling argument is, like you said, `ai-commit` should continue to work even if the `AGENTS.md` does *not* persist the plan files. Propose where this information would fit best.

### 🤖 Codex · 15:03

I’ll check where `doc/` keeps design decisions and propose a spot for this rationale, with wording that puts `ai-commit`’s independence first.

I'd put it in [`doc/skills/ai-commit/README.md`](doc/skills/ai-commit/README.md), as a subsection of **Purpose**, just before **Installation**.

It's a design decision about what `ai-commit` should preserve. That's where future maintainers are most likely to look when considering deduplication. It also keeps the rationale out of the documentation shipped to users.

I'd propose this wording:

### Why plans appear twice

`ai-commit` must work independently of whether a project's `AGENTS.md` tells agents to save approved plans in `doc/plans/`. The log therefore keeps every plan recorded in the conversation, including the approved one.

When a plan goes through several iterations, the conversation shows how it evolved, which proposals were rejected and how the user's feedback shaped the result. Only the approved version is saved in `doc/plans/`.

Even when the first proposal is approved unchanged, the two records serve different purposes. The saved plan tells you what was agreed upon. The conversation tells you how that agreement came about.

---

I wouldn't create a separate decision document for this. It's short, specific to the skill, and fits naturally alongside its other design principles.

### 🧑 User · 15:04

Sounds great, go for it.

### 🤖 Codex · 15:04

I’ll add the agreed wording under **Purpose** in the skill README, then run the full test suite and check the diff.

Added [Why plans appear twice](doc/skills/ai-commit/README.md#why-plans-appear-twice) under **Purpose**, using the agreed wording.

Documentation only. The full test suite passed with 249 tests passing and 11 skipped.
