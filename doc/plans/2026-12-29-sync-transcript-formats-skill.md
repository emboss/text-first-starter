---
clients: ["claude"]
models: ["claude-opus-5-6"]
---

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
