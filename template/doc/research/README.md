# Research

A place for everything worth keeping that isn't documentation: links, PDFs, images, fonts, inspiration, notes and loose thoughts.
Any format is fine, and nothing here has to be complete, correct or up to date.

## Not binding

The other documents in `doc/` describe what is true and what was decided. The files here don't. They are raw material that may influence a decision later.

**An idea becomes binding only when you write it into another document in `doc/`.** If the two disagree, that document is right.

## How AI agents treat this folder

They ignore it by default: they don't read, search or cite these files. The rule is in `AGENTS.md`.

To use a file, add it to the context yourself, e.g. with `@doc/research/fonts.md`, or name it in your prompt.
The agent then treats it as a suggestion, not as a requirement, and doesn't go on to read the rest of the folder.

The rule is an instruction, not a lock. What an agent must never see doesn't belong in the repository.

## Keep in mind

- **Don't link to these files from other documents or from `AGENTS.md`.** Agents follow links. Write down what matters there instead.
- **Check the license before you publish.** You may not be allowed to redistribute PDFs, fonts and images you collected.
