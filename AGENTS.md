# Instructions for coding agents

Read these first; they are not repeated here:

- [README.md](README.md): purpose, architecture, file overview, how to run and extend the tests
- [doc/ai-log/README.md](doc/ai-log/README.md): the behavior promised to users (arguments, log format, trailers, redaction, limits)

## Rules that must keep holding

- **Never commit on the user's behalf.** The export writes and stages one log file, nothing else.
- **No `Co-Authored-By` lines.** Do not add co-author trailers or similar lines to the commit message.
- **Clean before rendering.** Transcript entries go through `Cleaner.entry()` before anything is shortened.
  Truncating first can cut a secret in half so that no pattern matches it anymore. This was a real leak.
- **Never drop conversation silently.** Whatever is left out, shortened or not measurable is stated in the log, the script output or the docs.
- **Don't guess numbers.** A model without a price is named, not estimated. Human edits that can't be measured are `unspecified`.
- **Hooks must not get in the way.** They act only if the prepared log is newly added in this very commit.
  An error in a hook prints a warning and lets the commit through. The only intended refusal is a missing subject line.
- **Standard library only, Python 3.9 syntax**, in the scripts and in the tests.
- **Client details stay in `.ai-commit/clients/`.** The exporter and the hooks work through the interface described in its `__init__.py`,
  without asking which client it is. The one exception migrates state from the Claude-only version.

## Easy to miss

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
| Front matter, trailers or log layout | `doc/ai-log/README.md`, the example in `README.md`, tests. Committed logs are not migrated, so prefer adding fields to renaming them |
| Script options or skill arguments | Both skill files (`.claude/skills/ai-commit/SKILL.md`, `.agents/skills/ai-commit/SKILL.md`), the argument table in `doc/ai-log/README.md`, the usage section in `README.md` |
| Secret patterns | `test_redaction.py`: one case that must be masked **and** similar ordinary code that must stay unchanged |
| Prices | The provider's `as_of` in `.ai-commit/pricing.json`. Take prices from the linked page, never from memory. `test_cost.py` contains some of them |
| Thresholds for human edits | The table in `doc/ai-log/README.md` |
| An unknown entry type or changed field | Follow "When a format changes" in `README.md`. Never add a type to `IGNORED` without checking that it holds no conversation |
| A new client | Follow "Adding a client" in `README.md` |

## Working here

- Run the whole test suite after every change. For a bug fix, first write a test that fails without the fix.
- Try the export with `--dry-run`. Without it, the script stages a log and replaces a prepared one that is not committed yet.
- Don't edit the logs in `doc/ai-log/` (`[0-9]*.md`); they are records.
- Real transcripts are private. Don't use them as test data or quote them in docs; build fake ones with `Session` in `tests/helpers.py`.
  To see a format, use the masked output of `check_formats.py --sample TYPE`, never the transcript itself.
