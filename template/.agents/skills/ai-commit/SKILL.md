---
name: ai-commit
description: Prepare a commit that documents the AI conversation behind it. Exports the conversation since the last commit to doc/ai-log/, stages it, and prepares the commit message with AI metadata trailers (model, tokens, cost, human edits), optionally with a proposed message. Never commits.
argument-hint: "[message] [none|minor|major] [current|both]"
disable-model-invocation: true
allowed-tools: Bash(python3 .ai-commit/export_transcript.py *)
---

# Prepare an AI-documented commit

Use this only when the user explicitly invokes it: `/ai-commit` in Claude Code and GitHub Copilot, `$ai-commit` in Codex.
Other clients are not supported: their conversations can't be exported. If you are running in one, say so and stop.

Arguments given: `$ARGUMENTS`
(Claude Code fills this in. If you see the placeholder, take the arguments from the user's message.)

1. **Arguments.** All are optional and can come in any order:
   - `message`: propose a full commit message (step 3). Without it, do not propose one, not even in your reply.
   - `none`, `minor` or `major`: the user's own assessment of how much they edited the AI's output. Pass it as `--human-edits <value>`.
     Without it, leave the option out; the edits are measured at commit time.
   - `current`: export only this session. Pass it as `--current-only`.
   - `both`: include the sessions of the other supported clients (Claude Code, Codex, GitHub Copilot) as well.
     Pass it as `--both`. Do not combine with `current`.

   If there is a conflict or anything else, ask the user what they mean, then continue.

2. **Slug.** Pick a 3–5 word kebab-case slug for the work done since the last commit, e.g. `add-oauth-login`.
   Base it on what was implemented, not on this commit preparation.

3. **Proposed message, only with `message`.** Write it from this conversation; do not read files or run commands for it.
   - Subject: imperative, at most 72 characters, says what changed. Then a blank line.
   - Body: plain text wrapped at 72 characters, at most about 25 lines, with these paragraphs:
     `Goal:` what the user wanted and why. `Key decisions:` what was chosen over what, why, and whether the user or the AI decided.
     `Dead ends:` what was tried and dropped, and why. Leave out a paragraph that has nothing to say.
   - Only state what the conversation shows. No attribution, Markdown headings or trailers; the script adds the trailers.

4. **Run the export** from the repository root, exactly once, with the command for the client you are running in.

   **Claude Code:**

   ```
   python3 .ai-commit/export_transcript.py --client claude --session ${CLAUDE_SESSION_ID} --slug <slug> [--human-edits <value>] [--current-only | --both]
   ```

   **Codex:**

   ```
   python3 .ai-commit/export_transcript.py --client codex --session "${CODEX_THREAD_ID:?Missing Codex thread ID}" --slug <slug> [--human-edits <value>] [--current-only | --both]
   ```

   In Codex, the export reads this thread's rollout and writes to `.git`, which the workspace sandbox keeps read-only.
   Request escalated permissions for this command (`sandbox_permissions: "require_escalated"`) and give that reason.
   If they are denied, or it still reports that it cannot write, report that and stop.
   If `CODEX_THREAD_ID` is unavailable, stop and report that the current thread cannot be identified.

   **GitHub Copilot** (agent sessions in VS Code and Copilot CLI):

   ```
   python3 .ai-commit/export_transcript.py --client copilot --session "${COPILOT_AGENT_SESSION_ID:?Missing Copilot session ID}" --slug <slug> [--human-edits <value>] [--current-only | --both]
   ```

   If `COPILOT_AGENT_SESSION_ID` is unavailable, as in the "Local" chat of VS Code, stop and report that this
   conversation can't be exported. Don't look for a session ID elsewhere. If a sandbox blocks the export,
   request permission to run it outside and give that reason.

   With `message`, keep the selected options, add `--message-stdin` and pass the proposal as a quoted heredoc:

   ```
   <command> --message-stdin <<'COMMIT_MESSAGE'
   <subject>

   <body>
   COMMIT_MESSAGE
   ```

5. **Report** the log file, estimated cost, Copilot AI credits when shown, output tokens and number of redactions.
   Keep it brief and use the script output.
   - If the log contains more than one session, list them and point out any that look unrelated to this work.
     The argument `current` leaves the others for a later commit.
   - Pass on every warning and note the script printed.
   - Tell the user to skim the log for private content, stage their code changes and run `git commit`.
     The editor opens with the prepared message.

## Rules

- Do **not** run `git commit`, and do not edit the log file.
- Do not read transcripts or the state in `.git` yourself.
- Do not stage anything else; staging the code changes is the user's decision.
- If the script prints "Nothing to export" or fails, say so and stop.
