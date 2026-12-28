---
name: ai-commit
description: Explicitly prepare a Git commit by staging one redacted AI conversation log and preparing metadata and an optional message. Never commit.
---

# Prepare an AI-documented commit

Use only when the user explicitly invokes `$ai-commit`. Work from the repository root.
Do not commit, edit the log or stage any other files. Do not read transcripts or Git state yourself.

1. Parse the optional arguments in any order. Ask about unknown or conflicting arguments.
   - `message` requests a proposed message. Otherwise do not propose one, even in your reply.
   - One of `none`, `minor`, `major` sets `--human-edits <value>`. Otherwise omit it.
   - `current` sets `--current-only` for this thread. Alternatively, `both` sets `--both` to include Claude Code sessions too.
     The default covers Codex sessions in this repository.
2. Choose a 3–5 word kebab-case slug based on the work since the last commit.
3. Only for `message`, draft a plain-text message from this conversation alone. Do not read files or run commands to draft it.
   Write an imperative subject of at most 72 characters, a blank line and up to about 25 lines wrapped at 72 characters.
   Include Goal, Key decisions (alternatives, reasons and who decided) and Dead ends where applicable.
   No Markdown headings, attribution or trailers.
4. Run the exporter once with the selected options. It reads this thread's rollout and writes to `.git`, which the
   workspace sandbox keeps read-only. Request escalated permissions for this command (`sandbox_permissions: "require_escalated"`)
   and give that reason. If they are denied, or it still reports that it cannot write, report that and stop.
   If CODEX_THREAD_ID is unavailable, stop and report that the current thread cannot be identified.

   ```bash
   python3 .ai-commit/export_transcript.py --client codex --session "${CODEX_THREAD_ID:?Missing Codex thread ID}" --slug <slug> [--human-edits <value>] [--current-only | --both]
   ```

   For `message`, append `--message-stdin` and supply the proposal through a quoted heredoc (`<<'COMMIT_MESSAGE'`).
5. Pass on all notes and warnings. On "Nothing to export" or failure, report it and stop.
   Report the log path, cost, output tokens and redaction count. List multiple sessions and flag unrelated work.
   Mention `$ai-commit current` to leave others for later. Ask the user to skim the log for private content,
   stage their code and run `git commit`.
