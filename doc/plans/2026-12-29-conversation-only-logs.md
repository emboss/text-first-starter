# ai-commit: log only the conversation, without tool calls

## Context

The logs in `doc/ai-log/` contain every tool call with its input and result. That is an audit trail, but the purpose is to reread the
conversation. In a dry run on this repo, tool blocks were 426 of 471 KB; about 40 KB were actual conversation.

Decided with the user:

- **Tool calls:** left out completely, no placeholder. The count per tool stays in the summary table.
- **Thinking:** left out.
- **Metadata:** front matter, summary tables and trailers stay unchanged.

There is no option for the old format. Committed logs are not changed.

## What the log contains afterwards

| Stays | Goes |
|---|---|
| Prompts, replies, images as placeholders | Input and result of every tool call, including file edits |
| Plans, questions with answers, approvals, rejections, interruptions | Thinking |
| Commands (`/x`), shell commands (`!x`) and their output (still cut off at 60 lines / 4,000 characters) | |

**Some conversation exists only inside tool calls** and would get lost if all blocks were simply dropped. It needs explicit handling:

1. **Plans without a result** (session ended or was interrupted): today the plan is only rendered after a result.
2. **Plans missing from the call's input:** in local transcripts, 5 of 9 `ExitPlanMode` calls have an empty input. After an approval, the text can be in
   `toolUseResult.plan`. If it is in neither place, the log says that the text was not recorded.
3. **Questions without an answer** (`AskUserQuestion`, `request_user_input`, `request_user_input_async`): today visible only as tool input.
4. **Rejected calls in Codex:** the log says only "rejected a tool call"; which one was visible in the block above it.

Not affected: Codex's `send_message_to_user_async`. In the one local case, the text is also recorded as a normal reply.

## Changes

### Scripts (`template/.ai-commit/`)

**`export_transcript.py`**
- `render_conversation()`: skip `thinking`. For `tool_use`, render only what the client's new `spoken()` returns (as the assistant's text),
  then the user's decision as today. The check for a missing result moves behind `spoken()`. Remove the `ExitPlanMode` special case.
- `declined`: name the call, `rejected `name` summary`, as for Claude. Keep "rejected a tool call" as fallback.
- Delete what is unused then: `render_tool_input`, `changes_diff`, `LANG_BY_EXT`, `lang_for`, and the `html` import.
  Keep `truncate` (shell output), `tool_summary` and `tool_result_text` (decisions).
- Update the docstring ("tool calls collapsed").

**`clients/__init__.py`**: document `spoken(block, result, detail) -> Markdown`: what a tool call told the user, i.e. a plan or an unanswered question, otherwise "".

**`clients/claude.py`**: `spoken()` for `ExitPlanMode` (input, then `detail["plan"]`, then the "not recorded" text) and for `AskUserQuestion`
without a successful result. Reuse `answers_text()` from `transcript.py`, which already prints "(no answer)".

**`clients/codex.py`**
- `read()`: attach the normalized questions to the block when asked and remove them once answered (`asked` and `sync_answers()` already track both).
  `spoken()` renders what is left.
- Pass the `tool(...)` block to all three `emit("declined")` calls.
- Keep `readable()`: it is no longer needed for display, but masking multi-line secrets in the summary of a rejected `exec` depends on it. Say so in the comment.

**Unchanged:** `commit_hooks.py`, `checks.py`, `transcript.py`, `check_formats.py`, `formats.json`, `pricing.json`. Human edits, tokens, tool counts and
format checks use the transcript entries, not the rendered log. Everything still goes through `Cleaner.entry()` before it is shortened.

### Tests (`tests/skills/ai-commit/`)

- `test_export.py` (both clients)
  - New: input and result of a tool call are not in the log, but the call is counted.
  - `test_long_output_is_cut_off` and the private key test use tool output. Move them to `test_claude.py` with `!` output; only Claude Code has it.
    Keep a shared test that masks secrets in prompts and replies.
- `test_claude.py`: thinking is left out; plan without a result; plan only in `toolUseResult`; plan recorded nowhere; unanswered question.
  `test_decisions_of_the_user_are_visible` must pass unchanged.
- `test_codex.py`
  - New: unanswered sync and async questions appear once, answered ones are not repeated; a rejected call is named.
  - Adapt the tests that look for tool content: `test_patch_and_answers`, `test_only_completed_tool_result_and_call_are_paired` (check counts and absence).
  - `test_exec_scripts_are_readable` tests `codex.tool()` directly. The two tests with secrets in `exec` scripts use rejected calls, otherwise they
    would pass without testing anything. `test_file_changes_are_shown_as_a_diff` is deleted.

### Documentation

- `template/doc/ai-log/README.md`, "What a log file contains": replace the bullets on tool calls and thinking with what is left out and why
  (the commit's diff shows the code changes). Remove the sentence on `exec` programs, mention unanswered questions, check the redaction section
  for examples of tool output (`ls -l`).
- `doc/skills/ai-commit/README.md`: one sentence under "Purpose" that the log is for rereading, not an audit trail; test table if descriptions change.
- `AGENTS.md`, `ai-commit` rules: tool calls and thinking are left out on purpose, but plans, questions and decisions inside them are conversation and must stay.
- `CHANGELOG.md`: new section `0.2.0 – unreleased`. No steps for users; older logs stay as they are. Tagging the release is up to the user.
- No change: `SKILL.md` (arguments and commands stay the same), `README.md`, `copier.yml`, `CLAUDE.md`.

## Order

1. Save this plan unchanged as `doc/plans/2026-12-29-conversation-only-logs.md` (rule in `AGENTS.md`).
2. Write the new tests and see them fail.
3. Change the scripts, adapt the old tests.
4. Update the documentation.

No commit; that is up to the user.

## Verification

- Whole test suite, with the test modules running in parallel. Baseline: 227 tests, OK, 11 skipped (probably because `copier` is not installed).
- `--dry-run` for Claude Code and Codex on this repo, before and after. Compare only sizes and counts, never print the conversation:
  - No `🔧` or `💭` blocks; the conversation shrinks to roughly 40 KB for Claude Code.
  - Same number of prompts, decisions and tool calls, same tokens for the same transcript state (the running session keeps growing, so compare on a copy).
- `check_formats.py` reports the same as before.
- By the user: run `/ai-commit` once and skim the log, and `$ai-commit` in Codex if convenient.
