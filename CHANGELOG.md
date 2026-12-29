# Changelog

Copier updates projects to the latest version listed here. Steps you have to do yourself are marked with **To do**.

## Unreleased

- New plans in `doc/plans/` start with YAML front matter listing the clients and exact model IDs used during planning.
  **To do** for existing projects — copy the plan-saving rule from [the template](template/AGENTS.md) into your `AGENTS.md`
  and the front matter section from [the plans README](template/doc/plans/README.md) into your `doc/plans/README.md`.
  Copier leaves both files alone. Existing plans can stay as they are.
- `ai-commit`: short inline password assignments with letters and digits are now masked

- `ai-commit`: GitHub Copilot is supported, as agent sessions in VS Code and in Copilot CLI, but not the "Local" chat.
  Logs show GitHub's recorded AI credits alongside the USD estimate, with a new `copilot_ai_credits` field
  and `AI-Copilot-Credits` trailer. `both` now includes all supported clients.
  **To do** if you changed `.ai-commit/clients/`: `price()` now receives the provider's whole block from `pricing.json`
- `ai-commit`: Codex logs now keep public messages sent through a tool and answers recorded in text blocks.
  Rejected calls show the command or file when available. The JavaScript that ran a tool stays out of the log
- `ai-commit`: the log guide explains when to use `current` and when the default

## 0.2.0 – 2026-12-29

- `ai-commit`: the logs contain only the conversation. Tool calls, their results and thinking are left out, which makes the logs much shorter.
  The number of calls per tool is still in the summary. Logs you already committed stay as they are
- `ai-commit`: questions that were not answered, plans without a decision and the names of tool calls rejected in Codex are now part of the conversation

## 0.1.0 – 2026-12-29

First version as `text-first-starter`. Before, this repo contained only the skill `ai-commit`.

- Starter files: `README.md` for people, `AGENTS.md` for AI agents, `doc/README.md` for both, and `doc/writing-docs.md`, which explains what goes where
- `doc/research/`: a place for links, PDFs, inspiration and loose thoughts that are not binding. A rule in `AGENTS.md` tells agents to ignore it,
  and the logs in `doc/ai-log/`, unless you add a file to the context. `document-codebase` and `doc-gardening` skip both folders
- `doc/plans/`: a place for approved plans. A rule in `AGENTS.md` tells agents to save each plan there before they start with the implementation,
  as `YYYY-MM-DD-short-description.md`. Old plans are ignored in the same way as research and logs
- Copier can create projects, add the files to existing ones and update them
- `ai-commit`: one skill file for all clients instead of one each for Claude Code and Codex. In GitHub Copilot, it says that it isn't supported and stops
- `ai-commit` works together with Git hooks you already have. The [log guide](template/doc/ai-log/README.md#if-you-already-use-git-hooks) explains how,
  and the export names the hooks that are not active
- New skill `document-codebase`: writes `AGENTS.md` and documentation for existing code
- New skill `doc-gardening`: finds documentation that no longer matches the code
