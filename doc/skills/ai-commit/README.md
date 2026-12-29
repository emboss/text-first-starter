# ai-commit

A skill for [Claude Code](https://claude.com/claude-code), [Codex](https://developers.openai.com/codex/) and
[GitHub Copilot](https://github.com/features/copilot) that documents the AI conversation behind a Git commit.

`/ai-commit` (Claude Code, Copilot) or `$ai-commit` (Codex) exports the conversation since the last committed log to a Markdown file, stages it and prepares a commit message that points to it.
You review, write the message and commit. The skill itself never commits.

## Purpose

A diff shows what changed, but not how it came about. With AI-assisted development, the prompts, the decisions and the dead ends
are often the more instructive part. This skill makes them part of the project history:

- **Transparent:** readers can follow the recorded dialogue behind every commit: prompts, replies, your decisions,
  the model, tokens, estimated cost, and how much was edited by hand.
- **Made for rereading:** the log contains what was said, not an audit trail. Tool calls, their results and thinking are left out.
- **Little overhead:** one command before you commit. Everything except the optional message proposal is done by a script, not by the model.
- **You stay in charge:** the commit message is yours. Nothing is committed until you have had the chance to review the log.

A resulting commit message:

```
Add undo for the last move

Players asked for a way back after a wrong click.

AI-Transcript: doc/ai-log/2026-11-14-1834-add-undo.md
AI-Session: 3f2c1d8e-…
AI-Client: GitHub Copilot
AI-Model: claude-opus-5-6
AI-Effort: high
AI-Prompts: 4
AI-Tokens: output 23456, input 12345, cache-write 100000, cache-read 1098766
AI-Cost-Estimate: 1.54 USD
AI-Copilot-Credits: 154.00
Human-Edits: minor (measured: 7 lines changed in 2 of 5 files AI edited)
```

### Why plans appear twice

`ai-commit` must work independently of whether a project's `AGENTS.md` tells agents to save approved plans in `doc/plans/`.
The log therefore keeps every plan recorded in the conversation, including the approved one.

When a plan goes through several iterations, the conversation shows how it evolved, which proposals were rejected
and how the user's feedback shaped the result. Only the approved version is saved in `doc/plans/`.

Even when the first proposal is approved unchanged, the two records serve different purposes.
The saved plan tells you what was agreed upon. The conversation tells you how that agreement came about.

## Installation

Requirements: Claude Code, local Codex or GitHub Copilot (agent sessions in VS Code, or Copilot CLI), Git and Python 3.9+ (standard library only). Developed on Linux with Git 2.34 and Python 3.10; not tested on macOS or Windows.

1. Add the skill to your project as described in the [main README](../../../README.md), with or without Copier. It consists of:

   | Path | Purpose |
   |---|---|
   | `.agents/skills/ai-commit/` | The skill, for all clients |
   | `.claude/skills/ai-commit` | Link to it for Claude Code |
   | `.ai-commit/` | The scripts |
   | `.githooks/` | Git hooks that insert the message and measure human edits |
   | `doc/ai-log/README.md` | Explains the logs to readers of your repository |
   | `.gitattributes` | Collapses the logs in diffs on GitHub. If you already have this file, add the line to it |

   If `.claude/skills/ai-commit` is a folder from an earlier version instead of a link, delete it before you add the skill.

2. Activate the hooks, once per clone:

   ```bash
   git config core.hooksPath .githooks
   ```

   **Not if you already use Git hooks,** in `.git/hooks/` or through a tool such as Husky: Git would ignore them.
   [Run both](../../../template/doc/ai-log/README.md#if-you-already-use-git-hooks) instead.

## Usage

| Claude Code, Copilot | Codex | Effect |
|---|---|---|
| `/ai-commit` | `$ai-commit` | You write the commit message |
| `/ai-commit message` | `$ai-commit message` | Review a proposed message |
| `/ai-commit minor` | `$ai-commit minor` | Declare your own assessment (`none`, `minor`, `major`) |
| `/ai-commit current` | `$ai-commit current` | Export only this session |
| `/ai-commit both` | `$ai-commit both` | Include all supported clients in a single log |

In the "Local" chat of VS Code, the skill says that the conversation can't be exported and stops.

The default includes all eligible sessions of the invoking client in this repository. Combine options in any order,
e.g. `$ai-commit message minor`. Choose at most one of `current` and `both`.

Codex asks for approval to run the export outside its sandbox, because the sandbox keeps `.git` read-only.

Then skim the log, stage your code and run `git commit`.

**Before you publish a log, read it.** Common secret formats are masked, but that is a safety net, not a guarantee.
The first log for each client can include earlier sessions in the repository.

[The log guide](../../../template/doc/ai-log/README.md) explains the arguments, metadata, redaction, costs and limits of human edit measurement.

## How it works

Paths are relative to a project that uses the skill. In this repository the files are in [`template/`](../../../template/).

1. The [skill](../../../template/.agents/skills/ai-commit/SKILL.md) picks a slug, optionally drafts a message
   and runs the Python exporter with the command for the current client.
2. [`.ai-commit/export_transcript.py`](../../../template/.ai-commit/export_transcript.py) selects new conversation, masks secrets,
   renders and stages one log, and saves the prepared message locally. The command names the client and session,
   e.g. `--client codex --session "$CODEX_THREAD_ID"`. Options `--current-only` and `--both` correspond to the table above.
   Everything specific to a client is in its module in [`.ai-commit/clients/`](../../../template/.ai-commit/clients/).
3. At commit time the hooks in `.githooks/` call `commit_hooks.py` to compare staged files with known AI edits,
   insert the message and trailers, and require a subject. The AI is named in `AI-Model`, never as a co-author.

### Maintenance

- **Prices** are maintained in `.ai-commit/pricing.json`, with one block per provider, from the linked
  [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing),
  [OpenAI](https://developers.openai.com/api/docs/pricing/) and
  [GitHub](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing) pages. In this repository,
  run `/update-ai-pricing` (Claude Code, Copilot) or `$update-ai-pricing` (Codex) to check and update them.
  The [repository-only skill](../../../.agents/skills/update-ai-pricing/SKILL.md) describes the workflow and
  how it handles unverifiable prices. Projects can update the file by hand.
  Copilot records each request's charge in `copilotUsage.totalNanoAiu`. Divide by a billion for AI credits.
  GitHub's block only needs the USD price of a credit. The optional `tokenDetails` supply the breakdown
  only when their charges add up to the recorded total.
- **Transcript formats** are internal and may change. The Codex reader follows the
  [rollout records](https://github.com/openai/codex/blob/main/codex-rs/history/src/rollout_payload.rs)
  and [persistence rules](https://github.com/openai/codex/blob/main/codex-rs/rollout/src/policy.rs).
  The Copilot reader follows the session event schema of the Copilot SDK (`session-events.schema.json`).
  See [When a format changes](#when-a-format-changes).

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
New fields are listed for information. The exit code is 1 if something needs attention.

To see what a type looks like, print records with all text masked. Field names are kept, so read the output before you share or commit it.

```bash
python3 .ai-commit/check_formats.py --sample user_v2                          # the newest record
python3 .ai-commit/check_formats.py --sample user_v2 --variants               # one record per variant
python3 .ai-commit/check_formats.py --sample user --where promptId=missing    # only records without this field
```

`--where` also takes a JSON type, e.g. `message.content=list`.

**In your project:** update the skill to the latest version. If something is still reported,
[open an issue](https://github.com/emboss/text-first-starter/issues) with the names and versions from the report.

**In this repository:** start `/sync-transcript-formats` (Claude Code, Copilot) or `$sync-transcript-formats` (Codex), optionally with a client,
e.g. `/sync-transcript-formats claude`. The AI classifies the findings from masked samples, writes failing tests, adapts the readers and updates `formats.json`.
It asks only about types the samples can't settle, and never commits. Review above all what it added to `IGNORED`: that is no longer reported.
[The skill](../../../.agents/skills/sync-transcript-formats/SKILL.md) contains the steps, also for doing it by hand.

### Adding a client

1. Write a module in `.ai-commit/clients/`. The interface is described in [`__init__.py`](../../../template/.ai-commit/clients/__init__.py). Register it there in `CLIENTS`.
   Then run `check_formats.py --client <name>` until every type is either used or ignored, and `--update` to add it to `formats.json`.
2. Add its provider with `source`, `as_of` and `models` to `pricing.json`, unless the provider is already there.
3. Add its command with `--client <name>` to the export step in `SKILL.md`, and name it where the skill lists the clients.
4. Add a session builder to `helpers.py` and concrete classes for the shared tests in `test_export.py`, `test_commit.py` and `test_formats.py`.
   Those for `test_commit.py` go to their own file, `test_commit_<client>.py`.

The option `both` includes every registered client.

## Planned

- A timeline page, e.g. with GitHub Pages: prompts, conversation, diff and estimated cost side by side for each commit,
  plus statistics such as cost per feature. The front matter of the logs is designed to be read by a static site generator.

## Tests

The tests are in [`tests/skills/ai-commit/`](../../../tests/skills/ai-commit/). To run only these:

```bash
python3 -m unittest discover -s tests/skills/ai-commit -t tests
```

They need only Python and Git, no API access or installed AI clients, and take about half a minute.
Use `-k Claude`, `-k Codex` or `-k Copilot` to select client-specific classes. Run them all to include mixed and shared tests.

| File | Covers |
|---|---|
| `test_redaction.py` | Secret formats that must be masked, ordinary code that must stay unchanged, paths, control characters |
| `test_cost.py` | Token counts, prices per category, fast mode, long prompts, unknown models, layout of the price list |
| `test_export.py` | What ends up in a log: prompts but no tool calls, several sessions, `current`, re-runs, dry run, a read-only `.git` |
| `test_commit.py` | Shared tests with real commits: placeholder, proposal, `-m`, `-a`, `--amend`, partial commits, human edits. Also the combination with existing hooks |
| `test_commit_claude.py`, `test_commit_codex.py`, `test_commit_copilot.py` | Run the shared commit tests for each client, plus its own cases of human edits. Separate files, so that they can run in parallel |
| `test_claude.py`, `test_codex.py`, `test_copilot.py` | Format-specific cases, decisions, plans and open questions, usage, subagents and recorded diffs |
| `test_mixed.py` | Combined logs, independent progress and compatibility with older state |
| `test_formats.py` | Unknown types, implausible conversations, `check_formats.py`, its samples and their masking |
| `test_skill.py` | The commands in the skill file: script path, options, permission rule, no automatic start, unsupported clients |
| `helpers.py` | The throwaway repository and synthetic session builders for the clients |

### The throwaway repository

The export and commit tests don't mock Git. Each one creates a temporary repository, installs the skill and the hooks from this project in it,
writes fake session transcripts and makes real commits. Home directory, Git configuration and the client directories are temporary too,
so your own are neither read nor changed. Everything is deleted afterwards.

To look at the generated logs and commits yourself, keep the repositories. Their paths are printed:

```bash
AI_COMMIT_KEEP=1 python3 -m unittest discover -s tests/skills/ai-commit -t tests -k test_proposal_can_be_accepted
```

### Test with your own transcripts

The fake transcripts can't reveal a change in a client's format. For that, run `check_formats.py`, see [When a format changes](#when-a-format-changes).

### Not covered

Apart from the commands in the skill file, the tests start at the export script. Whether a client follows `SKILL.md`, e.g. handles the arguments correctly or writes a good proposal, has to be checked by hand.

### Adding a test

Add shared scenarios to the existing mixins in `test_export.py` and `test_commit.py`. Each has concrete test classes
per client, those for commits in `test_commit_<client>.py`. Use `.assistant()` for replies, and put raw client events in the corresponding format-specific test module.
A standalone case uses Claude by default. Set `client = "codex"` on the test class to switch.

```python
class MyTest(RepoTestCase):
    def test_something(self):
        session = self.repo.session("a").user("A prompt").write("a.txt", "from AI\n")
        self.repo.write("a.txt", "changed by hand\n")
        self.repo.export(session)
        self.repo.git("add", "-A")
        self.repo.commit(subject="My commit")
        self.assertIn("minor", self.repo.trailer("Human-Edits")[0])
```
