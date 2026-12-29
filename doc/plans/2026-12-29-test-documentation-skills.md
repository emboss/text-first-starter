# Add tests for `doc-gardening` and `document-codebase`

## Summary

Add lightweight, deterministic tests for both skills, following the precedent of `ai-commit`'s `test_skill.py`. Protect important instructions against accidental removal and check consistency with the documented behavior.

Keep the combined effort well below that of the `ai-commit` tests, targeting roughly 100–200 lines of Python.

## Implementation

Create two test packages, each containing an empty `__init__.py` and a `test_skill.py`:

- `tests/skills/doc-gardening/`
- `tests/skills/document-codebase/`

Use Python 3.9-compatible `unittest` and the standard library only. Read the actual skill files from `template/` and their corresponding documentation.

### Shared requirements

Check that both skills:

- Require user approval before changing files.
- Prohibit code changes and commits.
- Preserve the exceptions for explicitly named files and the README files in otherwise ignored folders.
- Document the correct invocation for each supported client.

Leave existing coverage of front matter, links, installation and ignored folder names in `test_layout.py` and `test_copier.py`.

### `doc-gardening`

Check that the instructions:

- Define all four finding categories documented in the README.
- Require numbered findings with location, problem, evidence and proposal.
- Require asking the user when code and documentation disagree.
- Restrict changes to approved findings.
- Require reporting links into ignored folders.
- Require updating references after deleting or renaming files.

### `document-codebase`

Check that the instructions:

- Prohibit inventing reasons and copying sensitive information.
- Require asking the user about missing rationale.
- Require proposing files and waiting for approval before writing.
- Preserve existing documentation and accommodate existing documentation locations.
- Require recording unanswered questions under `Open questions`, consistently with the README.
- Include the conditional rules for saving approved plans, ignoring historical material and integrating an existing `CLAUDE.md`.

## Test design

- Use focused assertions on stable requirements, recognizable terms and structured elements.
- Normalize whitespace where appropriate so that reflowing paragraphs does not break tests.
- Check ordering where it matters, particularly approval before writing.
- Avoid full-text snapshots, exact paragraph comparisons and complex natural-language parsing.
- Give each test a descriptive name that explains the requirement it protects.
- Keep the two suites independent and avoid introducing a shared testing framework.

## Verification

Run each new suite independently and then the complete test suite using the repository's existing discovery commands.

Verify that representative regressions, such as removing an approval requirement, a finding category or the open-questions instruction, cause the corresponding tests to fail. Perform these checks against temporary copies or in-memory text.

All existing tests must continue to pass. Copier-dependent tests may be skipped when Copier is unavailable.

## Scope and assumptions

- Actual AI behavior and documentation quality remain subject to manual verification, consistent with `ai-commit`.
- No AI client, API access, additional dependencies or external services are required.
- No changes to the distributed skills, starter files, Copier configuration or changelog are expected.
- Tests protect the presence of important instructions. They cannot establish that an AI client will follow them or detect every semantic change to the prose.
