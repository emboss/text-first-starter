---
title: "Publish github releases"
date: "2026-12-29T17:07:01+01:00"
started: "2026-12-29T16:45:03+01:00"
sessions: ["01a2c276-53de-7c31-ba70-12c203ff6e59"]
clients: ["codex"]
notes: []
models: ["gpt-6.3-astra"]
codex_version: "0.180.0-alpha.5.1"
effort: "high"
human_edits: "unspecified"
human_edits_measured: "no staged file to compare with AI edits"
prompts: 5
decisions:
  answers: 0
  plans_approved: 0
  plans_rejected: 0
  tool_calls_rejected: 0
  interruptions: 0
api_calls: 57
subagent_api_calls: 0
tool_calls: 56
tokens:
  input: 86141
  output: 22614
  cache_write: 0
  cache_read: 3529691
tokens_subagents:
  input: 0
  output: 0
  cache_write: 0
  cache_read: 0
cost_usd_estimate: 3.0056
cost_unpriced_models: []
pricing_as_of: "2026-12-28"
---

# Publish github releases

| | |
|---|---|
| Session(s) | `01a2c276-53de-7c31-ba70-12c203ff6e59` |
| Time | 2026-12-29 16:45 – 2026-12-29 17:07 |
| Model(s) | gpt-6.3-astra |
| Codex | 0.180.0-alpha.5.1 |
| Effort | high |
| Prompts | 5 |
| Other user decisions | none recorded |
| Human edits | unspecified (measured: no staged file to compare with AI edits) |
| API calls | 57 (+ 0 by subagents) |
| Tool calls | exec × 49, apply_patch × 4, wait × 3 |
| **Estimated cost** | **$3.01** |

| Tokens | Count | Estimated cost |
|---|---:|---:|
| Output | 22,614 | $0.90 |
| Input (uncached) | 86,141 | $0.69 |
| Cache writes | 0 | $0.00 |
| Cache reads | 3,529,691 | $1.41 |

<sub>Known subagents included. API list prices as of 2026-12-28; a subscription is billed differently.</sub>

## Conversation

### 🧑 User · 16:45

Not a big fan of [CHANGELOG.md](CHANGELOG.md) - it requires work / extra commits before releasing and it repeats what should already be in the Git commit log since the last tag. Help me plan a "release" feature:

- Should be deterministic if possible, i.e. just a simple script (e.g. `scripts/release.sh`
- Should be as automated as possible without adding too much complexity or effort
- Use Git commits since last tag to generate a changelog
- Use the generated changelog to create a release on GitHub. Use GitHub CLI for this, but via Docker so it will not need to be installed separately
- Propose other useful features or best practices for a release script for this repo

### 🤖 Codex · 16:45

I’ll check how this repo handles tags, updates, and release notes today, then use the recent commit history to see what a deterministic script could generate.

I found two places where a straight switch to commit subjects would lose information. The current changelog has upgrade steps for plan metadata and custom `ai-commit` clients, and Copier sends users directly to that file after an update. I’ll account for both in the transition.

I’ll keep the notes to linked subjects and put commit-writing guidance in the repo’s own README and agent instructions. I’m checking how to verify the exact `main` commit in GitHub Actions and how to retry if the tag reaches GitHub before the release is created.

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
> - Run tests in parallel and explain when to use `current`. ([2dfa17f](https://github.com/emboss/text-first-starter/commit/2dfa17f))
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

<proposed_plan>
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
> - Run tests in parallel and explain when to use `current`. ([2dfa17f](https://github.com/emboss/text-first-starter/commit/2dfa17f))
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
</proposed_plan>

### 🧑 User · 16:54

Please implement the plan.

### 🤖 Codex · 16:54

I’ll check the planning session’s model ID and save the approved plan before editing anything else. Then I’ll implement the script, test it with temporary repositories, and preview the next release without publishing.

The approved plan is saved with the exact model ID. The pinned SupportPal image lists Linux AMD64 as its only runtime platform, so I’ll document that limitation. I also found a cached Copier installation and will check whether it can run the integration tests.

The pinned container ran successfully and reported `gh` 2.108.0. I’ll have publishing fetch tags before generating the final notes, so a stale local clone can’t silently include commits from an earlier release. The dry run will stay offline.

The offline preview produced the expected seven entries and comparison link. The existing suite passed with Copier enabled. One unrelated hook test was skipped because the installed Git predates the configuration feature it tests. I’ll now exercise publishing and recovery against a temporary bare remote with a fake Docker command.

All eight release tests passed. They cover failed pushes, failed release creation, retries, and an existing release. I’ll now remove the changelog and update the README, Copier’s update message, and the repository’s commit guidance.

I found a reproducibility issue during review. A user’s Git sorting preferences could make the script choose `v0.8.0` over `v0.9.0`. I reproduced it in a failing test and will switch to reading raw tag names and comparing their version numbers directly.

Implemented [scripts/release.sh](scripts/release.sh) and removed `CHANGELOG.md`.

```bash
# Preview locally
./scripts/release.sh v0.3.0 --dry-run

# Publish
./scripts/release.sh v0.3.0
```

The script generates release notes from commit subjects, verifies GitHub Actions, creates an annotated tag and publishes through Dockerized GitHub CLI. Failed releases can be retried safely.

Updated the README, Copier update message and commit-writing guidance.

**Verification:** 358 tests passed, one unrelated Git-version-dependent test skipped. The dry run produced all seven expected commits. The pinned Docker image was verified with `gh` 2.108.0 and requires Linux AMD64 or emulation.

No commits, tags, pushes or GitHub releases were created in this repository.

### 🧑 User · 17:02

Would using the GitHub CLI directly simplify authentication? How do I "export `GH_TOKEN`" from my secret manager? I typically used `.env` files on Linux. Any recommendations?

### 🤖 Codex · 17:02

I’ll check how the script passes credentials and how GitHub CLI stores them on Linux, then compare that with your usual `.env` workflow.

**Yes. I'd reconsider the Docker requirement and use the GitHub CLI directly**, especially for a release script that only repository maintainers need.

## Option 1 — Native GitHub CLI (my recommendation)

Install `gh` once, then authenticate through your browser:

```bash
gh auth login --web
gh auth status
```

That's it. Subsequent invocations automatically use your stored credentials.

GitHub CLI uses the system credential store when available. On Linux, if no compatible credential store is available, it falls back to a plaintext file. `gh auth status` tells you where credentials are stored. [Documentation](https://cli.github.com/manual/gh_auth_login)

Since your repository uses HTTPS, you can optionally let `gh` manage Git authentication too:

```bash
gh auth setup-git
```

Your regular release workflow would simply be:

```bash
./scripts/release.sh v0.3.0
```

No environment variables, manually managed tokens, Docker image or container maintenance.

## Option 2 — Keep Docker and use a `.env` file

Perfectly reasonable for a personal Linux machine, provided you protect the file appropriately.

Create a file **outside the repository**:

```bash
mkdir -p ~/.config/text-first-starter
touch ~/.config/text-first-starter/release.env
chmod 600 ~/.config/text-first-starter/release.env
```

Put your [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) inside:

```bash
GH_TOKEN=[REDACTED]
```

Grant access only to this repository, with Actions read and Contents write permissions.

Then run:

```bash
(
  source ~/.config/text-first-starter/release.env
  export GH_TOKEN
  ./scripts/release.sh v0.3.0
)
```

The parentheses create a subshell, so the token disappears from your environment afterwards. Only source files you trust, since Bash executes their contents.

The downside is that you're storing a plaintext credential and managing its expiration yourself.

## Option 3 — Use the Linux keyring

If you use GNOME or another desktop supporting Secret Service, `secret-tool` is a convenient alternative to `.env` files.

Store the token once:

```bash
secret-tool store --label="Text-First releases" \
  service github project text-first-starter
```

Then retrieve it when releasing:

```bash
GH_TOKEN="[REDACTED]" \
  ./scripts/release.sh v0.3.0
```

This is what I meant by exporting a token from a secret manager.

## Comparison

| | Native `gh` | Docker + `.env` | Docker + keyring |
|---|---|---|---|
| One-time setup | Easy | Easy | Moderate |
| Authentication | Browser | Manual token | Manual token |
| Credential storage | System keyring when available | Plaintext | System keyring |
| Repository-scoped token | Optional | Yes | Yes |
| Token rotation | Managed by `gh` where supported | Manual | Manual |
| Script complexity | Lowest | Higher | Higher |
| Docker dependency | No | Yes | Yes |

## What I'd change in this repo

I'd switch to native `gh` exclusively.

- Remove the Docker wrapper and pinned image digest.
- Replace the mandatory `GH_TOKEN` check with `gh auth status`.
- Keep support for `GH_TOKEN` automatically, since [GitHub CLI already honors it](https://cli.github.com/manual/gh_help_environment).
- Replace the fake Docker executable in the tests with a fake `gh` executable.
- Simplify the release instructions accordingly.

The biggest argument for Docker was avoiding another installation. But `gh` is a useful general-purpose developer tool, and releasing is a maintainer-only operation. Nobody using the starter would inherit this dependency.

I haven't changed anything yet.

### 🧑 User · 17:04

OK, let's do the native `gh` exclusively.

### 🤖 Codex · 17:04

I’ll switch publishing to native `gh`, keep the dry run independent of it, and update the tests and README. I’ll also check what’s available locally for verification.

The script now uses native `gh`, and the tests pass for saved logins, optional `GH_TOKEN`, and missing credentials. There’s no `gh` on this machine’s PATH. I’ll check the command flags with a temporary copy of the official CLI, leaving your system and login settings alone.

### 🧑 User · 17:06

I installed it in the meantime, check again?

### 🤖 Codex · 17:06

I’ll check the installed `gh` now and verify the flags the script uses. I’ll leave your credentials and releases untouched.

Confirmed — `/usr/bin/gh` is installed, version **2.108.0**, and supports all required flags.

The release script now uses native `gh` exclusively. Docker and mandatory `GH_TOKEN` configuration are gone.

Sign in once if you haven't already:

```bash
gh auth login --web
```

Then release as planned:

```bash
./scripts/release.sh v0.3.0 --dry-run
./scripts/release.sh v0.3.0
```

All 360 applicable tests passed, with one unrelated skip. The dry run succeeded. No release was published.
