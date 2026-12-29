---
title: "Test documentation skills"
date: "2026-12-29T14:56:53+01:00"
started: "2026-12-29T14:51:52+01:00"
sessions: ["01a2c20f-d229-7ba2-89b1-55b613a1c398"]
clients: ["codex"]
notes: []
models: ["gpt-6.3-astra"]
codex_version: "0.180.0-alpha.5.1"
effort: "high"
human_edits: "none"
human_edits_measured: "0 lines changed in 0 of 5 files AI edited"
prompts: 3
decisions:
  answers: 0
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 23
subagent_api_calls: 0
tool_calls: 23
tokens:
  input: 36153
  output: 7207
  cache_write: 0
  cache_read: 791973
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 0.8943
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Test documentation skills

| | |
|---|---|
| Session(s) | `01a2c20f-d229-7ba2-89b1-55b613a1c398` |
| Time | 2026-12-29 14:51 – 2026-12-29 14:56 |
| Model(s) | gpt-6.3-astra |
| Codex | 0.180.0-alpha.5.1 |
| Effort | high |
| Prompts | 3 |
| Other user decisions | none recorded |
| Human edits | none (measured: 0 lines changed in 0 of 5 files AI edited) |
| API calls | 23 (+ 0 by subagents) |
| Tool calls | exec × 20, apply_patch × 3 |
| **Estimated cost** | **$0.89** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 7,207 | $0.29 |
| Input (uncached) | 36,153 | $0.29 |
| Cache writes | 0 | $0.00 |
| Cache reads | 791,973 | $0.32 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 14:51

We don't have any tests for the `doc-gardening` and the `document-codebase` skill, it seems.

Before you create a plan, let's answer this question first: Can this be done with acceptable effort? I.e. effort shouldn't be higher than for `ai-commit` tests.

### 🤖 Codex · 14:51

I’ll check what the two skills do, what the existing tests already cover, and how much of the `ai-commit` test setup they could reuse. I’ll keep this to a feasibility assessment.

I’m using the `doc-gardening` and `document-codebase` skill instructions as specifications to see which behaviors a test could verify.

**Yes, with considerably less effort than `ai-commit`, provided we aim for the same level of testing.**

Both skills consist of a single Markdown file without executable code. That makes testing simpler, but also limits what we can verify automatically.

### What we already test

- [test_layout.py](tests/test_layout.py) checks front matter, symlinks, documentation, Copier configuration and references to ignored folders.
- [test_copier.py](tests/test_copier.py) checks installation and updates, including some cases specific to `doc-gardening`.

Neither skill has dedicated tests.

### What we could reasonably add

| Test | Effort |
|---|---|
| Consistency between skill instructions and documentation | Low |
| Required safeguards, such as approval before editing, no code changes and no commits | Low |
| Skill-specific requirements, such as evidence for findings or recording open questions | Low |
| Actual AI behavior against example projects | High |

The last category requires running an AI client, handling interactive conversations and evaluating nondeterministic results. I would leave that out. Even `ai-commit` [explicitly leaves AI behavior to manual testing](doc/skills/ai-commit/README.md#tests).

### My recommendation

Use the existing `unittest` infrastructure and follow the precedent of [ai-commit/test_skill.py](tests/skills/ai-commit/test_skill.py), which is just 56 lines.

I'd estimate **100–200 lines of tests combined**, compared with roughly 2,000 lines for `ai-commit`. No additional dependencies or AI usage required.

The main concern is maintenance. Tests that match arbitrary prose become brittle whenever someone improves the wording. I'd restrict them to important, stable requirements whose accidental removal would constitute a regression.

That would give us useful protection at a fraction of the effort.

### 🧑 User · 14:53

Sounds reasonable, draft a plan.

### 🤖 Codex · 14:53

I’ll check the exact wording in both skills and their READMEs so the plan can distinguish stable requirements from prose that should stay easy to edit.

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

<proposed_plan>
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
</proposed_plan>

### 🧑 User · 14:53

Please implement the plan.

### 🤖 Codex · 14:54

I’ll save the approved plan unchanged first, then add the two test suites and verify that they catch representative regressions.

The approved plan is saved. The baseline suite passed with 241 tests and 11 skips. I’ll keep the new checks focused on the instructions and README examples, including whether approval comes before edits.

All 19 new tests passed, and the full suite had the same 11 skips as the baseline. I’ll loosen a couple of checks that depend on the exact example wording, then verify the tests against altered copies in memory.

Implemented the approved plan with **19 new tests across 124 lines of Python**.

- [doc-gardening](tests/skills/doc-gardening/test_skill.py) — 9 tests
- [document-codebase](tests/skills/document-codebase/test_skill.py) — 10 tests

**Verification**
- All 19 new tests passed.
- Full suite passed with 249 successful tests and 11 existing skips.
- All 12 simulated regressions were detected.
- Both suites tolerated whitespace reflow.

No new dependencies or changes to the distributed skills. Actual AI behavior remains subject to manual verification, as planned.
