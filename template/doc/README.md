# Documentation

This folder holds the text that leads to the code: discussions, designs and plans, as plain Markdown.
It is documentation for people and context for AI at the same time.

A feature typically goes through six phases, and most of them leave something behind:

| Phase | What to keep | Example |
|---|---|---|
| 1. Discuss | The conversation, or a summary: requirements, alternatives, open questions | `api-discussion.md` |
| 2. Design | The decisions: contracts, models, Mermaid diagrams | `api-endpoints.md` |
| 3. Plan | The implementation plan, reviewed before any code is written | `implementation-plan.md` |
| 4. Implement | Code, and updates to the documents above | |
| 5. Test | Tests. They show how the code is meant to behave | |
| 6. Refactor | Cleaner code, and documents without outdated parts | |

None of this is mandatory. Skip phases and files a task doesn't need, and name files as you like.

- **Fix the plan, not only the code.** If the implementation has to deviate, update the document as well.
- **List what everyone must read** under "Required Reading" in `AGENTS.md`.
- **Delete what is no longer true.** AI takes outdated text at face value. Git keeps the history.

The idea behind it: [Text-First: If It Can Be Text, It Should Be Text](https://martinbosslet.dev/en/blog/2026/text-first/)
