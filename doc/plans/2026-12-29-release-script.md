---
clients: ["codex"]
models: ["gpt-6.3-astra"]
---
# Generate GitHub releases from Git history

## Summary

Remove `CHANGELOG.md` and make Git history the single source of truth for release notes. Add a small, deterministic release script that creates an annotated Git tag and publishes a GitHub Release using the GitHub CLI through Docker.

Releasing requires no file changes, release commits, AI assistance or manually maintained release notes.

## Usage

```bash
# Preview the release notes locally
./scripts/release.sh v0.3.0 --dry-run

# Publish the release
./scripts/release.sh v0.3.0
```

The maintainer chooses the version. The script handles everything else.

The dry run works offline, requires only Git and Bash, and makes no changes. Publishing additionally requires Docker, Git push access and a `GH_TOKEN` environment variable.

## Release notes

Generate Markdown from all non-merge commits since the previous release tag, in oldest-first topological order. Include commit subjects, links to individual commits and a link to the complete comparison.

A preview using the current seven unreleased commits would look like this:

> ## Changes
>
> - Fix minor issues with Codex conversation export. ([90a7f47](https://github.com/emboss/text-first-starter/commit/90a7f47))
> - Add tests for doc-gardening and document-codebase skills. ([6dab0a3](https://github.com/emboss/text-first-starter/commit/6dab0a3))
> - Clarify why plans appear twice when using ai-commit. ([fed6d62](https://github.com/emboss/text-first-starter/commit/fed6d62))
> - Add ai-commit support for GitHub Copilot. ([3aecb56](https://github.com/emboss/text-first-starter/commit/3aecb56))
> - Run tests in parallel and explain when to use `current` ([2dfa17f](https://github.com/emboss/text-first-starter/commit/2dfa17f))
> - Show Copilot AI credits alongside USD and fix transcript handling ([476449b](https://github.com/emboss/text-first-starter/commit/476449b))
> - Record clients and exact model IDs in approved plans ([b93f663](https://github.com/emboss/text-first-starter/commit/b93f663))
>
> **Full changelog** [v0.2.0...v0.3.0](https://github.com/emboss/text-first-starter/compare/v0.2.0...v0.3.0)

- Use full commit hashes in URLs and fixed-length short hashes for display.
- Preserve subjects as written. Exclude commit bodies, AI metadata and trailers.
- Include every non-merge commit without categorization, filtering by affected files or interpreting commit prefixes.
- Generate identical Markdown for identical Git history and version arguments. Include no timestamps or environment-dependent information.

## Implementation

### Release script

Add an executable, self-contained Bash script at `scripts/release.sh`, outside `template/`. Use standard Git commands and shell utilities.

1. Validate the supplied tag against `vMAJOR.MINOR.PATCH`, with numeric components and no leading zeros.
2. Resolve `HEAD` to a full commit SHA. Reject shallow repositories.
3. Find the highest stable version tag reachable from the target commit, using numeric version ordering. Exclude the requested tag when retrying a release. Require a previous release tag, a higher requested version and at least one new non-merge commit.
4. Generate the release notes and print them. Exit here for `--dry-run`.
5. Require a clean working tree on `main`. Verify that `origin` points to `emboss/text-first-starter` and that the remote `main` points to the exact local SHA. Fetch remote tags before finalizing the release range and reject conflicting or newer versions.
6. Verify that the latest GitHub Actions `Tests` push run for that exact SHA on `main` succeeded, using [`gh run list`](https://cli.github.com/manual/gh_run_list). Stop with a useful message and run URL if tests are pending or unsuccessful.
7. Check whether a GitHub Release already exists for the requested version, including drafts.
8. Create an annotated tag with the version as its message and push only that tag.
9. Publish the release with the tag as its title and the generated Markdown supplied through standard input. Print the resulting URL.

Use the equivalent of the following [GitHub CLI command](https://cli.github.com/manual/gh_release_create) inside Docker.

```bash
gh release create "$tag" \
  --repo emboss/text-first-starter \
  --verify-tag \
  --title "$tag" \
  --notes-file -
```

Never push `main`, create commits, modify tracked files, force-push tags or overwrite existing releases.

### Docker and authentication

- Use the existing [SupportPal GitHub CLI image](https://github.com/supportpal/github-gh-cli), pinned to a verified immutable image digest during implementation. GitHub CLI currently has no official upstream container image.
- Centralize Docker invocation in a small shell function shared by all `gh` calls.
- Use `docker run --rm -i -e GH_TOKEN` and explicitly specify the repository. No checkout, home directory or credential file needs to be mounted.
- Document a repository-scoped token with [Actions read](https://docs.github.com/en/rest/actions/workflow-runs) and [Contents write](https://docs.github.com/en/rest/releases/releases) permissions. Git uses the maintainer's existing authentication for pushing tags.
- Keep the token out of command arguments and diagnostic output.

### Failure recovery

Copier can consume a pushed tag immediately, even if publishing the GitHub Release subsequently fails. Complete all preflight checks before creating the tag.

Make rerunning the same command safe.

| Existing state | Behavior |
|---|---|
| No tag or release | Create both |
| Local annotated tag at the target SHA | Reuse it and push it |
| Matching remote annotated tag without a release | Reuse it and publish the missing release |
| Matching published release | Report its URL and exit successfully |
| Conflicting tag, lightweight tag or existing draft | Stop and explain the conflict |

Never automatically delete a tag after a failure. Explain which steps succeeded and how to retry. Distinguish a missing release from authentication and network failures.

## Documentation and migration

- Delete `CHANGELOG.md`. Its historical contents remain available in Git.
- Update the root README and Copier's post-update message to link to [GitHub Releases](https://github.com/emboss/text-first-starter/releases). Link to the complete release history so projects skipping versions can review intermediate changes.
- Replace the README's existing release instructions with the two commands, prerequisites, authentication guidance and retry behavior.
- Replace the changelog maintenance rule in the root `AGENTS.md` with commit-message guidance. Document the same expectation for contributors in the README.

**Commit subjects become release notes.** Write short, self-contained subjects that describe the observable change. Name the affected skill where useful. Mention required manual action in the subject and explain the steps in the commit body.

For example, prefer `Preserve unanswered Codex questions in ai-commit logs` over `Fix minor issues with Codex conversation export`.

No mandatory Conventional Commits format, special trailers, changelog fragments or commit-message enforcement. Leave the distributed skills and hooks unchanged.

The first generated release will contain only what the existing commit subjects communicate. The current unreleased changelog's additional upgrade guidance will not be carried over or reconstructed separately.

## Tests and acceptance criteria

Add `tests/test_release.py` using Python 3.9-compatible `unittest`, temporary Git repositories, a local bare remote and a fake Docker executable. Tests require neither Docker nor network access.

Cover:

- Deterministic Markdown, commit ordering, Markdown characters, Unicode, merge commits, unrelated tags and numeric version ordering.
- Invalid versions, missing history, shallow clones, empty release ranges and version regressions.
- Dry runs without credentials, network access or repository mutations.
- Dirty working trees, incorrect branches, unpushed commits and incorrect remotes.
- Missing, pending, failed and successful GitHub Actions runs.
- Correct Docker invocation, token handling, annotated tag creation and release content.
- Partial failures, safe retries, conflicting tags and existing releases.

Update the existing Copier test to expect the GitHub Releases URL. Run the complete test suite, verify the pinned container with `gh --version`, and preview the next release against this repository without publishing anything.

Keep the existing CI workflow unchanged. Its successful test run becomes the release prerequisite.

## Deliberate limits

Keep the first version small. No automatic version calculation, prereleases, release branches, GitHub Actions publishing workflow, generated files or local release state. Git tags and GitHub Releases provide all the persistent state the script needs.
