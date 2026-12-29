---
title: "Read local slash commands"
date: "2026-12-29T17:37:15+01:00"
started: "2026-12-29T17:34:18+01:00"
sessions: ["e393286a-50a4-4216-90cb-cfcd2d623434"]
clients: ["claude"]
notes: []
models: ["claude-opus-5-6"]
claude_code_version: "2.1.358"
effort: "high"
human_edits: "unspecified"
human_edits_measured: "no staged file to compare with AI edits"
prompts: 1
decisions:
  answers: 0
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 10
subagent_api_calls: 0
tool_calls: 17
tokens:
  input: 20
  output: 13925
  cache_write: 101873
  cache_read: 809451
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 1.2555
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Read local slash commands

| | |
|---|---|
| Session(s) | `e393286a-50a4-4216-90cb-cfcd2d623434` |
| Time | 2026-12-29 17:34 – 2026-12-29 17:37 |
| Model(s) | claude-opus-5-6 |
| Claude Code | 2.1.358 |
| Effort | high |
| Prompts | 1 |
| Other user decisions | none recorded |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 10 (+ 0 by subagents) |
| Tool calls | Bash × 16, Read × 1 |
| **Estimated cost** | **$1.26** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 13,925 | $0.28 |
| Input (uncached) | 20 | $0.00 |
| Cache writes | 101,873 | $0.81 |
| Cache reads | 809,451 | $0.16 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 17:34

`/sync-transcript-formats`

### 🤖 Claude · 17:36

They fail because the conversation is missing, as intended. Now the reader.

Tightening one edge: a `<command-…>` text without a command name would currently pass as a prompt. Then the whole suite and the check, in parallel.

All findings are resolved, and the last check reports `OK` for Claude Code, Codex and Copilot (exit code 0). The main result is that Claude Code logs now include local slash commands and their output that newer versions record as system entries. Until now those entries were left out and only mentioned in a note.

## Findings

| Finding | Decision | Evidence |
|---|---|---|
| Claude `system/local_command` (6×) | **Now read** | All 3 variants, holding either a typed `/command` or its output |
| Claude `attachment/auto_mode_exit` (1×) | Ignored: context for the model | 1 variant, three mode flags and a `<system-reminder>` |
| Claude `attachment/dynamic_skill` (2×) | Ignored: context for the model | Both variants, skill names and folder in a `<system-reminder>` |
| Claude `attachment/thinking_drop` (2×) | Ignored: bookkeeping | 1 variant, only counts, hashes and a reason code |
| Claude `data-flow-incomplete` (3×) | Ignored: bookkeeping | 1 variant, only a version and number codes |
| Claude `system/api_error` (1×) | Ignored: automatic retry status | 1 variant, a connection error with `retryAttempt`, `maxRetries` and `retryInMs` |
| Claude `user.promptId` missing (8 of 690) | Accepted | All 4 variants are local commands or their caveats; no script reads the field |
| Codex `turn_context.payload.collaboration_mode` missing (11 of 190) | Accepted | 1 variant; no script reads the field |

`system/api_error` rests on a single record. I found no local example of an error that remained after all retries.

## Changes
- **Reader:** The change is in [claude.py](template/.ai-commit/clients/claude.py). These commands are masked, shortened and counted like the existing ones, so they don't count as prompts.
- **Commands known only from their output:** Three outputs belong to a six-letter command, but I found only one matching command entry. If the command entry is missing, the reader takes the command from the output's `commandRun` field.
- **New shapes stay visible:** A `system/local_command` that is neither a command nor output is still reported as unknown.
- **Accepted formats:** The diff of [formats.json](template/.ai-commit/formats.json) contains only field names and types.
- **Log guide:** No update needed, as it already promises commands and their output.

## Tests
I added three tests, which failed before the change. The whole suite passes, except for 11 skipped tests. At least some of those are the Copier tests, because Copier isn't installed here.

## New fields that could improve the logs
- **`namesPlanFile`** marks the call that writes a plan file. It could recover the text of rejected plans, which the log sometimes shows as "not recorded".
- **`toolDenialByPerson`** could identify rejected tool calls more reliably than matching the wording of the message.

There are no open questions, and nothing is staged or committed. Proposed commit subject:

`Keep local slash commands and their output in Claude Code logs of ai-commit`
