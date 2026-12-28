# ai-commit

A [Claude Code](https://claude.com/claude-code) skill that documents the AI conversation behind a Git commit.

`/ai-commit` exports the conversation since the last commit to a Markdown file, stages it and prepares a commit message that points to it.
You review, write the message and commit. The skill itself never commits.

## Purpose

A diff shows what changed, but not how it came about. With AI-assisted development, the prompts, the decisions and the dead ends
are often the more instructive part. This skill makes them part of the project history:

- **Transparent:** readers can follow the complete dialogue behind every commit: prompts, replies, your decisions,
  the model, tokens, estimated cost, and how much was edited by hand.
- **Little overhead:** one command before you commit. Everything except the optional message proposal is done by a script, not by the model.
- **You stay in charge:** the commit message is yours. Nothing is committed until you have had the chance to review the log.

A resulting commit message:

```
Add undo for the last move

Players asked for a way back after a wrong click.

AI-Transcript: doc/ai-log/2026-11-14-1834-add-undo.md
AI-Session: 3f2c1d8e-…
AI-Model: claude-opus-5-6
AI-Effort: high
AI-Prompts: 4
AI-Tokens: output 23456, input 12345, cache-write 100000, cache-read 1098766
AI-Cost-Estimate: 1.54 USD
Human-Edits: minor (measured: 7 lines changed in 2 of 5 files Claude edited)
Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
```

## Installation

Requirements: Claude Code, Git and Python 3.9+ (standard library only). Developed on Linux with Git 2.34 and Python 3.10; not tested on macOS or Windows.

1. Copy these into the root of your repository:

   | Path | Purpose |
   |---|---|
   | `.claude/skills/ai-commit/` | The skill and its scripts |
   | `.githooks/` | Git hooks that insert the message and measure human edits |
   | `doc/ai-log/README.md` | Explains the logs to readers of your repository |
   | `.gitattributes` | Collapses the logs in diffs on GitHub. If you already have this file, add the line to it |

2. Activate the hooks, once per clone:

   ```bash
   git config core.hooksPath .githooks
   ```

   Git then ignores `.git/hooks/`. If you already use hooks there or through another tool, combine them first.

## Usage

```
/ai-commit                  you write the commit message
/ai-commit message          Claude proposes a message, which you can edit
/ai-commit minor            your own assessment of the human edits (none, minor, major)
/ai-commit current          export only this session, not parallel ones
```

Then skim the log, stage your code and run `git commit`.

**Before you publish a log, read it.** Common secret formats are masked, but that is a safety net, not a guarantee.
The first log also covers every earlier Claude Code session in the repository.

[doc/ai-log/README.md](doc/ai-log/README.md) describes the arguments, the log format, redaction, cost and the measurement of human edits, including their limits.

## How it works

1. **`/ai-commit`** ([SKILL.md](.claude/skills/ai-commit/SKILL.md)): Claude picks a name for the log, writes the proposal if you asked for one, and runs the export script.
2. **`export_transcript.py`** reads the session transcripts Claude Code keeps under `~/.claude/projects/`, masks secrets,
   writes and stages the log, and stores the prepared message in `.git/ai-log/state.json`.
3. **`git commit`** runs the hooks in `.githooks/`, which call `commit_hooks.py`. It compares the staged files with Claude's last versions,
   inserts the message and trailers, and refuses a commit without a subject. Commits without a new log are left alone.

```
.claude/skills/ai-commit/
  SKILL.md                      instructions for Claude
  scripts/export_transcript.py  the export
  scripts/commit_hooks.py       the Git hooks' logic
  scripts/pricing.json          API list prices for the cost estimate
.githooks/                      thin wrappers around commit_hooks.py
doc/ai-log/                     the logs and their documentation
tests/                          the test suite
```

### Maintenance

- **Prices:** `pricing.json` is updated by hand from the [pricing page](https://platform.claude.com/docs/en/about-claude/pricing). Change `as_of` as well.
  Models without a price are named in the log, not guessed.
- **Transcript format:** it is internal to Claude Code and can change with any version. After an update, run the real-session test below.

## Tests

```bash
python3 -m unittest discover -s tests
```

The suite needs only Python and Git, no API access and no Claude Code. It takes about 15 seconds.

| File | Covers |
|---|---|
| `test_redaction.py` | Secret formats that must be masked, ordinary code that must stay unchanged, paths, control characters |
| `test_cost.py` | Token counts, prices per category, fast mode, long prompts, unknown models |
| `test_export.py` | What ends up in a log: prompts, decisions, several sessions, `current`, re-runs, dry run |
| `test_commit.py` | Real commits: placeholder, proposal, `-m`, `-a`, `--amend`, partial commits, human edits |
| `helpers.py` | The throwaway repository and a builder for fake Claude Code sessions |

### The throwaway repository

The export and commit tests don't mock Git. Each one creates a temporary repository, installs the skill and the hooks from this project in it,
writes fake session transcripts and makes real commits. Home directory, Git configuration and Claude Code folder are temporary too,
so your own are neither read nor changed. Everything is deleted afterwards.

To look at the generated logs and commits yourself, keep the repositories. Their paths are printed:

```bash
AI_COMMIT_KEEP=1 python3 -m unittest discover -s tests -k test_proposal_can_be_accepted
```

### Test with a real session

The fake transcripts can't reveal a change in Claude Code's format. This optional test does a dry run on one of your own sessions.
It changes nothing and doesn't print the conversation, but this project has to be a Git repository:

```bash
AI_COMMIT_REAL_SESSION=<session id> python3 -m unittest discover -s tests -k RealSession
```

The session id is the name of a `.jsonl` file under `~/.claude/projects/`.

### Not covered

The tests start at the export script. Whether Claude follows `SKILL.md`, e.g. handles the arguments correctly or writes a good proposal, has to be checked by hand.

### Adding a test

```python
class MyTest(RepoTestCase):
    def test_something(self):
        session = self.repo.session("a").user("A prompt").write("a.txt", "from Claude\n")
        self.repo.write("a.txt", "changed by hand\n")
        self.repo.export(session)
        self.repo.git("add", "-A")
        self.repo.commit(subject="My commit")
        self.assertIn("minor", self.repo.trailer("Human-Edits")[0])
```
