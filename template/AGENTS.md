# AGENTS.md

<!--
The entry point for AI agents. They load this file with every task, so keep it short.
It holds only what agents need and people don't, plus pointers to the rest:
- What both need, such as setup, commands and conventions, goes to `doc/`.
- The introduction for people is `README.md`. Don't repeat it here.
Delete the comments when you are done.
-->

## Read when needed

- Before your first change to the code: [doc/README.md](doc/README.md)
- Before you add or restructure documentation: [doc/writing-docs.md](doc/writing-docs.md)

<!--
Add your own pointers. Say when to read a document, and what it decides:
- Before you add or change an endpoint: `doc/api-endpoints.md`. It is the contract, the code follows it.
- When you touch the database schema: `doc/data-model.md`
-->

## Rules

- When you change behavior, update the documents that describe it in the same change.
- Base tests on the intended behavior, as described in `doc/` or agreed with the user, not on the code you just wrote.
  If a test fails, find out which side is wrong before you change either. If the intended behavior is unclear, ask.
- When the user approves a plan, e.g. in plan mode, save it before you change anything else.
  Use `doc/plans/YYYY-MM-DD-short-description.md` with today's date and a description in kebab case.
  Skip this if the plan is already a file in that folder. Never overwrite another plan.
  Start with YAML front matter between `---` lines. Use two independent lists, `clients` and `models`, even for one entry.
  Include all clients and models that helped create the plan, without duplicates.
  Check the planning session metadata for exact model IDs. Keep the full version and variant, e.g. `gpt-6.3-astra`.
  Use `"unknown"` if an identifier is missing or you only know the model family.
  Follow the front matter with the complete, unchanged plan.
- Ignore the files in `doc/research/` (collected material), `doc/plans/` (plans of past changes) and `doc/ai-log/` (past AI conversations),
  except each folder's `README.md`: don't read, search or cite them unless the user adds a specific file to the context or names it.
  Even then they are not binding and may be outdated or wrong. The other documents take precedence.

<!--
Rules only an agent needs, for example:
- Permission: "Ask before database migrations and new dependencies. Never change `deploy/`."
- Checks: "Run `make test-fast` while you work and `make check` before you say you are done."
- Generated code: "Don't edit `src/gen/`. Change `schema/` and run `make gen`."
- Commands that hang: "Run tests with `CI=1`, otherwise watch mode never exits."
- Outdated knowledge: "We use version 4 of the framework. Read `doc/framework-4.md` before you write tests."
- Marking its own work: "Name the model in the commit message."
-->
