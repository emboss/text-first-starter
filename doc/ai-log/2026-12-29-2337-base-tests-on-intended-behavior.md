---
title: "Base tests on intended behavior"
date: "2026-12-29T23:37:59+01:00"
started: "2026-12-29T23:35:35+01:00"
sessions: ["350928c4-ac8f-463e-a9d0-d56d525af8c7"]
clients: ["claude"]
notes: []
models: ["claude-opus-5-6"]
claude_code_version: "2.1.358"
effort: "high"
human_edits: "unspecified"
human_edits_measured: "no staged file to compare with AI edits"
prompts: 2
decisions:
  answers: 0
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 5
subagent_api_calls: 0
tool_calls: 5
tokens:
  input: 12
  output: 2372
  cache_write: 34286
  cache_read: 197238
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 0.3612
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Base tests on intended behavior

| | |
|---|---|
| Session(s) | `350928c4-ac8f-463e-a9d0-d56d525af8c7` |
| Time | 2026-12-29 23:35 – 2026-12-29 23:37 |
| Model(s) | claude-opus-5-6 |
| Claude Code | 2.1.358 |
| Effort | high |
| Prompts | 2 |
| Other user decisions | none recorded |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 5 (+ 0 by subagents) |
| Tool calls | Read × 3, Bash × 2 |
| **Estimated cost** | **$0.36** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 2,372 | $0.05 |
| Input (uncached) | 12 | $0.00 |
| Cache writes | 34,286 | $0.27 |
| Cache reads | 197,238 | $0.04 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 23:35

<ide_opened_file>The user opened the file ./README.md in the IDE. This may or may not be related to the current task.</ide_opened_file>

One benefit of Spec-Driven Development is that tests and behaviour should always follow the spec first and the code second. That helps to improve quality because an agent won't write tests based on the code they generated but rather based on the specs and discussions that preceded it.

This feels like an important aspect and I was wondering whether we should anchor this as a rule in the files in `template` somewhere.

Before you write anything - would you add it? Or is it too much ceremony, too much framework for a methodology (Text-First) that claims to be a non-framework?

### 🤖 Claude · 23:35

I'll check what the template already says before giving an opinion.

Yes, I'd add it, but as one rule rather than a process. Text-First treats the text as the source of truth, and tests are where that matters most: an agent that derives tests from its own code only confirms what the code does, bugs included.

The template already leans this way without saying it. `AGENTS.md` has "It is the contract, the code follows it" as an example pointer, and [writing-docs.md:51](template/doc/writing-docs.md#L51) says tests "show how the code is meant to behave". Neither says where the expected behavior comes from.

**Where I'd put it:** under "Rules" in [template/AGENTS.md](template/AGENTS.md), since agents load that file with every task. Something like:

> - Base tests on the intended behavior, as described in `doc/` or agreed with the user, not on the code you just wrote.
>   If a test fails, find out which side is wrong before you change either. If the intended behavior is unclear, ask.

I'd also change the "Test" row in `writing-docs.md` to something like "Tests, based on the discussion and design, not on the code". That table lists Test after Implement, which could suggest the opposite.

**What would make it too much:**
- **Requiring a spec for every change.** "Agreed with the user" matters here: for a small fix, the conversation is the spec.
- **Requiring tests to be written first.** The value lies in where the expectations come from, not in the order. Test-first is a team's own choice and fits in the "Testing" section of `doc/README.md`.
- **Adding spec files, IDs or traceability.** That would turn it into a framework.

**Two limits:**
- The rule helps, but doesn't guarantee anything. The same agent often writes both code and tests in one context, so its reading of the spec can be wrong in both.
- Tests that pin down existing behavior, e.g. before refactoring legacy code, have to come from the code. "The code you just wrote" leaves room for that, so I'd keep that wording.

Existing projects wouldn't get the rule through an update, because `AGENTS.md` belongs to them. I'd accept that and not add it to the rules the README asks people to copy, since nothing in the starter depends on it.

Shall I make these two edits?

### 🧑 User · 23:37

Yes, go ahead.

### 🤖 Claude · 23:37

Both edits are in, as proposed and not committed:

- [template/AGENTS.md:25-26](template/AGENTS.md#L25-L26): the new rule, right after the one about updating documents
- [template/doc/writing-docs.md:51](template/doc/writing-docs.md#L51): the "Test" row now says tests are based on the discussion and design, not on the code

The test suite passes. 11 tests were skipped, including all 10 Copier tests, most likely because the `copier` command isn't installed here. The change only touches text in two existing files, so I don't expect them to be affected.

This repo's own `AGENTS.md` is a separate file, so the rule doesn't apply here yet. It already asks for a failing test first when fixing a bug, so I left it alone.
