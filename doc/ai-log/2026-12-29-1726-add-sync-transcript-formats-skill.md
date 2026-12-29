---
title: "Add sync transcript formats skill"
date: "2026-12-29T17:26:23+01:00"
started: "2026-12-29T17:15:10+01:00"
sessions: ["7b0efa68-8143-4bd8-a0ca-e59da15b094f"]
clients: ["claude"]
notes: ["Unknown Claude Code entries were left out: `attachment/auto_mode_exit` (1×), version 2.1.358.", "Unknown Claude Code entries were left out: `attachment/dynamic_skill` (1×), `system/api_error` (1×), version 2.1.358."]
models: ["claude-opus-5-6"]
claude_code_version: "2.1.358"
effort: "high"
human_edits: "unspecified"
human_edits_measured: "no staged file to compare with AI edits"
prompts: 1
decisions:
  answers: 1
  plans_approved: 1
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 12
subagent_api_calls: 0
tool_calls: 24
tokens:
  input: 26
  output: 30257
  cache_write: 131901
  cache_read: 1144111
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 1.8893
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Add sync transcript formats skill

| | |
|---|---|
| Session(s) | `7b0efa68-8143-4bd8-a0ca-e59da15b094f` |
| Time | 2026-12-29 17:15 – 2026-12-29 17:26 |
| Model(s) | claude-opus-5-6 |
| Claude Code | 2.1.358 |
| Effort | high |
| Prompts | 1 |
| Other user decisions | answers: 1, plans approved: 1 |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 12 (+ 0 by subagents) |
| Tool calls | Bash × 17, WebFetch × 2, Read × 1, ToolSearch × 1, AskUserQuestion × 1, Write × 1, ExitPlanMode × 1 |
| **Estimated cost** | **$1.89** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 30,257 | $0.61 |
| Input (uncached) | 26 | $0.00 |
| Cache writes | 131,901 | $1.06 |
| Cache reads | 1,144,111 | $0.23 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

> Unknown Claude Code entries were left out: `attachment/auto_mode_exit` (1×), version 2.1.358.

> Unknown Claude Code entries were left out: `attachment/dynamic_skill` (1×), `system/api_error` (1×), version 2.1.358.

## Conversation

### 🧑 User · 17:15

<ide_selection>The user selected the lines 128 to 148 from ./doc/skills/ai-commit/README.md:
### When a format changes

Every export checks what it reads. It names entry types that a reader has no rule for, e.g.
`` Unknown Claude Code entries were left out: `user_v2` (12×), version 2.1.400. ``, and reports conversations that don't add up:
replies without tokens or prompts, tool calls without results. These notes are printed and also written to the log.

For details, or after a client update, check all your local transcripts at once:

```bash
python3 .ai-commit/check_formats.py
```

It reads the transcripts of **all your projects** on this machine and prints only names, counts and versions, never conversation.
It reports unknown types, fields that disappeared or changed compared with `formats.json`, and sessions that can't be read or don't add up.
New fields are listed for information. The exit code is 1 if something needs attention. To adapt a reader:

1. Get a record with all text masked: `python3 .ai-commit/check_formats.py --sample user_v2`.
   Field names are kept, so read it before you share or commit it.
2. Use it to write a failing test in `test_claude.py`, `test_codex.py` or `test_copilot.py`.
3. In the client's module in `.ai-commit/clients/`, handle the type and add it to `USED`, or add it to `IGNORED` if it is no conversation.
4. Once the check has nothing else to complain about, accept the current fields with `--update` and commit `formats.json`.

This may or may not be related to the current task.</ide_selection>

Propose a skill (only this repo, not in `template`) that automatically handles updates to the internal formats of the `ai-commit` skill. See @doc/skills/ai-commit/README.md#128-148 for details. Propose a good name for the skill.

### 🤖 Claude · 17:15

I'll look at how the format check, the readers and the existing skills are set up first.

The check reports real drift right now, which makes a good trial case for the skill. I'll look at the masked samples and at how the readers name unknown entries.

### 🧑 User · answered Claude's question

**What should the skill be called? It adapts the readers in `.ai-commit/clients/` when a client changes its transcript format. I'd avoid names starting with `ai-commit-`, because they would show up next to `/ai-commit` in autocomplete.**

- Options: sync-transcript-formats (Recommended) · adapt-transcript-readers · fix-format-drift
- Answer: **sync-transcript-formats (Recommended)**

**How far should the skill go on its own? Example from your machine today: the check reports 6 unknown Claude Code types. Five look like bookkeeping, but `system/local_command` contains the output of /commands, which the logs should keep.**

- Options: Run through, ask if unclear (Recommended) · Approve the findings first · Approve only what is ignored
- Answer: **Run through, ask if unclear (Recommended)**

### 🤖 Claude · 17:18

**📋 Proposed plan**

# Skill `sync-transcript-formats`: adapt the `ai-commit` readers when a client changes its format

## Context

Claude Code, Codex and Copilot change their internal transcript formats without notice. `check_formats.py` detects this,
but the steps that follow are manual ("When a format changes" in `doc/skills/ai-commit/README.md`).
A new skill, only for this repo, takes over the whole procedure and leaves a tested, uncommitted diff for review.

The check reports drift today (Claude Code 2.1.358), which shows where the judgment is needed:

| Finding | What it is |
|---|---|
| `system/local_command` (6×) | **Conversation.** 5 records hold the output of a `/command`, 1 the command itself. The logs keep both when they arrive as `user` entries |
| `attachment/auto_mode_exit`, `dynamic_skill`, `thinking_drop`, `data-flow-incomplete`, `system/api_error` | Look like bookkeeping |
| `promptId`, `collaboration_mode` missing | No reader uses these fields; can be accepted |

It also shows two gaps in `--sample`. It prints only one record, so the variant with the command itself stays hidden.
It also masks tags such as `<local-command-stdout>`, the best clue to what a record is.
And it can't show a record in which a field is missing. Without a fix, an agent would have to read raw transcripts, which `AGENTS.md` forbids.

## Decisions

- **Name:** `sync-transcript-formats` (chosen by the user).
- **Autonomy:** runs through and stops only for types whose content the masked samples can't settle (chosen by the user).
- **Only the user starts it** (`disable-model-invocation`, plus `agents/openai.yaml` for Codex), as with `ai-commit`.
  Otherwise an agent could start changing readers when `/ai-commit` prints a note about unknown entries, in the middle of a commit.
- **It never commits.**
- **The steps live in `SKILL.md` only.** The README explains the check and links to them.

## Changes

### 0. Save this plan
As `doc/plans/2026-12-29-sync-transcript-formats-skill.md`, with the front matter `AGENTS.md` requires.

### 1. `template/.ai-commit/check_formats.py`: better samples
- **`--variants`** (with `--sample`): one masked record per variant instead of one in total, newest first, at most 10, with the count of each.
  States how many variants were left out. Two records are the same variant if their masked form has the same field names,
  `PLAIN` values (`type`, `kind`, …) and known tags.
- **`--where FIELD=KIND`** (with `--sample`): only records in which the field has this JSON type or is `missing`,
  e.g. `--sample user --where promptId=missing`. Uses the names the report prints; reuse `fields()` and `JSON_TYPES`.
- **`mask()` keeps known tags.** Each client module gets `TAGS`, a fixed list of tags the client itself writes
  (Claude Code: `command-name`, `local-command-stdout`, `bash-input`, …). Any other tag is still masked, because it could be content.
  Describe `TAGS` in `clients/__init__.py`.
- Without the new options, `--sample` still prints a single JSON object.

### 2. The skill: `.agents/skills/sync-transcript-formats/`
A real folder at the root, not in `template/`, with `SKILL.md`, `agents/openai.yaml` and the link `.claude/skills/sync-transcript-formats`.

Front matter: `argument-hint: "[claude|codex|copilot]"`, `disable-model-invocation: true`,
`allowed-tools: Bash(python3 .ai-commit/check_formats.py *)`. This also covers the command without arguments.

Content of `SKILL.md`:

1. **Check.** If the readers, their tests or `formats.json` have uncommitted changes, ask first. Run the check, for one client if given.
   If it finds nothing, say so and stop.
2. **Classify every finding** from `--sample TYPE --variants` and, where they exist, the public sources
   (Codex: `rollout_payload.rs` and `policy.rs`; Copilot: the installed `session-events.schema.json`). A name alone is no evidence.

   | Finding | Action |
   |---|---|
   | Something the user typed, decided or was told, or output of `/x` and `!x` | Handle it in the reader, add it to `USED` |
   | The same conversation is already read from another entry | `IGNORED`; name that entry in the report |
   | Bookkeeping, model context, private reasoning, tool effects | `IGNORED`, in the group with the matching comment |
   | Can't tell | Leave it unknown, so that it stays reported, and ask the user |
   | Changed field the reader uses (search the client's module) | Fix the reader, keep support for the old shape |
   | Changed field the reader doesn't use | Accept with `--update` |
   | Error, or a session that doesn't add up | Find the changed record with `--where`, then fix the reader |
   | New field | Accept. Mention it if it could improve the logs, but don't build that |

3. **Failing test first,** for every change in reading: a fake record with invented text, made with the session classes in `helpers.py`,
   in `test_<client>.py`. Run it and see it fail for the expected reason. Pure `IGNORED` additions need no test.
4. **Adapt the reader,** only in `.ai-commit/clients/`. Follow the `ai-commit` rules in `AGENTS.md`; the skill doesn't repeat them.
5. **Verify and accept.** Run the whole test suite, then the check again. Run `--update --client X` only when each remaining changed field
   of that client is understood: it accepts all of them, and an accepted loss is never reported again. Check that the diff of `formats.json` contains only field names.
   Run the check and the format tests once more. Only types left for the user may remain.
6. **Report.** A table with type, decision and evidence; open questions; new fields worth using.
   Update `doc/ai-log/README.md` if the content of logs changes. Suggest a commit subject that works as a release note.

Rules: never read or print raw transcripts, also not with your own scripts; if the masked output isn't enough, ask.
Don't commit, don't edit existing logs, don't change prices.

### 3. Documentation
- **`doc/skills/ai-commit/README.md`, "When a format changes":** keep the heading, because scripts link to it. Explain the check and the new options.
  Replace the four steps with two cases. *In your project:* get the latest version; if the note stays, open an issue with the printed names and versions.
  *In this repo:* `/sync-transcript-formats` or `$sync-transcript-formats`, with a link to `SKILL.md` for doing it by hand.
- **`README.md`, "Working on this repo":** `.agents/skills/` and `.claude/skills/` are links except for skills that are only for this repo.
  Add how to create one. It is not listed under "What you get".
- **`AGENTS.md`:** point the row "An unknown entry type or changed field" to the skill's steps, keep its warning about `IGNORED`.
  Say that skills only for this repo have no README in `doc/skills/`.
- **`CLAUDE.md`:** the notes on not starting the skill, trying it after changes and matching `allowed-tools` apply to both skills.

### 4. Tests
- **`tests/skills/ai-commit/test_formats.py`:** for all clients, `--variants` shows two shapes of one type, `--where` finds a missing and a changed field,
  and neither prints private text. In `MaskTest`, known tags stay and an unknown tag is masked.
- **`tests/test_layout.py`:** skills that are only in this repo (real folders in `.agents/skills/`) have valid front matter and a Claude link,
  and appear neither in `template/` nor in `copier.yml`.
- **`tests/skills/sync-transcript-formats/`** (`__init__.py`, `test_skill.py`): the script and all options in `SKILL.md` exist, `allowed-tools` matches the command,
  only the user can start it, and the linked paths and test files exist.

## Verification

1. The whole test suite, in parallel as described in `AGENTS.md`.
2. On the real transcripts, masked: `--sample system/local_command --variants` shows both the output and the command variant with readable tags;
   `--sample user --where promptId=missing` finds a record.
3. **Trial by you**, because I can't start the skill: `/sync-transcript-formats` in a new session, and `$sync-transcript-formats` in Codex if you like.
   Expected: `system/local_command` is handled with a test, the five others are classified with evidence, both missing fields are accepted,
   the check ends with OK and nothing is committed.

The current drift is deliberately not fixed in this change. It is the trial case for the skill.

### 🧑 User · approved the plan

### 🤖 Claude · 17:24

Plan approved. First I'll save it, then start on the checker.

The README's examples use client IDs (`"claude"`), so I'll correct that in the saved plan's front matter. Then the checker and the client tags.

The counts match. Claude Code simply deleted some old transcripts in the meantime. Now the tests for the checker, the skill, and the layout.

The skill `sync-transcript-formats` is ready for you to try. The full test suite passes, except that the Copier tests are skipped because `copier` isn't installed here. Nothing is committed.

**The skill** ([SKILL.md](.agents/skills/sync-transcript-formats/SKILL.md))
- It exists only in this repo, and only you can start it: `/sync-transcript-formats [claude|codex|copilot]`, or `$sync-transcript-formats` in Codex.
- It runs the check, classifies each finding, writes failing tests, adapts the readers and updates `formats.json`. It then reports the evidence for each decision.
- If the masked samples can't settle what a type contains, the type stays unknown, so it keeps being reported, and the skill asks you.

**Better samples in [check_formats.py](template/.ai-commit/check_formats.py)**
- `--sample TYPE --variants` prints one masked record per variant instead of only the newest.
- `--where FIELD=missing` (or a JSON type) finds the records behind a "changed field" message.
- Tags that the client writes itself, such as `<local-command-stdout>`, stay readable. All other tags are still masked.
- This script is part of the template, so projects get these options too.

**Docs and tests**
- The steps under "When a format changes" now live in the skill. That section tells users of other projects to update the skill, or to open an issue if something is still reported.
- `README.md`, `AGENTS.md` and `CLAUDE.md` now cover skills that exist only in this repo. A layout test checks that such skills never end up in `template/`.

**Please try it:** I can't start the skill myself, so its instructions are untested. Run `/sync-transcript-formats` in a new session, after committing this change, because the skill asks first if the readers have uncommitted changes. The check currently reports real changes, which I left alone as the trial case:

| Finding | Expected result |
|---|---|
| `system/local_command` | Handled in the reader, with a test. It holds slash commands and their output, which are currently missing from your logs |
| The five other unknown types | Probably ignored, with evidence for each |
| Missing `promptId` and `collaboration_mode` | Accepted, because no reader uses them |

When you review the result, look most closely at what was added to `IGNORED`, because those types are no longer reported.
