# Plans

The implementation plans you approved, saved right before the work on them started. They show what was intended, and what you agreed to.

Each plan is a Markdown file named after the date and its topic: `YYYY-MM-DD-short-description.md`, e.g. `2026-01-31-add-login.md`.

## Records, not documentation

A plan describes a change, not the current state. It stays as it was approved, even if the implementation turned out differently, and nobody has to keep it up to date.

**What should stay true belongs in another document in `doc/`:** contracts, decisions and their reasons. If the two disagree, that document is right.

## How AI agents treat this folder

- **They save each plan you approve,** e.g. in plan mode, before they change anything else. If you reject a plan, nothing is saved.
- **Otherwise they ignore the folder:** they don't read, search or cite old plans.

Both rules are in `AGENTS.md`. They are instructions, not a guarantee. If a plan is missing, ask the agent to save it.

To continue an unfinished plan, name the file in your prompt, e.g. "Implement the rest of `@doc/plans/2026-01-31-add-login.md`".
Mention what has changed since then, because the plan doesn't.

## Keep in mind

- **Don't link to plans from other documents or from `AGENTS.md`.** Agents follow links. Write down what matters there instead.
- **Read a plan before you publish it.** It is saved as it is, including names, internal addresses or secrets that came up while planning.
- **Delete plans you don't need.** Git keeps the history.
