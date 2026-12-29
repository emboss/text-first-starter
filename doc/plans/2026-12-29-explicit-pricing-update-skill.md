---
clients: [GitHub Copilot]
models: ["Copilot Fusion", "gpt-6.1-terra"]
---
# Explicit pricing-update skill

## Problem and approach

Create a repository-only skill that a user explicitly starts to refresh the ai-commit price list from authoritative provider pages. The agent follows a documented workflow rather than a new scraping or update script. It updates verifiable prices and adds relevant, verifiable new Claude Code and Codex models, and reports what it changed or could not verify. Creating the skill does not itself run it or refresh the price list.

## Todos

1. **Save the approved plan.** Before any other repository changes, save this complete plan with the required front matter in a new, non-overwriting `doc/plans/YYYY-MM-DD-explicit-pricing-update-skill.md`, using the actual implementation date and exact planning-session model IDs if available; otherwise use `unknown`.
2. **Add the repository-only skill.** Create `.agents/skills/update-ai-pricing/SKILL.md`, `.agents/skills/update-ai-pricing/agents/openai.yaml`, and the corresponding `.claude/skills/update-ai-pricing` symlink. Follow the existing `sync-transcript-formats` conventions, including `disable-model-invocation: true`, `allow_implicit_invocation: false`, explicit-invocation instructions for Claude Code, Copilot, and Codex, and no staging or committing. Keep the skill outside `template/` and Copier.
3. **Specify the update workflow.** In the skill:
   - Inspect the working-tree changes first and avoid overwriting pre-existing pricing or related test changes; ask if they conflict.
   - Read `template/.ai-commit/pricing.json`, the ai-commit cost documentation and relevant client pricing implementations. Check the linked current official provider pages and relevant official model pages, including archived official information where necessary. Never rely on memory, search snippets alone, or invented rates.
   - Verify existing entries without silently deleting historical model IDs. Discover and add models relevant to Claude Code and Codex only when official evidence establishes the exact client model ID and all pricing fields needed by the existing implementation. Report candidates that cannot be represented or verified rather than guessing or changing the estimator's semantics. Update source links when justified by official evidence.
   - Preserve the pricing schema, USD-per-million units, base versus cache pricing, fast and long-context conditions, and exact client matching rules. GitHub's block uses the USD price of an AI credit, not per-model token rates; verify and update that independently.
   - Set each fully verified provider's `as_of` to the verification date even when no rates changed; repeated runs on the same day naturally retain the same date. If any existing rate or other required information for a provider cannot be verified, keep its previous date, retain unverifiable entries, apply independently verifiable updates without guessing, and explicitly report the incomplete verification and its consequences. If a source is inaccessible, report it rather than implying success.
   - Update price-sensitive tests when actual prices change, add focused cost tests for new pricing shapes or edge cases when needed, and run the complete repository suite. Report old and new values, added models, evidence URLs, dates, unresolved items, and test results. Never stage or commit.
4. **Update documentation.** Mention the repository-only skill and explicit invocation in `AGENTS.md` and the maintenance section of `doc/skills/ai-commit/README.md`, replacing the claim that prices can only be updated by hand. Keep the distributed log guide accurate: the repository-only skill is not shipped with the starter.
5. **Add focused tests.** Extend the repository layout/skill tests to verify explicit-invocation metadata for the new skill across Claude and Codex, its link and separation from the starter, and the essential documented workflow and safety constraints where these can be tested reliably. Existing cost tests continue to validate the actual estimator; do not pretend static text checks prove that an agent correctly follows the instructions or that live prices are current.
6. **Verify.** Run the full suite using the repository's parallel test command and inspect the diff. Confirm the new skill is absent from `template/` and Copier, and no pricing file changed merely from adding the skill. Since clients must start this skill explicitly, ask the user to try it manually in the clients they use; do not invoke or imitate it ourselves.

## Considerations

- Official pages can omit retired model rates or publish conditions the current estimator cannot represent. Preserve historical information and flag unresolved cases; an `as_of` date must not falsely claim full verification.
- Relevant new models require evidence of both real client model identifiers and matching rate units/conditions. Never infer identity or price from a similar model name.
- The skill performs live external research only when explicitly invoked. Automated tests remain offline and use synthetic data.
- The existing repository-only skill layout tests enforce the symlink, front matter, AGENTS mention, and exclusion from starter content.
