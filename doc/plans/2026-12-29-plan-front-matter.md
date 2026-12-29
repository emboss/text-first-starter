---
clients: ["codex"]
models: ["gpt-6.3-astra"]
---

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
