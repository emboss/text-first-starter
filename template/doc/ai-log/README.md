# AI log

Commits made with AI assistance come with the conversation that led to them.
The transcripts live here, one file per commit. The commit message points to its file with an `AI-Transcript:` trailer.

The logs are records for people, not documentation. They contain ideas that were dropped and statements that are no longer true.
AI agents should ignore them unless you add a specific log to the context, and even then it isn't binding.
This needs a rule in `AGENTS.md`. The one from [text-first-starter](https://github.com/emboss/text-first-starter/blob/main/template/AGENTS.md) covers it.

## Workflow

1. Work with Claude Code, local Codex, GitHub Copilot (agent sessions in VS Code or Copilot CLI), or several of them.
2. Run `/ai-commit` in Claude Code or GitHub Copilot, or `$ai-commit` in Codex, as the last step before committing. It writes the log, stages it and prepares the commit message. It does not commit.
3. Skim the log for anything private. You can correct it by hand; the commit picks up your changes.
4. Stage your code changes and run `git commit`. The editor opens with the prepared message.

| Argument | Effect |
|---|---|
| *(none)* | The message starts with a placeholder. You write subject and body yourself. |
| `message` | The invoking assistant proposes a full message: subject, goal, key decisions and dead ends. Edit it as you like, or save it as it is. |
| `none`, `minor`, `major` | Your own assessment of how much you edited the AI's output. The measurement is recorded as well. |
| `current` | Export only the current session and leave other sessions for a later commit. |
| `both` | Export eligible sessions of all supported clients together. |

Arguments can be combined, e.g. `/ai-commit message minor` or `$ai-commit message minor`.
The skill tells the exporter the client and session (`--client`, `--session`).
Use either `current` (`--current-only`) or `both` (`--both`), never both together.

To back out in the editor, leave the placeholder in place or, with a proposed message, delete all the text or quit with an error (`:cq` in Vim).
`git commit -m "…"` works too: it keeps your message and adds the trailers.
Amending later with `git commit --amend` keeps the trailers, but `git commit --amend -m "…"` replaces the whole message and drops them.

If you run the skill again before committing, the new log replaces the uncommitted one.
Manual changes to the old log are not carried over; a copy is kept in `.git/ai-log/replaced/`.

The export has to write to `.git`. Codex's sandbox keeps that folder read-only, so in Codex the skill asks for approval to run
this one command outside the sandbox. Without write access the export stops before it changes anything.

GitHub Copilot is supported where it runs as an agent session: the agent host in VS Code and Copilot CLI.
The "Local" chat of VS Code stores its conversations elsewhere and can't be exported.

## One-time setup (per clone)

```bash
git config core.hooksPath .githooks
```

This activates the hooks in `.githooks/`. They only act on a commit that adds a log prepared by the skill:

| Hook | What it does |
|---|---|
| `pre-commit` | Measures the human edits and writes them into the log |
| `prepare-commit-msg` | Inserts the prepared message and the trailers |
| `commit-msg` | Refuses the commit while the subject line is missing |
| `post-commit` | Marks the conversation as committed |

Git uses only one hooks directory, so hooks in `.git/hooks/` or of tools such as Husky no longer run after this.

### If you already use Git hooks

Don't set `core.hooksPath`. Let Git run ours in addition to yours, in one of two ways. The export warns if one of the four is missing.

**With Git 2.54 or later,** add them to the Git configuration, once per clone. Your own hooks stay as they are:

```bash
for h in pre-commit prepare-commit-msg commit-msg post-commit; do
  git config hook.ai-commit-$h.event $h
  git config hook.ai-commit-$h.command .githooks/$h
done
```

**With any version of Git,** call them from your hooks:

1. For each of the four hooks you already have, add this line to it, with the matching name. Put it near the top, because generated hooks often end with `exec`:

   ```sh
   [ ! -x .githooks/pre-commit ] || .githooks/pre-commit "$@" || exit 1
   ```

   This is for shell scripts. With Husky, the files are in `.husky/`; create the ones you don't have. That is all, step 2 is not needed.
   A tool that generates its hooks may remove the line when you install it again.

2. Link the others. For hooks you already have, `ln` reports that the file exists and leaves it alone:

   ```bash
   for h in pre-commit prepare-commit-msg commit-msg post-commit; do
     ln -s ../../.githooks/$h .git/hooks/$h
   done
   ```

### Local settings

Optional local files, never committed:

- `.git/ai-log/redact.txt`: strings that must never appear in a log (client names, your username, internal hostnames), one per line. Lines starting with `#` are comments and mask nothing.
- `.git/ai-log/ignore-sessions.txt`: session IDs to exclude, one per line. A bare ID applies to all clients. Use `claude:<id>`, `codex:<id>` or `copilot:<id>` to limit it to one.

Requirements: Python 3.9+ (standard library only) and Git.

## Which conversation a log covers

Each client tracks its own progress. By default a log includes new conversation from all sessions of that client
started in the repository or a subdirectory, including parallel sessions. The first export for each client can include
all its earlier sessions here. The skill lists included sessions and skips the turns invoking itself and their usage.
The session you run the skill in is included even if it was started elsewhere, e.g. in a parent folder or another worktree.
Later exports from other sessions don't look for it there.

The default fits when several sessions led to the commit, e.g. one for the plan and one for the implementation, or a new one after `/clear`.
Use `current` if the other sessions belong to different work, such as another feature developed in parallel.
It skips all of them, and the next export without `current` includes them. To exclude only some sessions, or to exclude them for good, use `ignore-sessions.txt`.

Use `both` only if you want to share conversation from several clients. In a combined export the session IDs are prefixed
with `claude:`, `codex:` or `copilot:`. One log can be pending at a time, even when switching clients.

Claude sessions live under `$CLAUDE_CONFIG_DIR/projects` (default `~/.claude/projects`). Codex reads local
`rollout-*.jsonl` under `$CODEX_HOME/sessions` (default `~/.codex/sessions`). Copilot sessions are read from
`session-state/*/events.jsonl` under `$COPILOT_HOME` (default `~/.copilot`), and belong to the repository they started in.
Archived, compressed, cloud-only and unsaved conversations are outside this scope. For multiple rollouts of one Codex thread
only the latest is used. The Codex reader uses recorded parent relationships to identify inherited history.
A missing parent can leave duplicate entries.

After losing local state, the exporter uses the last commit adding a log for that client as a time cutoff.
The front matter of the logs decides which client they belong to.
This fallback cannot recover local deferrals. Keep the local state private. It contains unredacted file versions for comparison.

## What a log file contains

- **YAML front matter** with machine-readable metadata: `sessions`, `clients`, models, `claude_code_version`, `codex_version`
  and/or `copilot_version`, effort, prompts, decisions, tool calls, tokens, estimated cost and human edits.
- **Summary tables** with the same data for human readers.
- **The conversation.** Recorded prompts and public replies appear in full, including prompts sent while the assistant was working.
  The user's other decisions are visible entries too: where recorded, answers to questions, approved and rejected plans,
  rejected tool calls and interruptions. Questions that were not answered are kept as well.
  The output of commands the user ran (`/…`, `!…`) is cut off after 60 lines or 4,000 characters.

**Left out:** tool calls (commands, file edits, searches) with their results, and the assistant's thinking. The log is meant for rereading
the conversation, not as an audit trail. The summary table shows how often each tool was used, and the commit's diff shows the code changes.
For a rejected call, the log names the tool and, when available, the file or the first line of the command.
If Codex ran a script and the command or file can't be identified, only the tool name appears.

Codex reads legacy user and assistant events and newer completed items, with message records as a fallback.
It matches duplicate records within a turn so repeating the same exchange later still counts. In threads with
user-facing events, raw user messages from other turns need a recorded response to distinguish them from injected context.
It omits injected instructions, private reasoning and compaction summaries. Images are represented by placeholders.
Some clients omit decisions or the text of a plan. Unsupported events, malformed records
and unavailable measurements are reported in notes. Entry types the exporter doesn't know are listed there by name,
as are conversations that don't add up, e.g. replies without tokens. Both can mean that a client changed its format. Only explicitly recorded decisions are classified.
Public messages Codex sent through a tool appear once, even when also recorded as ordinary replies.
Answers to questions Codex asked while it kept working count as answers, not as prompts.

The Copilot log follows what the chat window shows: your messages as displayed, without the context the client adds to them,
and the names of attachments, but not their content. Messages added by skills, other agents or Autopilot are not yours and are left out.
Automatic model-selection notices recorded within the exported turns are included; the resolved model ID is used for subsequent replies and usage.
Questions and plan reviews count as your decision only if the transcript records that you answered them;
without that record, the question is shown with the recorded result. Turns you removed with "rewind" or by editing an earlier message
are gone from Copilot's transcript as well. A typed `/ai-commit` and the turns that run the skill are left out.

"Prompts" counts what the user wrote to the assistant. Commands such as `/model`, shell commands (`!`) and interruptions appear in the log but are not counted.

### Redaction

Before anything is written or cut off, common secret formats are masked: private keys, API tokens, `Bearer` headers,
passwords in URLs and in `password: …`-style settings. Local paths are shortened (repository root → `.`, home directory → `~`).

This is a safety net, not a guarantee. Secrets in unusual formats are not recognized, and **your username can still appear**,
e.g. in a reply that quotes the output of `ls -l`. Add such strings to `redact.txt` and read the log before you publish it.

### Tokens and cost

| Category | Meaning |
|---|---|
| Output | Model output, including any reasoning already counted by the client |
| Input (uncached) | New input processed at the full price |
| Cache writes | Input stored for reuse by later requests |
| Cache reads | The conversation so far, read again on every request. Usually by far the largest number, at a fraction of the input price |

There is deliberately no grand total: it would mostly reflect the number of cache reads, i.e. the length of the conversation.

The **estimated cost** (`cost_usd_estimate`) covers all clients in the log. Claude Code and Codex use the API list
prices in `.ai-commit/pricing.json`, which have to be updated by hand.

Logs that include GitHub Copilot also show **Copilot AI credits** (`copilot_ai_credits`). These are the charges
GitHub recorded for Copilot requests alone. The USD estimate already includes their value at `ai_credit_usd`
from the same file. Credits included in a plan may mean that you pay nothing extra.

If GitHub's breakdown is missing or disagrees with the total, the log keeps the total and shows the cost per
token category as unknown. A request without a complete recorded charge stays unpriced. The log names its model
and marks any remaining credit subtotal as partial. If no charge is available, credits are `null` in the front
matter and unavailable in the trailer. A recorded zero counts as zero.

The estimate covers recorded tokens, including identifiable subagents active during the selected interval. Child conversations
are excluded. Missing links, activity outside that interval and unavailable child rollouts can leave subagent usage incomplete.
Extra fees such as web searches are excluded. Subscription billing differs from API pricing.

Codex uses per-response usage for turns that have it. Other turns use changes in cumulative token counts. Cached reads and writes
are subtracted from input before pricing. Reasoning tokens already counted in output are never added again.
The OpenAI table uses standard API rates and the recorded request size. Service-tier and regional adjustments
are excluded. A missing model price, aggregated request with uncertain pricing or cache write with no recorded
lifetime leaves that usage unpriced. The log names affected models. Reported costs then cover only priced usage.
If no cost or token count is available, the corresponding value is `null` in front matter and unavailable in trailers.

### Human edits

At commit time, the staged files are compared with the last version that can be reconstructed from successful AI edits:

| Value | Meaning |
|---|---|
| `none` | No line differs |
| `minor` | Up to 20 changed lines, or up to 10 % of the lines in the compared files if that is more |
| `major` | More than that |
| `unspecified` | Nothing to compare, and no assessment given |

Limits of the measurement:

- Changes outside recorded edit tools count as human, including formatters or shell commands run by the assistant.
- Files the assistant never edited with these tools, or whose last version can't be reconstructed, are only counted as "other files".
- Changes made before the assistant first edited a file are not detected.

Claude Code can provide the original text for Write and Edit operations. Codex records the full contents only
for files it creates; later updates and moves are followed by applying the recorded diffs. Files that existed before can't be compared.
If a diff is incomplete or a hunk matches more than one place, the file counts as "not compared" even if
one match is at the recorded line number.
Copilot records only what it changed: like Codex, only files it created can be followed, through its edits and patches.
The exporter never uses the working tree to guess the AI's version.

If that gives a wrong picture, pass your own assessment. It is then marked as `declared`, next to the measurement.

## Commit trailers

```
AI-Transcript: doc/ai-log/2026-11-14-1834-add-oauth-login.md
AI-Session: 3f2c1d8e-…
AI-Client: GitHub Copilot
AI-Model: claude-opus-5-6
AI-Effort: high
AI-Prompts: 4
AI-Tokens: output 23456, input 12345, cache-write 100000, cache-read 1098766
AI-Cost-Estimate: 1.54 USD
AI-Copilot-Credits: 154.00
Human-Edits: minor (measured: 7 lines changed in 2 of 5 files AI edited)
AI-Message-Draft: yes
```

`AI-Session` appears once per session. `AI-Client` names the program, or several if the log covers more than one.
`AI-Model` names the models the user talked to. Models used only by subagents are listed in the log, and their tokens and cost are included.
`AI-Copilot-Credits` appears only for logs that include Copilot. `AI-Cost-Estimate` stays in USD for all logs.
`AI-Message-Draft` marks a message that started as an assistant's proposal, whether or not it was edited.

The AI is never added as a co-author. Trailers you write yourself are preserved.

Trailers are queryable with plain Git, e.g. estimated cost per commit:

```bash
git log --format='%h %<(50,trunc)%s %(trailers:key=AI-Cost-Estimate,valueonly,separator=%x2C)'
```

On GitHub, `.gitattributes` marks the logs as generated, so they are collapsed in diffs.
