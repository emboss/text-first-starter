# Instructions for coding agents

Read these first; they are not repeated here:

- [README.md](README.md): purpose, use for new and existing projects, updates, structure of this repo, how to run the tests
- [doc/skills/](doc/skills/): one README per skill in `template/`. Read the one of the skill you are working on.
  Skills only for this repo have just their `SKILL.md`: `sync-transcript-formats`, `update-ai-pricing`

For `ai-commit`:

- [doc/skills/ai-commit/README.md](doc/skills/ai-commit/README.md): purpose, architecture, how to extend it and its tests
- [doc/ai-log/README.md](doc/ai-log/README.md): the behavior promised to users (arguments, log format, trailers, redaction, limits)

## The starter

- **It must stay optional.** Text-First needs no tools. Everything in `template/` is plain text that works when copied by hand,
  without template syntax. Only Copier's answers file is an exception.
- **Setup runs no code.** No `_tasks` or `_migrations` in `copier.yml`. Steps for the user are printed and documented.
- **Edit the files in `template/`**, not through the links at the root. Human edits are measured by path, and the links hide it.
- **Files of the project stay untouched.** Updates never change starter files or `.gitattributes`.
  A new file belongs either to the project or to us; list it in `copier.yml` accordingly.
- **Keep starter files minimal.** What not everyone needs goes to "Where other things go" in the README, not into the template.
- **Nothing specific to this repo in `template/`:** no links to files a project doesn't have, no roadmap, no logs.
- **Say things once.** The README links to the documentation of the skills and doesn't repeat it.
- **Commit subjects become release notes.** Describe the observable change in a short, self-contained subject.
  Name the affected skill where useful. Mention any required manual action in the subject and explain the steps in the body.
- **Tests of a skill** go to `tests/skills/<skill>/`, with relative imports (`from .helpers import …`), everything else directly to `tests/`.
  Each folder needs an `__init__.py`, otherwise its tests are skipped silently.
- **Copier only sees commits and prefers the latest tag.** To try uncommitted changes, use the tests or a temporary copy.

## `ai-commit`: rules that must keep holding

- **Never commit on the user's behalf.** The export writes and stages one log file, nothing else.
- **No `Co-Authored-By` lines.** Do not add co-author trailers or similar lines to the commit message.
- **Clean before rendering.** Transcript entries go through `Cleaner.entry()` before anything is shortened.
  Truncating first can cut a secret in half so that no pattern matches it anymore. This was a real leak.
- **Never drop conversation silently.** Whatever is left out, shortened or not measurable is stated in the log, the script output or the docs.
- **Conversation only.** Tool calls, their results and thinking are left out on purpose. But plans, questions and the user's decisions
  are recorded as tool calls too, and have to stay: see `spoken()` and `decision()` of the clients.
- **Don't guess numbers.** A model without a price is named, not estimated. Human edits that can't be measured are `unspecified`.
- **Hooks must not get in the way.** They act only if the prepared log is newly added in this very commit.
  An error in a hook prints a warning and lets the commit through. The only intended refusal is a missing subject line.
- **Standard library only, Python 3.9 syntax**, in the scripts and in all tests of this repo.
- **Client details stay in `.ai-commit/clients/`.** The exporter and the hooks work through the interface described in its `__init__.py`,
  without asking which client it is. The one exception migrates state from the Claude-only version.

## `ai-commit`: easy to miss

- `.git/ai-log/state.json` contains file contents **without redaction**, because human edits are measured against the originals.
  Never print it or copy it anywhere.
- A log is marked as committed in two places: by the `post-commit` hook and again at the next export.
  The second covers commits made while the hooks were inactive. Keep both.
- Codex keeps `.git` read-only in its sandbox. The export checks for write access before it changes anything;
  new steps that change files belong after that check.
- A reader may reshape text, but must not shorten it: masking happens later.
- The `pre-commit` hook fills in the human edits by searching the log for the `human_edits` lines, the `| Human edits |` row
  and the `## Conversation` heading. Changing these in the export breaks the hook.
- Transcript entries of all clients are undocumented and differ between versions. Read fields defensively and
  keep support for older shapes.

## What belongs together

| Change | Also update |
|---|---|
| A new skill | Follow "To add a skill" in `README.md` |
| A new starter file | `_skip_if_exists` and `_exclude` in `copier.yml`, both tables in `README.md`, `test_copier.py` |
| Files that belong to a skill | `_exclude` in `copier.yml`, the skill's README |
| **For `ai-commit`:** front matter, trailers or log layout | `doc/ai-log/README.md`, the example in its README, tests. Committed logs are not migrated, so prefer adding fields to renaming them |
| Options of `check_formats.py` | "When a format changes" in its README, `SKILL.md` of `sync-transcript-formats` |
| Export options or skill arguments | `SKILL.md` (the commands of all clients), the argument table in `doc/ai-log/README.md`, the usage section in its README |
| Secret patterns | `test_redaction.py`: one case that must be masked **and** similar ordinary code that must stay unchanged |
| Prices | The provider's `as_of` in `.ai-commit/pricing.json`. Take prices from the linked page, never from memory. `test_cost.py` contains some of them |
| Thresholds for human edits | The table in `doc/ai-log/README.md` |
| An unknown entry type or changed field | Follow the steps in [`sync-transcript-formats`](.agents/skills/sync-transcript-formats/SKILL.md). Never add a type to `IGNORED` without checking that it holds no conversation |
| A new client | Follow "Adding a client" in its README. Add it to `SKILL.md` of `sync-transcript-formats` |

## Working here

- Run the whole test suite after every change. For a bug fix, first write a test that fails without the fix.
- To save time, run the test files in parallel. This covers the same tests as the command in the README and fails if one of them fails:

  ```bash
  find tests -name 'test*.py' | xargs -P 8 -I{} sh -c \
    'out=$(python3 -m unittest discover -s "$(dirname {})" -t tests -p "$(basename {})" 2>&1); code=$?; echo "{}: $out"; exit $code'
  ```

  Tests must stay independent of each other for this: no shared files, no fixed paths outside their temporary folder.
- Try the export with `--dry-run`. Without it, the script stages a log and replaces a prepared one that is not committed yet.
  To verify model IDs in Codex, check only the `models` field in the front matter of a `--current-only --dry-run` export
  for `--session "${CODEX_THREAD_ID:?Missing Codex thread ID}"`.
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
- Don't edit the logs in `doc/ai-log/` (`[0-9]*.md`); they are records.
- Real transcripts are private. Don't use them as test data or quote them in docs; build fake ones with the session classes in `tests/skills/ai-commit/helpers.py`.
  To see a format, use the masked output of `check_formats.py --sample TYPE`, never the transcript itself.
