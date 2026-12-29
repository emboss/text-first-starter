# document-codebase

Text-First needs written context. A new project builds it up as it goes, an existing one often has little of it.
This skill helps to catch up: the AI documents **how** the code works, and you add the **why**.

## Usage

| Claude Code, GitHub Copilot | Codex |
|---|---|
| `/document-codebase` | `$document-codebase` |
| `/document-codebase the payment module` | `$document-codebase the payment module` |

Asking for it in your own words works as well. In a large project, start with one part, ideally the one you are about to work on.

## What happens

1. The AI reads the existing documentation, the code and, where something is surprising, the Git history.
   It skips `doc/research/`, `doc/plans/` and `doc/ai-log/`, unless you name a file there.
2. It asks you what the code can't answer: why something is there, which of two conventions is right, what must not be changed.
3. It proposes files: what everyone needs goes to `doc/`, and a short `AGENTS.md` tells agents when to read it. Nothing is written before you approve.
4. It writes the files. What nobody could answer is listed there under "Open questions".

Existing files are extended, not replaced. The skill changes no code and doesn't commit.

**Take your time for the questions,** and invite colleagues who have been around for longer. Their answers are the part that can't be recovered from the code.
Then review the result like code: AI will rely on every sentence.

## Files

[`.agents/skills/document-codebase/`](../../../template/.agents/skills/document-codebase/SKILL.md) and the link to it in `.claude/skills/`.
It is a single text file without scripts. Adapt it to your project as you like.

To keep the documentation up to date afterwards, use [`doc-gardening`](../doc-gardening/README.md).
