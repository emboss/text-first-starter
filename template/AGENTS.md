# AGENTS.md

<!--
The entry point for AI agents. They load this file with every task, so keep it short.
It holds only what agents need and people don't, plus pointers to the rest:
- What both need, such as setup, commands and conventions, goes to `doc/`.
- The introduction for people is `README.md`. Don't repeat it here.
Delete the comments when you are done.
-->

## Read when needed

- Before your first change to the code: [doc/development.md](doc/development.md)
- Before you add or restructure documentation: [doc/README.md](doc/README.md)

<!--
Add your own pointers. Say when to read a document, and what it decides:
- Before you add or change an endpoint: `doc/api-endpoints.md`. It is the contract, the code follows it.
- When you touch the database schema: `doc/data-model.md`
-->

## Rules

- When you change behavior, update the documents that describe it in the same change.

<!--
Rules only an agent needs, for example:
- Permission: "Ask before database migrations and new dependencies. Never change `deploy/`."
- Checks: "Run `make test-fast` while you work and `make check` before you say you are done."
- Generated code: "Don't edit `src/gen/`. Change `schema/` and run `make gen`."
- Commands that hang: "Run tests with `CI=1`, otherwise watch mode never exits."
- Outdated knowledge: "We use version 4 of the framework. Read `doc/framework-4.md` before you write tests."
- Marking its own work: "Name the model in the commit message."
-->
