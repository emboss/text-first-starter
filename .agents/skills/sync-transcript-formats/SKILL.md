---
name: sync-transcript-formats
description: Adapt the ai-commit readers after Claude Code, Codex or GitHub Copilot changed its transcript format. Runs check_formats.py, classifies every finding from masked samples, adds failing tests, fixes the readers and updates formats.json. Only for the text-first-starter repository. Never commits.
argument-hint: "[claude|codex|copilot]"
disable-model-invocation: true
allowed-tools: Bash(python3 .ai-commit/check_formats.py *)
---

# Sync the readers with the transcript formats

Use this only when the user explicitly invokes it: `/sync-transcript-formats` in Claude Code and GitHub Copilot,
`$sync-transcript-formats` in Codex.

Arguments given: `$ARGUMENTS`
(Claude Code fills this in. If you see the placeholder, take the arguments from the user's message.)

The only argument is a client: `claude`, `codex` or `copilot`. Without it, handle all of them. If it is anything else, ask.

Work through all steps without asking for approval. The user reviews the uncommitted result.
Ask only where a step says so, and finish everything else first.

**The mistake to avoid is dropping conversation.** An unknown type is reported at every export.
Once it is in `IGNORED`, nobody hears of it again. If in doubt, leave it unknown.

Read the rules for `ai-commit` in [AGENTS.md](../../../AGENTS.md) and the interface of the readers in
[`clients/__init__.py`](../../../template/.ai-commit/clients/__init__.py). They apply to every change here and are not repeated.

## 1. Check

If `git status --short template/.ai-commit tests/skills/ai-commit` shows uncommitted changes, ask before you continue.
Your changes would mix with them.

```
python3 .ai-commit/check_formats.py [--client <client>]
```

Exit code 1 means that there are findings. If there are none and no new fields either, say so and stop.
If a sandbox blocks reading the transcripts, request permission and give that reason.

## 2. Classify every finding

Look at every variant. One type can hold bookkeeping in one record and conversation in the next:

```
python3 .ai-commit/check_formats.py --client <client> --sample <type> --variants
python3 .ai-commit/check_formats.py --client <client> --sample <type> --where <field>=missing
```

`--where` takes the field names from the report and `missing` or a JSON type, e.g. `message.content=list`. Both options can be combined.
If variants were left out, narrow them down until you have seen the rest.

**A name is no evidence.** Rely on the fields, the client's tags such as `<local-command-stdout>`, and the published definitions:

- Codex: the links under "Maintenance" in [the README of ai-commit](../../../doc/skills/ai-commit/README.md#maintenance)
- Copilot: `session-events.schema.json`, installed with VS Code and Copilot CLI. Search for the type, the file is large
- Claude Code: not published

| Finding | What to do |
|---|---|
| Unknown: something the user typed, decided or was told, or the output of a `/command` or `!command` | Handle it in the reader and add it to `USED` |
| Unknown: conversation that the reader already gets from another entry | Add it to `IGNORED`. Show that both always occur together, and name the other entry in the report |
| Unknown: bookkeeping, context for the model, private reasoning, effects of tool calls | Add it to `IGNORED`, below the comment that fits |
| Unknown: the samples don't settle it | Leave it unknown and ask the user in the report |
| Unknown part of a known type, e.g. `user.content/document` | The same questions. Its rule is in a set next to `USED`, e.g. for blocks, origins or roles |
| Changed field that the reader uses | Fix the reader. Keep support for the old shape |
| Changed field that the reader doesn't use | Accept it in step 5 |
| Error, or a session that doesn't add up | Find the record behind it with `--where`, then fix the reader |
| New field | Accept it in step 5. If it could improve the logs, mention it in the report, but don't build that |

To see whether a reader uses a field, search the client's module and the shared scripts in `.ai-commit/` for its name.

## 3. Write a failing test

For every change in what is read, add a test to `test_claude.py`, `test_codex.py` or `test_copilot.py` in `tests/skills/ai-commit/`.
Build the record from the sample with the session classes in `helpers.py`, and invent the text.
Check that the conversation is in the log, and that it is masked and counted like other entries of its kind.

Run the test. It has to fail because the conversation is missing, not because of a mistake in the test.
Types that are only added to `IGNORED` need no test.

## 4. Adapt the reader

Change only the client's module in `template/.ai-commit/clients/`. If that is not enough, explain why in the report.

## 5. Verify and accept

1. Run the whole test suite, see "Working here" in `AGENTS.md`.
2. Run the check again. What is left should be changed and new fields, and types you leave to the user.
3. If you understand every changed field that is left for a client, accept them:

   ```
   python3 .ai-commit/check_formats.py --client <client> --update
   ```

   This accepts all of them at once, and an accepted loss is not reported again. If one is still open, don't run it for this client.
4. Read `git diff template/.ai-commit/formats.json`. It may contain only field names, JSON types and versions.
5. Run the check and `test_formats.py` once more. The exit code stays 1 only if types are left to the user.

## 6. Report

- A table with every finding, the decision and the evidence for it. Say which variants it is based on.
- Open questions: what the samples show, and what the user could have done in the client to cause such a record.
- New fields that could improve the logs.
- The test result, and what the last check still reports.
- If logs now contain something new or leave something out, update [the log guide](../../../template/doc/ai-log/README.md) and say so.
- A proposed commit subject that works as a line in the release notes, e.g. `Keep the output of slash commands in Claude Code logs`.

## Rules

- **Never read or print raw transcripts,** also not with a script of your own. If the masked output isn't enough, ask the user.
- Never copy text from a sample or a conversation into tests, documentation or code comments.
- Don't change committed logs or prices.
- Don't commit or stage anything.
