# AI log

Commits made with AI assistance come with the conversation that led to them.
The transcripts live here, one file per commit. The commit message points to its file with an `AI-Transcript:` trailer.

## Workflow

1. Work with Claude Code as usual.
2. Run `/ai-commit` in Claude Code as the last step before committing. It writes the log, stages it and prepares the commit message. It does not commit.
3. Skim the log for anything private. You can correct it by hand; the commit picks up your changes.
4. Stage your code changes and run `git commit`. The editor opens with the prepared message.

| Argument | Effect |
|---|---|
| *(none)* | The message starts with a placeholder. You write subject and body yourself. |
| `message` | Claude proposes a full message: subject, goal, key decisions and dead ends. Edit it as you like, or save it as it is. |
| `none`, `minor`, `major` | Your own assessment of how much you edited the AI's output. The measurement is recorded as well. |
| `current` | Export only the current session and leave other sessions for a later commit. |

Arguments can be combined, e.g. `/ai-commit message minor`.

To back out in the editor, leave the placeholder in place or, with a proposed message, delete all the text or quit with an error (`:cq` in Vim).
`git commit -m "…"` works too: it keeps your message and adds the trailers.
Amending later with `git commit --amend` keeps the trailers, but `git commit --amend -m "…"` replaces the whole message and drops them.

If you run `/ai-commit` again before committing, the new log replaces the uncommitted one.
Manual changes to the old log are not carried over; a copy is kept in `.git/ai-log/replaced/`.

## One-time setup (per clone)

```bash
git config core.hooksPath .githooks
```

This activates the hooks in `.githooks/`. They only act on a commit that adds a log prepared by `/ai-commit`:

| Hook | What it does |
|---|---|
| `pre-commit` | Measures the human edits and writes them into the log |
| `prepare-commit-msg` | Inserts the prepared message and the trailers |
| `commit-msg` | Refuses the commit while the subject line is missing |
| `post-commit` | Marks the conversation as committed |

Git uses only one hooks directory, so hooks in `.git/hooks/` no longer run after this.

Optional local files, never committed:

- `.git/ai-log/redact.txt`: strings that must never appear in a log (client names, your username, internal hostnames), one per line.
- `.git/ai-log/ignore-sessions.txt`: ids of Claude Code sessions that must never be exported, one per line.

Requirements: Python 3.9+ (standard library only) and Git.

## Which conversation a log covers

Everything since the last committed log, from **all** Claude Code sessions started in this repository, including those before a `/clear` and parallel ones.
`/ai-commit` lists the sessions it included. The very first log covers all earlier sessions in this repository.
The turns that run `/ai-commit` itself are left out, and so are their tokens.

## What a log file contains

- **YAML front matter** with machine-readable metadata: sessions, models, Claude Code version, effort, prompts,
  decisions, tool calls, tokens, estimated cost and human edits.
- **Summary tables** with the same data for human readers.
- **The conversation.** Prompts and Claude's replies are complete, including prompts sent while Claude was working.
  The user's other decisions are visible entries too: answers to Claude's questions, approved and rejected plans,
  rejected tool calls and interruptions.
- **Tool calls** (commands, file edits, searches) in collapsible blocks. Their input and output, **file edits included**,
  are cut off after 60 lines or 4,000 characters. The commit's diff shows the complete code changes.
- **Claude's thinking**, only where Claude Code stored it as text, which it often doesn't.

"Prompts" counts what the user wrote to Claude. Commands such as `/model`, shell commands (`!`) and interruptions appear in the log but are not counted.

### Redaction

Before anything is written or cut off, common secret formats are masked: private keys, API tokens, `Bearer` headers,
passwords in URLs and in `password: …`-style settings. Local paths are shortened (repository root → `.`, home directory → `~`).

This is a safety net, not a guarantee. Secrets in unusual formats are not recognized, and **your username can still appear**,
e.g. in the output of `ls -l`. Add such strings to `redact.txt` and read the log before you publish it.

### Tokens and cost

| Category | Meaning |
|---|---|
| Output | What Claude wrote, including thinking |
| Input (uncached) | New input processed at the full price |
| Cache writes | Input stored for reuse by later requests |
| Cache reads | The conversation so far, read again on every request. Usually by far the largest number, at a fraction of the input price |

There is deliberately no grand total: it would mostly reflect the number of cache reads, i.e. the length of the conversation.

The cost is an **estimate** from the API list prices in `.claude/skills/ai-commit/scripts/pricing.json`, which have to be updated by hand.
It covers the tokens in the transcripts, subagents included, but not extra fees such as web searches.
With a Claude subscription you don't pay this amount. Models without a listed price are named and not included.

### Human edits

At commit time, the staged files are compared with the last version Claude wrote using its edit tools:

| Value | Meaning |
|---|---|
| `none` | No line differs |
| `minor` | Up to 20 changed lines, or up to 10 % of the lines in the compared files if that is more |
| `major` | More than that |
| `unspecified` | Nothing to compare, and no assessment given |

Limits of the measurement:

- Any change made outside Claude's edit tools counts as human, including those of a formatter or a shell command run by Claude.
- Files Claude never edited with these tools, or whose last version can't be reconstructed, are only counted as "other files".
- Changes made before Claude first edited a file are not detected.

If that gives a wrong picture, pass your own assessment. It is then marked as `declared`, next to the measurement.

## Commit trailers

```
AI-Transcript: doc/ai-log/2026-11-14-1834-add-oauth-login.md
AI-Session: 3f2c1d8e-…
AI-Model: claude-opus-5-6
AI-Effort: high
AI-Prompts: 4
AI-Tokens: output 23456, input 12345, cache-write 100000, cache-read 1098766
AI-Cost-Estimate: 1.54 USD
Human-Edits: minor (measured: 7 lines changed in 2 of 5 files Claude edited)
AI-Message-Draft: yes
Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
```

`AI-Session` appears once per session. `AI-Message-Draft` marks a message that started as Claude's proposal, whether or not it was edited.

Trailers are queryable with plain Git, e.g. estimated cost per commit:

```bash
git log --format='%h %<(50,trunc)%s %(trailers:key=AI-Cost-Estimate,valueonly,separator=%x2C)'
```

On GitHub, `.gitattributes` marks the logs as generated, so they are collapsed in diffs.

## Next step: GitHub Pages timeline

The front matter is designed for a static site generator (Jekyll on GitHub Pages reads it directly).
Planned: a timeline page that shows, per commit, the prompts, the conversation, the diff and the estimated cost side by side,
plus aggregate stats such as cost per feature and the share of commits without human edits.
