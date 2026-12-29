---
title: "Parallel tests and current docs"
date: "2026-12-29T16:08:50+01:00"
started: "2026-12-29T16:00:42+01:00"
sessions: ["5715c7b2-84df-44af-8cb1-0a597e384aec"]
clients: ["claude"]
notes: ["Unknown Claude Code entries were left out: `attachment/dynamic_skill` (1×), version 2.1.358.", "Unknown Claude Code entries were left out: `attachment/auto_mode_exit` (1×), version 2.1.358.", "Unknown Claude Code entries were left out: `attachment/dynamic_skill` (1×), `system/api_error` (1×), version 2.1.358."]
models: ["claude-opus-5-6"]
claude_code_version: "2.1.358"
effort: "high"
human_edits: "none"
human_edits_measured: "0 lines changed in 0 of 1 file AI edited; 7 other files not compared"
prompts: 4
decisions:
  answers: 0
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 15
subagent_api_calls: 0
tool_calls: 16
tokens:
  input: 36
  output: 11297
  cache_write: 59544
  cache_read: 775596
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 0.8576
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Parallel tests and current docs

| | |
|---|---|
| Session(s) | `5715c7b2-84df-44af-8cb1-0a597e384aec` |
| Time | 2026-12-29 16:00 – 2026-12-29 16:08 |
| Model(s) | claude-opus-5-6 |
| Claude Code | 2.1.358 |
| Effort | high |
| Prompts | 4 |
| Other user decisions | none recorded |
| Human edits | none (measured: 0 lines changed in 0 of 1 file AI edited; 7 other files not compared) |
| API calls | 15 (+ 0 by subagents) |
| Tool calls | Bash × 12, Read × 2, Edit × 2 |
| **Estimated cost** | **$0.86** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 11,297 | $0.23 |
| Input (uncached) | 36 | $0.00 |
| Cache writes | 59,544 | $0.48 |
| Cache reads | 775,596 | $0.16 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

> Unknown Claude Code entries were left out: `attachment/dynamic_skill` (1×), version 2.1.358.

> Unknown Claude Code entries were left out: `attachment/auto_mode_exit` (1×), version 2.1.358.

> Unknown Claude Code entries were left out: `attachment/dynamic_skill` (1×), `system/api_error` (1×), version 2.1.358.

## Conversation

### 🧑 User · 16:00

<ide_opened_file>The user opened the file ./template/doc/ai-log/README.md in the IDE. This may or may not be related to the current task.</ide_opened_file>

I'm having trouble understanding when to use `/ai-commit` and not `/ai-commit current` - what does the non-current version add? And when would I be interested in that?

### 🤖 Claude · 16:00

I'll check the documented behavior and the skill itself.

The docs cover most of it. I'll confirm in the exporter what happens to sessions that `current` skips.

Plain `/ai-commit` also includes **your other Claude Code sessions in this repo**, or whatever part of them no earlier log contains. `/ai-commit current` exports only the session you run it in. For that session, both do the same thing: they export what's new since its last committed log.

If you only had one session since your last logged commit, there's no difference between the two.

**Use plain `/ai-commit` when several sessions led to the same commit**, for example:
- You planned in one session and implemented in another.
- You used `/clear` or started a new session halfway through because the context got long.
- You debugged something in a parallel session, and the fix is part of this commit.

With `current`, the log would only tell the last part of the story, and the prompts, tokens and cost would be too low.

**Use `/ai-commit current` when the other sessions don't belong to this commit**, for example:
- You're working on another feature in a parallel session.
- You asked an unrelated question in a separate session.
- It's your first export in a repo with a long history. Plain `/ai-commit` can then include all your earlier sessions there.

**Skipped sessions aren't lost.** `current` leaves them for a later commit, so the next plain `/ai-commit` picks them up. If a session should never be logged, add its ID to `.git/ai-log/ignore-sessions.txt`.

I'd use plain `/ai-commit` by default, because forgetting a relevant session is harder to notice than including an extra one. The skill lists the included sessions and should point out any that look unrelated. If one doesn't belong, run `/ai-commit current` before committing, and the new log replaces the uncommitted one.

`current` is all or nothing: it skips every other session. To include two sessions but not a third, put the third in `ignore-sessions.txt`, and remove it again if you want to log it later.

The [argument table](template/doc/ai-log/README.md#L17-L23) only explains what `current` does, not when you'd want it. Should I add a sentence or two on that to the [section on which conversation a log covers](template/doc/ai-log/README.md#L100-L109)?

### 🧑 User · 16:02

Yes, please

### 🤖 Claude · 16:04

I added a short paragraph to the [log guide](template/doc/ai-log/README.md#L108-L110) on when the default fits, when to use `current`, and when to use `ignore-sessions.txt` instead. I also added a line under "Unreleased" in the [changelog](CHANGELOG.md#L12), since projects will see the change when they update.

The full test suite passes: 334 tests ran, 11 of them skipped. Nothing is committed yet.

From now on, I'll split slow commands like the test suite into independent parts and run them at the same time, with the same coverage.

### 🧑 User · 16:05

Can you add the "split into parallel execution for tests" advice to `AGENTS.md` so we can save some time in the future?

### 🤖 Claude · 16:05

I'll measure where the time goes first, so the advice names a split that helps.

I added the advice to [AGENTS.md](AGENTS.md#L77-L84), under "Working here", with a command that runs the test files in parallel, up to 8 at a time. **The full suite now takes about 20 seconds instead of 39.**

I ran the command exactly as documented: it covers the same 334 tests and passes. In a temporary copy with a deliberately failing test, it reported the failure and exited with an error.

I also added a line saying that tests must stay independent of each other, since parallel runs rely on that. I put this only in this repo's `AGENTS.md`, not in the template, because the command is specific to these tests.

The remaining 20 seconds are almost entirely `test_commit.py`. It runs a similar set of tests for Claude, Codex and Copilot, so splitting it into one file per client could bring the total down to roughly 8 seconds. Do you want me to do that?

Nothing is committed yet.

### 🧑 User · 16:08

<ide_opened_file>The user opened the file ./AGENTS.md in the IDE. This may or may not be related to the current task.</ide_opened_file>

yes, go ahead.

### 🤖 Claude · 16:08

The shared tests are plain mixins, so they can stay in `test_commit.py`, and only the three client classes need to move. The test code itself stays unchanged.

Now the docs, and a check that exactly the same tests still run.

Done: **the full suite now runs in 8 seconds with the parallel command**, down from 20, or 39 without running in parallel.

- **New test files:** the three client classes moved out of `test_commit.py` into [test_commit_claude.py](tests/skills/ai-commit/test_commit_claude.py), [test_commit_codex.py](tests/skills/ai-commit/test_commit_codex.py) and [test_commit_copilot.py](tests/skills/ai-commit/test_commit_copilot.py).
- **What stays:** [test_commit.py](tests/skills/ai-commit/test_commit.py) keeps the tests shared by all clients, plus those for existing Git hooks. A shared test you add there still runs for every client.
- **Same tests as before:** I compared the lists before and after, and all 334 are still there. The test code itself is unchanged, and everything passes.
- **Documentation:** the [skill's README](doc/skills/ai-commit/README.md#L170-L186) lists the new files and says where the class for a new client goes. The command in `AGENTS.md` finds the new files by itself.

As before, 11 tests are skipped on this machine. Ten need the `copier` command, which isn't installed here. The other one needs Git 2.54 or later.

`test_export.py` is now the slowest file, but the next ones take almost as long, so splitting it as well would gain little.

Nothing is committed yet.
