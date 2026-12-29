# Plans

The implementation plans you approved, saved right before the work on them started. They show what was intended, and what you agreed to.

Each plan is a Markdown file named after the date and its topic: `YYYY-MM-DD-short-description.md`, e.g. `2026-01-31-add-login.md`.

## YAML front matter

Each new file starts with two required lists, followed by the approved plan in full, unchanged.

```yaml
---
clients: ["claude", "codex"]
models: ["claude-opus-5-6", "gpt-5.3-codex"]
---
```

Include all clients and models that helped create the plan, without duplicates. The order of the two lists doesn't tell you
which client used which model. Keep the brackets even for one entry, e.g. `clients: ["codex"]`.

Copy the exact model IDs from the planning session metadata, including the version and variant.
For example, shortening `gpt-6.3-astra` to `gpt-6` loses both. Use `"unknown"` if an identifier is missing
or you only know the model family.

You can add fields that help you find or understand a plan later.

| Optional field | Example | What it tells you |
|---|---|---|
| `title` | `"Add passwordless login"` | The topic, for an index of plans |
| `approved_on` | `"2026-12-29"` | When you approved the plan, even if you rename the file |
| `effort` | `"high"` | The reasoning effort used during planning |
| `base_commit` | `"a1b2c3d"` | Which revision the plan was based on |
| `issues` | `["#42", "#57"]` | Which requests or bugs the plan addresses |
| `tags` | `["auth", "security"]` | Topics to group or filter plans by |

Leave out anything that changes as you work, such as implementation status.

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
