---
title: "Add copilot ai commit support"
date: "2026-12-29T15:51:29+01:00"
started: "2026-12-29T15:10:39+01:00"
sessions: ["b429ee27-7f0f-4d6d-a00f-c55b319c2903"]
clients: ["copilot"]
notes: []
models: ["claude-sonnet-5.6"]
copilot_version: "1.0.125-1.unstable.r49385676310.g5d55d6d"
effort: "medium"
human_edits: "none"
human_edits_measured: "0 lines changed in 0 of 2 files AI edited; 17 other files not compared"
prompts: 1
decisions:
  answers: 1
  plans_approved: 1
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 49
subagent_api_calls: 0
tool_calls: 159
tokens:
  input: 32482
  output: 97723
  cache_write: 637484
  cache_read: 4977061
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 2.1935
cost_unpriced_models: []
pricing_as_of: "2026-12-29"
---

# Add copilot ai commit support

| | |
|---|---|
| Session(s) | `b429ee27-7f0f-4d6d-a00f-c55b319c2903` |
| Time | 2026-12-29 15:10 – 2026-12-29 15:51 |
| Model(s) | claude-sonnet-5.6 |
| GitHub Copilot | 1.0.125-1.unstable.r49385676310.g5d55d6d |
| Effort | medium |
| Prompts | 1 |
| Other user decisions | answers: 1, plans approved: 1 |
| Human edits | none (measured: 0 lines changed in 0 of 2 files AI edited; 17 other files not compared) |
| API calls | 49 (+ 0 by subagents) |
| Tool calls | view × 58, edit × 52, bash × 33, create × 6, grep × 3, sql × 2, web_search × 1, ask_user × 1, exit_plan_mode × 1, web_fetch × 1, task_complete × 1 |
| **Estimated cost** | **$2.19** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 97,723 | $0.68 |
| Input (uncached) | 32,482 | $0.05 |
| Cache writes | 637,484 | $1.12 |
| Cache reads | 4,977,061 | $0.35 |

<sub>Known subagents included. GitHub's recorded charge in AI credits, at the credit price as of 2026-12-29; credits included in a plan may mean no extra payment.</sub>

## Conversation

### 🧑 User · 15:10

Read the `ai-commit` skill and study the implementation for Claude Code and Codex. I want similar support for GitHub Copilot. Ideally, this just means we need a new adapter in `.ai-commit/clients`. Determine whether this is possible and propose a plan. The conversation dump should roughly reflect what I see in the VS Code chat window: no tool calls, just the Markdown conversation.

*Attached: `file:2026-12-29-1456-test-documentation-skills.md`*

### 🤖 Copilot · 15:10

I'll start with the skill, the client adapters and their docs, plus the log you tagged as a sample of the expected output.

That log shows the target format. Now the adapter interface and the two existing adapters.

The adapter interface is clean. The open question is what Copilot writes to disk. I'll locate its local session stores, printing only paths, names and counts, never conversation content.

The package ships the official event schema, which is a much better basis than guessing. I'll read the event list and the conversation-relevant fields.

I have enough for a feasibility answer, with three choices that change the plan. Your answer also gives me a real `ask_user` record to check the format against.

**Yes, Copilot can be supported, mostly through a new `clients/copilot.py`.** Your VS Code sessions are stored in `~/.copilot/session-state/<id>/events.jsonl`, with a published schema. Three choices affect the plan:

1. **Which Copilot sessions?** Your current chat runs on the VS Code agent host, which writes the same format as Copilot CLI. The older "Local" chat agent in VS Code stores chats differently and would need a second reader.
2. **Cost:** the transcript records what GitHub actually charged per call, in AI credits (1 credit = $0.01). The alternative is a list-price estimate like for the other clients, which needs a hand-maintained price table.
3. **Plans:** the chat window shows the plan *summary*, with the full `plan.md` behind a button.

### 🧑 User · answered Copilot's question

**Sessions to support**

- Options: Agent host and Copilot CLI only (recommended) · Also the older VS Code 'Local' chat agent
- Answer: **Agent host and Copilot CLI only (recommended)**

**Cost source**

- Options: Charge recorded in the transcript (recommended) · List-price estimate from pricing.json
- Answer: **Charge recorded in the transcript (recommended)**

**Plans in the log**

- Options: Full plan.md, as for Claude and Codex (recommended) · Only the summary shown in the chat
- Answer: **Full plan.md, as for Claude and Codex (recommended)**

> *Context was compacted here.*

### 🤖 Copilot · 15:32

The choices are settled. Next I'm checking how your answer was recorded, and where the full plan text can be taken from.

There's also a `human_response.recorded` event I hadn't seen, and this session has been compacted. I'm checking both, including whether the compaction is billed separately.

Full plans come with the recorded plan review (`planContent`), so the adapter doesn't need to rebuild `plan.md` from edits. One last check is how undone turns (rewind) are stored.

Investigation is done. Writing the plan now.

**📋 Proposed plan**

# GitHub Copilot support for `ai-commit`

## Problem

`ai-commit` exports Claude Code and Codex conversations. It should do the same for GitHub Copilot in VS Code:
a log that reads like the chat window, Markdown conversation without tool calls, with the same metadata and trailers.

## Feasibility

Possible. Mostly a new adapter `template/.ai-commit/clients/copilot.py`, plus a few small changes outside it
(cost, skill, registry, price list, docs, tests).

- VS Code's agent host and Copilot CLI write `~/.copilot/session-state/<id>/events.jsonl` (`$COPILOT_HOME`).
- The event schema ships with VS Code (`session-events.schema.json`), so fields don't have to be guessed.
- A shell command sees the current session ID in `COPILOT_AGENT_SESSION_ID`.

## Decisions (confirmed)

- Scope: agent host and Copilot CLI. Not the older "Local" chat agent of VS Code.
- Cost: the charge recorded in the transcript (AI credits, 1 credit = $0.01), not a list-price estimate.
- Plans: the full plan, as for Claude Code and Codex.
- `--both` keeps its name. It already means "the other clients too"; only help and docs are reworded.

## Adapter: `clients/copilot.py`

Identity: `NAME = "GitHub Copilot"`, `ASSISTANT = "Copilot"`, `PROVIDER = "github"`, `VERSION_FIELD = "copilot_version"`.

Sessions: all `session-state/*/events.jsonl` whose `session.start`/`session.resume` context belongs to this repository.
Folders without events are skipped.

| Event | In the log |
|---|---|
| `user.message` | Prompt. `content` as displayed, never `transformedContent`; attachment names; queued if `delivery` says so; injected messages (`source` skill/agent, autopilot continuation) skipped |
| `assistant.message` | Markdown text and model. Reasoning left out. `toolRequests` only counted |
| `session.start`/`resume`/`model_change` | Version, model, effort (not shown as text) |
| `human_response.recorded` | Questions with the user's answers, refused questions, plan reviews with full `planContent`, approval and feedback. Counted as user decisions only if the actor is `human_response` |
| `task_complete` tool call | Its summary, which the chat shows as answer text |
| `permission.completed` | Denied by the user → rejected tool call |
| `abort` | Interruption |
| `session.compaction_complete` | Compaction marker, without the summary; its usage is counted |
| `skill.invoked` | `ai-commit` turns are left out |
| `create`, `edit`, `apply_patch` (successful) | Human-edit measurement |
| `agentId` on events | Subagents: usage and edits, not their conversation |
| hooks, system messages, other bookkeeping | `IGNORED`, each checked to hold no conversation |

If there is no `human_response.recorded` (older versions), fall back to the tool call and its result,
and say so in a note instead of counting a decision that can't be verified.

## Tokens and cost

- Sources: `session.usage_record` and `compaction_complete.compactionTokensUsed` (compaction has no usage record of its own).
- `inputTokens` includes cache reads and writes; uncached input is the difference.
- `copilotUsage.tokenDetails` gives the charge per token category. Calls without it are reported as unpriced, not estimated.
- `price()` gets the provider's whole block of `pricing.json` instead of only `models`, so that the credit rate
  stays in the price list (`github.ai_credit_usd`, with `source` and `as_of`). Claude and Codex adjust by one line each.
- The footnote "API list prices as of …" becomes a text per client. For Copilot: recorded charge in AI credits;
  a plan's included credits may mean no extra payment.

## Other changes

- `clients/__init__.py`: register the adapter.
- `SKILL.md`: add the Copilot command with `"${COPILOT_AGENT_SESSION_ID:?}"`, drop "not supported yet",
  reword `both`. Check how Copilot handles arguments and `disable-model-invocation`.
- `export_transcript.py`: cost footnote, docstring and help texts.
- `check_formats.py --client copilot --update` for `formats.json`.
- Tests: fake Copilot session builder in `helpers.py`, the shared cases in `test_export.py`, `test_commit.py`,
  `test_formats.py`, a focused `test_copilot.py`, cost cases in `test_cost.py`, `test_skill.py`.
- Docs: `template/doc/ai-log/README.md`, `doc/skills/ai-commit/README.md`, root `README.md` where clients are named,
  `CHANGELOG.md`.

## To verify during implementation

These were not yet seen in a real transcript:

- How a typed `/ai-commit` appears (`skill.invoked` and the `user.message` content).
- The recorded plan review, and what autopilot records when no person reviews.
- Subagent events and their usage records.
- Steering and queued messages, attachments, interruption, denied permission.

Checks use masked output only; real transcripts never become test data.

## Limits to document

- Turns undone in VS Code are removed from the transcript by Copilot and can't be exported.
- The transcript format can change; unknown event types are reported as for the other clients.

## After approval

First save this plan unchanged to `doc/plans/YYYY-MM-DD-copilot-support.md`. Run the whole test suite after each change,
try the export with `--dry-run`, then ask the user to run `/ai-commit` in Copilot.

### 🧑 User · approved the plan

### 🤖 Copilot · 15:36

Saving the approved plan to the repo first, as [AGENTS.md](./AGENTS.md) asks, then running the test suite for a baseline.

Baseline is green (260 tests, 11 skipped). Now reading the Codex adapter, the closest model for the new one, and the existing test helpers.

The schema settles most field names. Before writing the adapter, I'm classifying every persisted event type, so that nothing conversational lands in `IGNORED`.

> *Context was compacted here.*

Adapter written. Now I'll check it against how the exporter consumes entries.

Format check passes. Now a dry run against this very session, showing only the metadata, summary table and speaker headings.

The dry run looks right: one prompt, your answer, the plan and its approval, and a recorded cost. Next, the tests, starting with the helpers.

All 334 tests pass; the earlier failures came from a run that started before the test edits were on disk. Now the docs.

> *Context was compacted here.*

`ai-commit` now supports GitHub Copilot in VS Code agent sessions and Copilot CLI. All 334 tests pass (11 skipped), and the changes are uncommitted.

**What changed**
- The new adapter is [copilot.py](./template/.ai-commit/clients/copilot.py).
- It needed a few changes outside `clients/`. Cost now comes from what GitHub recorded, so `price()` takes the provider's whole pricing entry and the log footnote depends on the client.
- I updated [SKILL.md](./template/.agents/skills/ai-commit/SKILL.md), the pricing and format files, the tests, both `ai-commit` READMEs, the root README and the [CHANGELOG](./CHANGELOG.md).
- The approved plan is saved in [doc/plans/](./doc/plans/2026-12-29-copilot-support.md).

**Limits**
- The classic "Local" chat in VS Code can't be exported.
- Human edits are measured only for files the AI created. Other files are reported as not compared.
- A session belongs to the repository it was started in.

**Please try**
- `/ai-commit` and `/ai-commit message` in Copilot.
- Since `SKILL.md` changed, also `/ai-commit` in Claude Code and `$ai-commit` in Codex.

**Not yet checked against real data**
- How a typed `/ai-commit` appears in Copilot's transcript. Check that it and the skill's turn are missing from the first log.
- Subagents, queued messages, interruptions and denied tool calls. The tests cover them with synthetic sessions built from the event schema.

The format check also reports some entries in your Claude Code and Codex transcripts that the readers don't know or that have changed fields. I didn't address these here; you can look at them separately.

`ai-commit` now supports GitHub Copilot in VS Code agent sessions and Copilot CLI. All 334 tests pass (11 skipped), and the changes are uncommitted.

**What changed**
- The new adapter is [copilot.py](./template/.ai-commit/clients/copilot.py).
- It needed a few changes outside `clients/`. Cost now comes from what GitHub recorded, so `price()` takes the provider's whole pricing entry and the log footnote depends on the client.
- I updated [SKILL.md](./template/.agents/skills/ai-commit/SKILL.md), the pricing and format files, the tests, both `ai-commit` READMEs, the root README and the [CHANGELOG](./CHANGELOG.md).
- The approved plan is saved in [doc/plans/](./doc/plans/2026-12-29-copilot-support.md).

**Limits**
- The classic "Local" chat in VS Code can't be exported.
- Human edits are measured only for files the AI created. Other files are reported as not compared.
- A session belongs to the repository it was started in.

**Please try**
- `/ai-commit` and `/ai-commit message` in Copilot.
- Since `SKILL.md` changed, also `/ai-commit` in Claude Code and `$ai-commit` in Codex.

**Not yet checked against real data**
- How a typed `/ai-commit` appears in Copilot's transcript. Check that it and the skill's turn are missing from the first log.
- Subagents, queued messages, interruptions and denied tool calls. The tests cover them with synthetic sessions built from the event schema.

The format check also lists entries in your Claude Code and Codex transcripts that the readers don't know or that have changed fields. I didn't address these here.
