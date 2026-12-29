# doc-gardening

Documentation goes stale while the code moves on, and AI takes outdated text at face value.
This skill compares the two and cleans up with you. It belongs to the last phase of Text-First, Refactor.

## Usage

| Claude Code, GitHub Copilot | Codex |
|---|---|
| `/doc-gardening` | `$doc-gardening` |
| `/doc-gardening doc/api-endpoints.md` | `$doc-gardening doc/api-endpoints.md` |

Asking for it in your own words works as well. A good time is after finishing a feature, before you commit or open a pull request.

## What happens

1. The AI checks `AGENTS.md`, `CLAUDE.md`, `README.md` and `doc/` against the code and against each other.
2. It lists what is outdated, contradictory, superseded or missing, with evidence and a proposal for each finding.
3. You decide, e.g. "1 to 4 and 6". Only these are changed.

If the documentation and the code disagree, either of them can be wrong. The skill asks you instead of simply adjusting the text.
It doesn't change code, doesn't commit, and leaves the logs of [`ai-commit`](../ai-commit/README.md) in `doc/ai-log/`,
the plans in `doc/plans/` and the material in `doc/research/` alone. It only reports links to them from other documents, because agents would follow these.

## Files

[`.agents/skills/doc-gardening/`](../../../template/.agents/skills/doc-gardening/SKILL.md) and the link to it in `.claude/skills/`.
It is a single text file without scripts. Adapt it to your project as you like.

If a project has hardly any documentation yet, start with [`document-codebase`](../document-codebase/README.md).
