---
name: ai-commit
description: Prepare a commit that documents the AI conversation behind it. Exports the conversation since the last commit to doc/ai-log/, stages it, and prepares the commit message with AI metadata trailers (model, tokens, cost, human edits), optionally with a proposed message. Never commits.
argument-hint: "[message] [none|minor|major] [current|both]"
disable-model-invocation: true
allowed-tools: Bash(python3 .ai-commit/export_transcript.py *)
---

# Prepare an AI-documented commit

Arguments given: `$ARGUMENTS`

1. **Arguments.** All are optional and can come in any order:
   - `message`: propose a full commit message (step 3). Without it, do not propose one, not even in your reply.
   - `none`, `minor` or `major`: the user's own assessment of how much they edited the AI's output. Pass it as `--human-edits <value>`.
     Without it, leave the option out; the edits are measured at commit time.
   - `current`: export only this session. Pass it as `--current-only`.
   - `both`: include Codex sessions as well as Claude Code. Pass it as `--both`. Do not combine with `current`.

   If there is a conflict or anything else, ask the user what they mean, then continue.

2. **Slug.** Pick a 3–5 word kebab-case slug for the work done since the last commit, e.g. `add-oauth-login`.
   Base it on what was implemented, not on this commit preparation.

3. **Proposed message, only with `message`.** Write it from this conversation; do not read files or run commands for it.
   - Subject: imperative, at most 72 characters, says what changed. Then a blank line.
   - Body: plain text wrapped at 72 characters, at most about 25 lines, with these paragraphs:
     `Goal:` what the user wanted and why. `Key decisions:` what was chosen over what, why, and whether the user or the AI decided.
     `Dead ends:` what was tried and dropped, and why. Leave out a paragraph that has nothing to say.
   - Only state what the conversation shows. No attribution, Markdown headings or trailers; the script adds the trailers.

4. **Run the export** from the repository root, exactly once:

   ```
   python3 .ai-commit/export_transcript.py --client claude --session ${CLAUDE_SESSION_ID} --slug <slug> [--human-edits <value>] [--current-only | --both]
   ```

   With `message`, keep the selected options, add `--message-stdin` and pass the proposal as a heredoc:

   ```
   python3 .ai-commit/export_transcript.py --client claude --session ${CLAUDE_SESSION_ID} --slug <slug> --message-stdin <<'COMMIT_MESSAGE'
   <subject>

   <body>
   COMMIT_MESSAGE
   ```

5. **Report** briefly, from the script output: the log file, estimated cost, output tokens and number of redactions.
   - If the log contains more than one session, list them and point out any that look unrelated to this work.
     `/ai-commit current` leaves the others for a later commit.
   - Pass on every warning and note the script printed.
   - Tell the user to skim the log for private content, stage their code changes and run `git commit`.
     The editor opens with the prepared message.

## Rules

- Do **not** run `git commit`, and do not edit the log file.
- Do not stage anything else; staging the code changes is the user's decision.
- If the script prints "Nothing to export", say so and stop.
