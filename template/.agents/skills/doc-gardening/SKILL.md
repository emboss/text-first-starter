---
name: doc-gardening
description: Compare the project's documentation with the implementation, list what is outdated, contradictory or superseded, and fix what the user approves. Use after a feature or refactoring, or when the user asks to check, clean up or synchronize the documentation.
---

# Doc gardening

Outdated documentation is worse than none: people doubt it, but AI takes it as the truth. This skill finds such text and fixes it with the user.

## 1. Scope

If the user named files or a topic, check those. Otherwise check `AGENTS.md`, `CLAUDE.md`, `README.md` and everything in `doc/`.

**Leave `doc/ai-log/`, `doc/plans/` and `doc/research/` alone.** The logs and plans are records of past conversations and changes,
and research is collected material that doesn't have to be correct. None of it is documentation.
Don't read these files for this task, and don't use them as evidence, unless the user names a specific file.
Only the `README.md` in each folder is documentation.
If another document or `AGENTS.md` links to a file in them, list that as a finding: agents follow links and take the content as binding.

## 2. Compare

Check every statement that can be verified, and look at the code to do so. Don't rely on what seems likely.

- Files, commands, names, endpoints, fields, configuration, versions and links: do they exist, and are they as described?
- Diagrams: do they show the current structure?
- Rules in `AGENTS.md`: does the code follow them?
- Documents compared with each other: do they agree?
- Discussions, and plans outside `doc/plans/`: were they carried out, or replaced by a later decision?
- Is anything important missing, e.g. a new module or endpoint that similar ones are documented for?

## 3. List the findings

Change nothing yet. Number the findings, most harmful first, so that the user can refer to them:

| # | Where | Problem | Evidence | Proposal |
|---|---|---|---|---|
| 1 | `README.md:12` | Outdated: port `8080` | `application.properties:3` sets `9090` | Change to `9090` |

Name the kind of problem: **outdated**, **contradictory**, **superseded** or **missing**. If you aren't sure, say so.

**The documentation isn't always what's wrong.** If a contract, a design or a rule disagrees with the code, the code may be the mistake.
Show both sides and ask which one is right.

For superseded discussions, and plans outside `doc/plans/`, propose one of these: delete them, because Git keeps the history; shorten them to the decision and its reason;
or keep them with a note about what replaced them. Point out reasons that are written down nowhere else, so that they don't get lost.

If everything is up to date, say so and stop.

## 4. Fix what the user approves

- Change only the approved findings, and only the text they concern. Keep the style of the document.
- Don't change code. If the code is wrong, say what would have to change and leave it to a separate task.
- Don't invent reasons. If the why is missing, ask.
- After deleting or renaming a file, update the links to it, including the pointers in `AGENTS.md`.

## 5. Report

Briefly say what was changed, what the user decided to leave, and which mistakes in the code are still open. Don't commit.
