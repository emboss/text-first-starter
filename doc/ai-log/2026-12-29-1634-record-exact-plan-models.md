---
title: "Record exact plan models"
date: "2026-12-29T16:34:01+01:00"
started: "2026-12-29T16:26:43+01:00"
sessions: ["01a2c266-dd6c-7c31-99e0-25dfed542fe4"]
clients: ["codex"]
notes: []
models: ["gpt-6.3-astra"]
codex_version: "0.180.0-alpha.5.1"
effort: "high"
human_edits: "unspecified"
human_edits_measured: "no staged file to compare with AI edits"
prompts: 3
decisions:
  answers: 1
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 42
subagent_api_calls: 0
tool_calls: 43
tokens:
  input: 47606
  output: 8864
  cache_write: 0
  cache_read: 1654715
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 1.3973
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Record exact plan models

| | |
|---|---|
| Session(s) | `01a2c266-dd6c-7c31-99e0-25dfed542fe4` |
| Time | 2026-12-29 16:26 – 2026-12-29 16:34 |
| Model(s) | gpt-6.3-astra |
| Codex | 0.180.0-alpha.5.1 |
| Effort | high |
| Prompts | 3 |
| Other user decisions | answers: 1 |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 42 (+ 0 by subagents) |
| Tool calls | exec × 35, apply_patch × 5, sleep × 2, request_user_input_async × 1 |
| **Estimated cost** | **$1.40** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 8,864 | $0.35 |
| Input (uncached) | 47,606 | $0.38 |
| Cache writes | 0 | $0.00 |
| Cache reads | 1,654,715 | $0.66 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 16:26

- The plan persisted in `doc/plans` should contain YAML frontmatter that lists the client(s) and model(s) as the minimum information.&#x20;
- Propose further frontmatter fields that could be of interest
- This should be reflected in the template's AGENTS.md and in this project's AGENTS.md

### 🤖 Codex · 16:26

I’ll check both `AGENTS.md` files and the repository’s documentation for existing metadata conventions, then propose a frontmatter format and a plan for applying it.

Which fields should the starter include beyond the required `clients` and `models` lists? I’d keep the default small because each plan already has a dated filename and a heading.
- Require only `clients` and `models`. Suggest optional fields in the plans README.
- Also require `approved_on` so the approval date travels with the plan.
- Also require `approved_on` and `title` for indexing plans without parsing Markdown.

How should a plan record multiple clients and models?
- Use two independent lists, matching the existing AI logs.
- Also record which models each client used when the pairings are known.

The two plan-saving rules already match, and a test checks that they stay identical. The AI logs also use `clients` and `models` lists. I’ll reuse that convention and keep plan saving independent of `ai-commit`.

### 🧑 User · 16:28 · answered Codex's question

**Which fields should the starter include beyond the required `clients` and `models` lists? I’d keep the default small because each plan already has a dated filename and a heading.**

- Options: Require only `clients` and `models`. Suggest optional fields in the plans README. · Also require `approved_on` so the approval date travels with the plan. · Also require `approved_on` and `title` for indexing plans without parsing Markdown.
- Answer: **Require only `clients` and `models`. Suggest optional fields in the plans README.**

**How should a plan record multiple clients and models?**

- Options: Use two independent lists, matching the existing AI logs. · Also record which models each client used when the pairings are known.
- Answer: **Use two independent lists, matching the existing AI logs.**

### 🤖 Codex · 16:28

# YAML front matter for approved plans

## Summary

Every newly saved plan in `doc/plans/` will begin with YAML front matter containing two required fields, `clients` and `models`, following the convention already used by `ai-commit`.

```yaml
---
clients: ["claude", "codex"]
models: ["claude-opus-5-6", "gpt-5.3-codex"]
---
```

The complete, unchanged text of the approved plan follows the front matter.

## Required changes

- Update the identical plan-saving rules in `AGENTS.md` and `template/AGENTS.md`. Require both fields as independent, deduplicated lists, even for a single client or model. Include everyone who contributed to the plan, using known identifiers and `"unknown"` where necessary. Never guess.
- Update `template/doc/plans/README.md` with the format, an example and the optional fields below. The repository already shares this file through a symlink.
- Update the `document-codebase` skill so that newly drafted `AGENTS.md` files also follow the plan format described in the plans README.
- Add an Unreleased entry to `CHANGELOG.md` explaining that existing projects must copy the updated rule and plans README manually because Copier preserves these files.

## Suggested optional fields

Document these in the plans README as suggestions that projects can adopt individually.

| Field | Example | Purpose |
|---|---|---|
| `title` | `"Add passwordless login"` | Index plans without parsing Markdown |
| `approved_on` | `"2026-12-29"` | Preserve the approval date independently of the filename |
| `effort` | `"high"` | Record the reasoning effort used during planning |
| `base_commit` | `"a1b2c3d"` | Identify the repository state the plan was based on |
| `issues` | `["#42", "#57"]` | Connect plans to requirements or bug reports |
| `tags` | `["auth", "security"]` | Group and filter related plans |

Keep changing information such as implementation status out of the front matter. Approved plans remain historical records.

## Tests and compatibility

- Extend the existing layout test to verify that both `AGENTS.md` files retain identical rules requiring YAML front matter and both fields.
- Check that the plans README contains a matching example.
- Run the full test suite.
- Leave existing plans untouched. Apply the new format to this plan itself when approved and saved.
- Preserve the existing filename convention, save-before-implementation rule and protection against overwriting plans. Introduce no dependencies, scripts or changes to `ai-commit`.

<proposed_plan>
# YAML front matter for approved plans

## Summary

Every newly saved plan in `doc/plans/` will begin with YAML front matter containing two required fields, `clients` and `models`, following the convention already used by `ai-commit`.

```yaml
---
clients: ["claude", "codex"]
models: ["claude-opus-5-6", "gpt-5.3-codex"]
---
```

The complete, unchanged text of the approved plan follows the front matter.

## Required changes

- Update the identical plan-saving rules in `AGENTS.md` and `template/AGENTS.md`. Require both fields as independent, deduplicated lists, even for a single client or model. Include everyone who contributed to the plan, using known identifiers and `"unknown"` where necessary. Never guess.
- Update `template/doc/plans/README.md` with the format, an example and the optional fields below. The repository already shares this file through a symlink.
- Update the `document-codebase` skill so that newly drafted `AGENTS.md` files also follow the plan format described in the plans README.
- Add an Unreleased entry to `CHANGELOG.md` explaining that existing projects must copy the updated rule and plans README manually because Copier preserves these files.

## Suggested optional fields

Document these in the plans README as suggestions that projects can adopt individually.

| Field | Example | Purpose |
|---|---|---|
| `title` | `"Add passwordless login"` | Index plans without parsing Markdown |
| `approved_on` | `"2026-12-29"` | Preserve the approval date independently of the filename |
| `effort` | `"high"` | Record the reasoning effort used during planning |
| `base_commit` | `"a1b2c3d"` | Identify the repository state the plan was based on |
| `issues` | `["#42", "#57"]` | Connect plans to requirements or bug reports |
| `tags` | `["auth", "security"]` | Group and filter related plans |

Keep changing information such as implementation status out of the front matter. Approved plans remain historical records.

## Tests and compatibility

- Extend the existing layout test to verify that both `AGENTS.md` files retain identical rules requiring YAML front matter and both fields.
- Check that the plans README contains a matching example.
- Run the full test suite.
- Leave existing plans untouched. Apply the new format to this plan itself when approved and saved.
- Preserve the existing filename convention, save-before-implementation rule and protection against overwriting plans. Introduce no dependencies, scripts or changes to `ai-commit`.
</proposed_plan>

### 🧑 User · 16:28

Please implement the plan.

### 🤖 Codex · 16:28

I’ll save the approved plan with its new front matter first, then update the instructions, documentation, and tests.

The new tests caught the missing front matter in both instruction files and the plans README. I also found a cached copy of Copier, so I can run the project creation and update tests alongside the rest of the suite.

The full suite passed with the project’s default Python 3.10, with one Git-dependent skip. The cached Copier environment also put Python 3.14 first on the path during the initial run. I’ll check why the transcript tests failed there so I can report that accurately.

Implemented the approved plan. Both `AGENTS.md` files now require YAML front matter with independent `clients` and `models` lists.

- Documented six optional fields in the [plans README](template/doc/plans/README.md).
- Updated the `document-codebase` skill and changelog.
- Saved [this approved plan](doc/plans/2026-12-29-plan-front-matter.md) using the new format.
- Left existing plans untouched.

**Verification:** 347 tests passed, one skipped due to the installed Git version. All 54 transcript-format tests also passed under Python 3.14 outside the sandbox.

### 🧑 User · 16:33

Actually, it just says `gpt-6` in the frontmatter for the plan. That is not sufficient. I need to see that it was `gpt-6.3-astra` or similar to know the exact model, not just the family.

### 🤖 Codex · 16:33

I’ll check whether this session exposes the exact model ID and tighten the instructions so a family name alone won’t count. I’ll treat `gpt-6.3-astra` as an example unless I can verify it.

The current thread’s metadata confirms `gpt-6.3-astra`. I used the family name without checking that record. I’ll correct the saved plan’s header, leave its approved text unchanged, and require agents to check the planning session for the full model ID.

Verified the exact model ID against the session metadata and corrected the [saved plan](doc/plans/2026-12-29-plan-front-matter.md).

```yaml
---
clients: ["codex"]
models: ["gpt-6.3-astra"]
---
```

Both `AGENTS.md` files, the plans README and the `document-codebase` skill now require exact model IDs, including versions and variants. If only the family is known, agents must record `"unknown"`.

**Tests:** 347 passed, one skipped.
