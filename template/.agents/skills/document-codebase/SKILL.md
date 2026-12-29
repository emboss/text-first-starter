---
name: document-codebase
description: Document an existing codebase that has little or no written context. Reads the code, asks the user for the reasons behind it, and drafts AGENTS.md and a few files in doc/. Use when the user wants to introduce AGENTS.md or Text-First in an existing project, or to document existing code. Not for keeping existing documentation up to date.
---

# Document an existing codebase

The code shows *how* the project works. It doesn't show *why*, and only people know that.
Your part is to find out the how and to ask for the why. Write for a new team member; the same text is context for AI.

**Never invent a reason.** A plausible guess that looks like a fact is worse than a gap, because everyone after you will believe it.

## 1. Agree on the scope

If the user named a part of the project or a topic, stick to it. Otherwise look at the structure first.
In a small project, cover everything. In a large one, suggest `AGENTS.md` plus the one part that matters most for the upcoming work, and let the user decide.

## 2. Find out how it works

- Read existing documentation first: `README.md`, `AGENTS.md`, `CLAUDE.md`, `doc/` or `docs/`, contribution guides, decision records. Check it against the code; it may be outdated.
  Skip the files in `doc/research/`, `doc/plans/` and `doc/ai-log/`, except each folder's `README.md`: they are collected material, past plans and past conversations, not documentation. Use one only if the user names it.
- Read build files, configuration, CI and entry points, then the main modules and some tests. Follow one or two typical requests or tasks through the code.
- Note the conventions the code follows consistently, and where it contradicts itself.
- Look at the Git history of anything surprising. Commit messages sometimes state the reason.

Don't change any code. Never copy passwords, tokens or personal data into the documentation.

## 3. Ask for the why

Collect what the code can't answer and ask the user, most important first, a handful of questions at a time. Good candidates:

- parts that look unnecessary, unusual or duplicated
- technology choices with obvious alternatives
- contradicting conventions: which one is right for new code?
- things that must not be changed, and what broke in the past
- what the project is for, and what matters most in it

Say what you saw and where, e.g. "`OrderService` writes to the database and to a message queue, but nothing reads the queue. Why is it there?"
If the user doesn't know, that is a useful answer: record it as an open question.

## 4. Propose the files

Before writing anything, list each file, whether it is new or extended, and what it will contain. Then wait for approval.

- **`doc/`**: what people and AI both need. Start with `doc/README.md`: setup, commands, architecture, conventions, testing, and a list of the other documents.
  Add further files only where they help with real work, e.g. the API or the data model, with Mermaid diagrams.
  If the project already has a place for this, such as `docs/` or `CONTRIBUTING.md`, use that instead.
- **`AGENTS.md`**: the entry point for AI agents, loaded with every task, so keep it short. It contains only:
  - rules people don't need, e.g. what requires permission, checks before finishing, generated code, commands that hang
  - pointers that say when to read a document, e.g. "Before you add or change an endpoint: `doc/api-endpoints.md`"
  - if `doc/plans/` exists: the rule to save every approved plan there before the implementation starts.
    Follow its `README.md` for the filename and YAML front matter, including the `clients` and `models` lists.
    Require exact model IDs from the planning session metadata, including versions and variants.
    Use `"unknown"` if only the family is known. Keep the approved plan complete and unchanged after the front matter.
  - if `doc/research/`, `doc/plans/` or `doc/ai-log/` exists: the rule to ignore the files in it unless the user adds one to the context, and that they are not binding
- **`README.md`**: the entry point for people. Propose changes only if it is missing something essential or repeats what is now in `doc/`.

Write everything down once and link to it. If `doc/writing-docs.md` exists, follow it, and if files have comments to fill in, use them.
Extend existing files instead of replacing them, and keep what people wrote. Don't describe what is obvious from the code.

If there is a `CLAUDE.md`, Claude Code doesn't read `AGENTS.md` by itself. Propose to add the line `@AGENTS.md` to it, and to move what isn't specific to Claude Code to `AGENTS.md` or `doc/`.

## 5. Write what was approved

- Reasons come from the user, a commit or an existing document. Say which if it isn't obvious.
- Put everything unanswered under a heading "Open questions" in the file it concerns.
- Refer to files and names that exist. Mention commands only if you found them in the project, and say so if you haven't run them.

## 6. Report

Briefly name the files, the open questions and any contradictions you found in the code. Ask the user to review the text like code. Don't commit.
