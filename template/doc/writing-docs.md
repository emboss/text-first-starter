# Writing documentation

The folder `doc/` holds what people and AI both need to know: how to work on the code, and the discussions, designs and plans that led to it.
Everything is plain Markdown, except for material collected in `doc/research/`.

## What goes where

| File | Who reads it, and when | What belongs there |
|---|---|---|
| `README.md` | People, when they discover the project | What it is, who it is for, how to try it. Screenshots, license, contact |
| `AGENTS.md` | AI agents, automatically with every task | Only what agents need: permissions, checks before finishing, generated code, commands that hang, knowledge newer than their training. And pointers to `doc/` |
| `doc/README.md` | Both, before they change the code | Where to start: setup, commands, architecture, conventions, testing. And a list of the other documents |
| Other files in `doc/` | Both, when a task needs it | Everything else: contracts, designs, decisions |
| `doc/plans/` | People. AI only if you add a file to the context | The implementation plans you approved, saved by the AI before it starts. Records, not binding |
| `doc/research/` | People. AI only if you add a file to the context | Links, PDFs, images, inspiration, loose thoughts. Not binding |
| `doc/ai-log/`, if you use `ai-commit` | People. AI only if you add a file to the context | The AI conversations behind the commits. Records, not binding |

**Not sure? Ask whether a new colleague would need it too.** If so, it belongs in `doc/`.

**Write everything down once.** `README.md` and `AGENTS.md` link to `doc/` instead of repeating it. Two copies soon contradict each other.

**Keep `doc/` binding.** Agents rely on what it says, so material and ideas nobody has decided on belong in `doc/research/`.
`AGENTS.md` tells agents to ignore that folder, `doc/plans/` and `doc/ai-log/`. Don't link to files in them from other documents, because agents follow links.

## Pointers: say when to read a document

Agents don't open a document just because it exists, and reading all of them would waste context.
So list the important ones in `AGENTS.md`, each with the moment it is needed:

| | Pointer |
|---|---|
| Too vague | See `doc/` for details. |
| No trigger | API: `doc/api-endpoints.md` |
| Good | Before you add or change an endpoint: `doc/api-endpoints.md`. It is the contract, the code follows it. |

- **Start with the situation:** "Before you …", "When you …", "If … fails".
- **Say what the document decides** if it isn't obvious, e.g. that it takes precedence over the code.
- **Choose a narrow trigger.** "Always read" is only for what really matters in every task.
- **Not every document needs a pointer.** Old discussions can do without.

## What each phase leaves behind

A feature typically goes through six phases, and most of them leave a document:

| Phase | What to keep | Example |
|---|---|---|
| 1. Discuss | The conversation, or a summary: requirements, alternatives, open questions | `api-discussion.md` |
| 2. Design | The decisions: contracts, models, Mermaid diagrams | `api-endpoints.md` |
| 3. Plan | The implementation plan, reviewed before any code is written | `plans/2026-01-31-add-login.md` |
| 4. Implement | Code, and updates to the discussion and design documents | |
| 5. Test | Tests, based on the discussion and design, not on the code. They show how the code is meant to behave | |
| 6. Refactor | Cleaner code, and documents without outdated parts | |

None of this is mandatory. Skip phases and files a task doesn't need, and name files as you like. Only plans have a fixed place and a date in their name.

- **Fix the design, not only the code.** If the implementation has to deviate, update the document as well.
- **Leave plans as they were approved.** They are records. Write down what should stay true, such as a decision and its reason, in another document.
- **Delete what is no longer true.** AI takes outdated text at face value. Git keeps the history.

The idea behind it: [Text-First: If It Can Be Text, It Should Be Text](https://martinbosslet.dev/en/blog/2026/text-first/)
