# Changelog

Copier updates projects to the latest version listed here. Steps you have to do yourself are marked with **To do**.

## 0.1.0 – unreleased

First version as `text-first-starter`. Before, this repo contained only the skill `ai-commit`.

- Starter files: `README.md` for people, `AGENTS.md` for AI agents, `doc/development.md` for both, and `doc/README.md`, which explains what goes where
- `doc/research/`: a place for links, PDFs, inspiration and loose thoughts that are not binding. A rule in `AGENTS.md` tells agents to ignore it,
  and the logs in `doc/ai-log/`, unless you add a file to the context. `document-codebase` and `doc-gardening` skip both folders
- Copier can create projects, add the files to existing ones and update them
- `ai-commit`: one skill file for all clients instead of one each for Claude Code and Codex. In GitHub Copilot, it says that it isn't supported and stops
- New skill `document-codebase`: writes `AGENTS.md` and documentation for existing code
- New skill `doc-gardening`: finds documentation that no longer matches the code

**To do** if you copied `ai-commit` into a project before: delete `.claude/skills/ai-commit/`, then add the skill again as described in the
[README](README.md#existing-project). Logs and local state are kept.

**To do** if you already have an `AGENTS.md`: copy the rule about `doc/research/` and `doc/ai-log/` from [the template](template/AGENTS.md).
