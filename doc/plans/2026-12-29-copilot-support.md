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
