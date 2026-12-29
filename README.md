# text-first-starter

The files I start a [Text-First](https://textfirst.dev/) project with: an `AGENTS.md`, a place for documentation,
and a few skills for Claude Code, Codex and GitHub Copilot. Use it for a new project or add it to an existing one.

## You don't need this repo

Text-First is a way of working with AI: discuss, design and plan in plain Markdown, and keep that text next to the code.
It needs no framework, no tool and no download. **Create an `AGENTS.md`, write down how you work, and you have started.**

This repo only saves you some typing. Everything it adds to your project is a normal file that belongs to you:
change it, delete it, or never update it. Your project doesn't depend on this repo afterwards.

To learn about the idea, read [the article](https://martinbosslet.dev/en/blog/2026/text-first/)
or follow [the demo](https://github.com/emboss/text-first-demo), a small API built this way step by step.

## What you get

| Files | Purpose |
|---|---|
| [`README.md`](template/README.md) | The entry point for people |
| [`AGENTS.md`](template/AGENTS.md) | The entry point for AI agents: a few rules, and when to read which document |
| [`doc/README.md`](template/doc/README.md) | The entry point for both: setup, commands, architecture, conventions, and a list of the other documents |
| [`doc/writing-docs.md`](template/doc/writing-docs.md) | What goes where, and what to keep from each phase |
| [`doc/plans/`](template/doc/plans/README.md) | The plans you approved, e.g. in plan mode. A rule in `AGENTS.md` tells agents to save them before they start, and to ignore old ones |
| [`doc/research/`](template/doc/research/README.md) | Links, PDFs, inspiration and loose thoughts. Not binding, and ignored by agents unless you add a file to the context |
| `.agents/skills/` | The skills |
| `.claude/skills/` | Links to them, because Claude Code looks for skills there |

| Skill | What it does | Needs |
|---|---|---|
| [`ai-commit`](doc/skills/ai-commit/README.md) | Documents the AI conversation behind a commit | Python 3.9+, Git hooks. Claude Code, Codex or GitHub Copilot |
| [`document-codebase`](doc/skills/document-codebase/README.md) | Writes `AGENTS.md` and documentation for existing code, with your help | – |
| [`doc-gardening`](doc/skills/doc-gardening/README.md) | Finds documentation that no longer matches the code, and fixes what you approve | – |

The three stubs contain comments that tell you what to fill in. You can take only the starter files, only the skills, or both.

## New project

With [Copier](https://copier.readthedocs.io), here run through [uv](https://docs.astral.sh/uv/) so that you don't have to install it:

```bash
uvx copier@latest copy gh:emboss/text-first-starter my-project
cd my-project
git init
```

Copier asks what you want, copies the files and prints what is left to do. It runs no code from this repo.
It has to be version 9.19.3 or later. Keep the `@latest`: with Python 3.10, plain `uvx copier` picks an older version, which stops with an error.

**Without Copier**, copy the folder [`template/`](template/):

```bash
git clone --depth 1 https://github.com/emboss/text-first-starter /tmp/text-first-starter
mkdir my-project
cp -RP /tmp/text-first-starter/template/. my-project/
rm my-project/*_copier_conf*          # only Copier needs this file
```

Then fill in the stubs and delete what you don't need. If you use `ai-commit`, [activate its hooks](doc/skills/ai-commit/README.md#installation).

## Existing project

Start with a clean working tree, so that you can review everything with `git diff` and undo it. Then run the same command inside your project:

```bash
cd my-project
uvx copier@latest copy gh:emboss/text-first-starter .
```

Without Copier, use the commands above with `cp -RPn`, which doesn't overwrite existing files.

Your own `README.md`, `AGENTS.md`, `doc/README.md`, `doc/writing-docs.md`, `doc/plans/README.md`, `doc/research/README.md` and `.gitattributes` are kept. Copier asks before it replaces any other file.
Some things you have to combine yourself:

- **`CONTRIBUTING.md` or a `docs/` folder:** if yours already covers setup and conventions, delete these sections from `doc/README.md`
  and link to yours there.
- **`doc/README.md`:** if you already had one, make sure that it says or links to how to set up and change the code, because `AGENTS.md` sends agents there.
  [The template](template/doc/README.md) shows which sections are useful.
- **`CLAUDE.md`:** if you have one, add the line `@AGENTS.md` to it. Otherwise Claude Code reads only `CLAUDE.md`.
- **`AGENTS.md`:** if you already had one, copy two rules from [the template](template/AGENTS.md): save approved plans in `doc/plans/`,
  and ignore `doc/research/`, `doc/plans/` and `doc/ai-log/`. Without them, plans aren't saved, and agents may take collected material,
  old plans and old conversations for documentation.
- **`.claude/skills` as a link to `.agents/skills`**, as in the demo: answer no when Copier asks about links for Claude Code.
  If you copy by hand, `cp` reports an error for this folder, which you can ignore. The skills are found through your link.
- **Git hooks and `.gitattributes`:** needed by `ai-commit`, see [its installation](doc/skills/ai-commit/README.md#installation).

What an existing project usually lacks is the text itself. Let the AI describe *how* the code works,
and add the *why* yourself: it isn't in the code. The skill [`document-codebase`](doc/skills/document-codebase/README.md) guides you through this.

## Getting updates

Updates are optional. If you used Copier and committed `.copier-answers.yml`, run this on a clean working tree:

```bash
uvx copier@latest update
```

This brings your project to the latest tagged version. Read the [release notes](https://github.com/emboss/text-first-starter/releases)
for each version since your last update. Follow the commit links for any steps you have to do yourself.
Copier asks its questions again with your previous answers filled in, so this is also how you add a new skill or remove one.

| Files | What an update does |
|---|---|
| `README.md`, `AGENTS.md`, `doc/README.md`, `doc/writing-docs.md`, `doc/plans/`, `doc/research/`, `.gitattributes` | Nothing. They are yours |
| Skills, `.ai-commit/`, `.githooks/`, `doc/ai-log/README.md` | Applies the changes and keeps your own. Conflicts are marked in the file as in a Git merge |

Review the result with `git diff` and commit it.

**Without Copier**, fetch the current version of this repo and copy the folders of the skills you use again, e.g. `.agents/skills/ai-commit/`.
This replaces your own changes to them, so check `git diff` before you commit. Each skill's documentation lists the files that belong to it.

## Where other things go

The template leaves these out on purpose. Add them when you need them:

| | Claude Code | Codex | GitHub Copilot |
|---|---|---|---|
| Rules for the project | `AGENTS.md` | `AGENTS.md` | `AGENTS.md` |
| Rules for this client only | `CLAUDE.md`, starting with `@AGENTS.md` | – | `.github/copilot-instructions.md` |
| Skills | `.claude/skills/`, linked to `.agents/skills/` | `.agents/skills/` | `.agents/skills/` |
| Custom agents | `.claude/agents/` | `.codex/agents/` | `.github/agents/` |

Claude Code reads `AGENTS.md` by itself since version 2.1.277, but only if there is no `CLAUDE.md` or `CLAUDE.local.md`.

To add your own skill, create `.agents/skills/my-skill/SKILL.md` and link it for Claude Code:

```bash
ln -s ../../.agents/skills/my-skill .claude/skills/my-skill
```

On Windows, Git creates links only if `core.symlinks` is enabled. Otherwise, copy the skill folders to `.claude/skills/`.

## Working on this repo

| Path | Content |
|---|---|
| `template/` | Everything a project receives. Edit the files here |
| `.ai-commit`, `.githooks`, `.agents/skills/`, `.claude/skills/`, `doc/ai-log/README.md`, `doc/plans/README.md`, `doc/research/README.md` | Links into `template/`, because this repo uses its own skills. Skills only for this repo are normal folders in `.agents/skills/` |
| `copier.yml` | Copier's questions, and which files belong to the project |
| `doc/skills/<skill>/README.md` | Documentation of each skill |
| `tests/` | Tests of the starter itself. Those of a skill are in `tests/skills/<skill>/` |

```bash
python3 -m unittest discover -s tests                                # everything
python3 -m unittest discover -s tests/skills/ai-commit -t tests      # one skill
```

The tests need Python 3.9+ and Git. Those that create and update projects are skipped unless the command `copier` is installed.

**To add a skill,** create it in `template/.agents/skills/`, link it in `template/.claude/skills/` and in both skill folders at the root,
add it to `copier.yml`, document it in `doc/skills/<skill>/README.md` and list it above. `tests/test_layout.py` checks all of this.

**For a skill that only helps to work on this repo,** such as [`sync-transcript-formats`](.agents/skills/sync-transcript-formats/SKILL.md),
create it directly in `.agents/skills/`, link it in `.claude/skills/` and mention it in `AGENTS.md`. Projects don't receive it.

### Commit messages

Each commit subject becomes a line in the release notes. Write a short subject that makes sense on its own.
Name the skill and say what changed, e.g. `Preserve unanswered Codex questions in ai-commit logs`.
If users need to do something themselves, mention it in the subject and explain the steps in the commit body.

### Releasing

Choose a higher version in the form `vMAJOR.MINOR.PATCH`. In a full clone with tags, preview the notes with Bash and Git:

```bash
./scripts/release.sh v0.3.0 --dry-run
```

The preview works offline. It lists every non-merge commit since the highest stable version tag in the current history.
Publishing fetches the tags again, so the notes can change if your local tags were out of date.

To publish, install the [GitHub CLI](https://cli.github.com/) and sign in once with `gh auth login --web`.
The script uses your saved login. If you already set `GH_TOKEN`, it takes precedence.
Git uses your usual credentials to push the tag.

Push `main` to `emboss/text-first-starter` on `origin` and wait for the **Tests** workflow to pass.
From a clean working tree on `main`, run:

```bash
./scripts/release.sh v0.3.0
```

The script checks the remote commit and its test result, pushes an annotated tag and publishes the notes on GitHub.
**Copier sees the tag as soon as it is pushed.** If the push or publication fails, fix the error and rerun the same command
on the same commit. It reuses a matching tag, leaves drafts alone and prints the URL if the release is already published.

## License

[MIT](LICENSE)
