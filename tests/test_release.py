"""Release against a local bare repository. A fake GitHub CLI records calls and returns canned output."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/release.sh"
REPO = "emboss/text-first-starter"
URL = f"https://github.com/{REPO}"
TAG = "v0.10.0"
RELEASE = f"{URL}/releases/tag/{TAG}"
TOKEN = "test-token-never-print"


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.work = self.home / "work"
        self.work.mkdir()
        self.calls = self.home / "gh-calls"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GH_", "GITHUB_"))}
        self.env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", REAL_GIT=shutil.which("git"),
                        PATH=str(self.home) + os.pathsep + os.environ["PATH"])
        # Keep the real origin URL for validation. Redirect only Git's network operations.
        self.executable("git", f"""
case "$1" in
    fetch|push|ls-remote) exec "$REAL_GIT" -c "url.$HOME/origin.insteadOf={URL}.git" "$@" ;;
    *) exec "$REAL_GIT" "$@" ;;
esac
""")
        self.executable("gh", """
echo "$*" >> "$HOME/gh-calls"
test "$GH_HOST" = github.com
if test -n "${EXPECT_TOKEN-}"; then test "$GH_TOKEN" = "$EXPECT_TOKEN"; fi
case "$1 $2" in
    "auth status") ;;
    "run list") echo "${RUN-completed/success https://example.org/run}" ;;
    "api --paginate") echo "${RELEASE-}" ;;
    "release create") cat > "$HOME/notes"; echo "https://github.com/emboss/text-first-starter/releases/tag/$3" ;;
    *) exit 2 ;;
esac
test "${FAIL-}" != "$1"
""")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("init", "--bare", "-q", self.home / "origin")
        self.git("remote", "add", "origin", URL + ".git")
        self.base = self.commit("First release")
        self.tag("v0.9.0")
        self.sha = self.commit("Support `current` & 日本語 [#7] 100%\n\nPrivate body\n\nAI-Model: test")
        self.git("push", "--tags", "origin", "main")

    def executable(self, name, body):
        path = self.home / name
        path.write_text("#!/bin/sh\nset -eu\n" + body, encoding="utf-8")
        path.chmod(0o755)

    def git(self, *args):
        return subprocess.run(["git", *args], env=self.env, cwd=self.work, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def tag(self, name, commit="HEAD"):
        self.git("tag", "-a", name, "-m", name, commit)

    def release(self, *args, error=None, **env):
        result = subprocess.run([SCRIPT, *args], cwd=self.work, env={**self.env, **env},
                                capture_output=True, text=True, stdin=subprocess.DEVNULL)
        output = result.stdout + result.stderr
        self.assertNotIn(TOKEN, output)
        if error is None:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(error, result.stderr)
        return result.stdout

    def test_preview_offline(self):
        self.git("remote", "remove", "origin")
        self.git("config", "core.abbrev", "12")
        self.git("config", "log.showSignature", "true")
        self.tag("v0.11.0-rc1")
        self.tag("unrelated")
        self.git("checkout", "-qb", "side")
        side = self.commit("From a branch")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "side", "-m", "Merge side")
        last = self.commit("Final change")
        before = self.git("show-ref")
        expected = (
            "## Changes\n\n"
            f"- Support `current` & 日本語 [#7] 100% ([{self.sha[:7]}]({URL}/commit/{self.sha}))\n"
            f"- From a branch ([{side[:7]}]({URL}/commit/{side}))\n"
            f"- Final change ([{last[:7]}]({URL}/commit/{last}))\n\n"
            f"**Full changelog** [v0.9.0...{TAG}]({URL}/compare/v0.9.0...{TAG})\n"
        )
        for _ in range(2):
            self.assertEqual(self.release(TAG, "--dry-run"), expected)
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.git("show-ref"), before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_versions_and_arguments(self):
        for args in ((), ("1.0.0",), ("v00.2.0",), ("v0.1.01",), ("v1.0",), ("v1.0.0-rc1",),
                     (TAG, "--force"), (TAG, "--dry-run", "extra")):
            with self.subTest(args=args):
                self.release(*args, error="Usage")
        self.tag("v0.10.0", self.base)
        self.release("v0.9.9", "--dry-run", error="newer than v0.10.0")
        self.release("v0.10.1", "--dry-run")
        self.release("v1.0.0", "--dry-run")
        self.assertFalse(self.calls.exists())

    def test_git_display_and_sort_preferences_do_not_change_the_range(self):
        self.tag("v0.8.0", self.base)
        expected = self.release(TAG, "--dry-run")
        self.git("config", "versionsort.suffix", ".9")
        self.assertEqual(self.release(TAG, "--dry-run"), expected)
        self.git("config", "column.ui", "always")
        self.assertEqual(self.release(TAG, "--dry-run"), expected)

    def test_history(self):
        self.git("tag", "-d", "v0.9.0")
        self.release(TAG, "--dry-run", error="No previous")
        self.tag("v0.9.0")
        self.release(TAG, "--dry-run", error="No new")
        self.git("clone", "--depth=1", "-b", "main", self.work.as_uri(), self.home / "shallow")
        self.work = self.home / "shallow"
        self.release(TAG, "--dry-run", error="full history")

    def test_missing_cli_only_prevents_publishing(self):
        tools = self.home / "tools"
        tools.mkdir()
        for name in ("bash", "git"):
            (tools / name).symlink_to(shutil.which(name))
        self.release(TAG, "--dry-run", PATH=str(tools))
        self.release(TAG, PATH=str(tools), error="Install GitHub CLI")

    def test_preflight(self):
        self.git("checkout", "-qb", "other")
        self.release(TAG, error="from main")
        self.git("checkout", "-q", "main")
        (self.work / "untracked").touch()
        self.release(TAG, error="clean")
        self.git("add", "untracked")
        self.release(TAG, error="clean")
        self.commit("Unpushed work")
        self.release(TAG, error="origin/main")
        self.git("remote", "set-url", "--push", "origin", "git@github.com:someone/fork")
        self.release(TAG, error="origin")
        self.git("remote", "set-url", "origin", "https://github.com/other/repo")
        self.release(TAG, error="origin")
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.git("tag", "-l", TAG), "")

    def test_github_checks_before_tagging(self):
        self.release(TAG, FAIL="auth", error="gh auth login --web")
        self.assertEqual(self.calls.read_text(encoding="utf-8").splitlines(), ["auth status --hostname github.com --active"])
        for state in ("queued/", "in_progress/", "completed/failure", "completed/cancelled"):
            with self.subTest(state=state):
                self.release(TAG, RUN=state + " https://example.org/run", error="https://example.org/run")
        self.release(TAG, RUN="", error="No Tests")
        self.release(TAG, FAIL="run", error="Could not check")
        self.release(TAG, FAIL="api", error="Could not list")
        self.release(TAG, RELEASE="draft", error="draft")
        self.release(TAG, RELEASE=RELEASE, error="without its tag")
        self.assertEqual(self.git("tag", "-l", TAG), "")
        self.assertEqual(self.git("ls-remote", "origin", f"refs/tags/{TAG}"), "")

    def test_publish(self):
        self.git("config", "push.followTags", "true")
        self.tag("local-only")
        self.git("tag", "-d", "v0.9.0")  # publishing fetches missing tags
        self.assertIn(RELEASE, self.release(TAG))
        self.assertEqual(self.git("cat-file", "-t", TAG), "tag")
        self.assertEqual(self.git("rev-parse", TAG + "^{}"), self.sha)
        self.assertEqual(self.git("tag", "-l", TAG, "--format=%(subject)"), TAG)
        self.assertEqual(self.git("ls-remote", "--refs", "origin", f"refs/tags/{TAG}"),
                         f"{self.git('rev-parse', TAG)}\trefs/tags/{TAG}")
        self.assertEqual(self.git("ls-remote", "origin", "refs/tags/local-only"), "")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.sha)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual((self.home / "notes").read_text(encoding="utf-8"), self.release(TAG, "--dry-run"))
        calls = self.calls.read_text(encoding="utf-8").splitlines()
        auth, runs, releases, create = calls
        self.assertEqual(auth, "auth status --hostname github.com --active")
        self.assertIn(f"run list --repo {REPO} --workflow test.yml --event push --branch main --commit {self.sha} --limit 1", runs)
        self.assertIn(f"api --paginate repos/{REPO}/releases", releases)
        self.assertIn(TAG, releases)
        self.assertEqual(create, f"release create {TAG} --repo {REPO} --verify-tag --title {TAG} --notes-file -")

    def test_environment_token_stays_out_of_arguments(self):
        self.assertIn(RELEASE, self.release(TAG, GH_TOKEN=TOKEN, EXPECT_TOKEN=TOKEN, GH_HOST="other.example.org"))
        self.assertNotIn(TOKEN, self.calls.read_text(encoding="utf-8"))

    def test_retry_after_push_and_release_failures(self):
        hook = self.home / "origin/hooks/pre-receive"
        self.executable(hook, "exit 1\n")
        self.release(TAG, error="exists locally")
        local = self.git("rev-parse", TAG)
        self.assertFalse((self.home / "notes").exists())
        hook.unlink()
        self.release(TAG, FAIL="release", error="visible to Copier")
        self.assertEqual(self.git("rev-parse", TAG), local)
        self.git("tag", "-d", TAG)
        self.assertIn(RELEASE, self.release(TAG))
        self.assertEqual(self.git("rev-parse", TAG), local)
        self.assertIn(RELEASE, self.release(TAG, RELEASE=RELEASE))
        self.assertEqual(self.calls.read_text(encoding="utf-8").count("release create"), 2)

    def test_tag_conflicts(self):
        self.git("tag", TAG)
        self.release(TAG, error="lightweight")
        self.git("tag", "-d", TAG)
        self.tag(TAG, self.base)
        self.release(TAG, error="different commit")
        self.git("push", "origin", f"refs/tags/{TAG}")
        self.git("tag", "-d", TAG)
        self.tag(TAG)
        self.release(TAG, error="conflicting tags")
        self.assertFalse(self.calls.exists())

    def test_previous_tag_must_be_on_origin(self):
        self.tag("v0.9.1", self.base)
        self.release(TAG, error="missing on origin")
        self.assertEqual(self.git("tag", "-l", TAG), "")

    def test_newer_remote_version_on_a_different_branch(self):
        self.git("checkout", "-qb", "side")
        self.commit("Other branch")
        self.tag("v1.0.0")
        self.git("push", "origin", "refs/tags/v1.0.0")
        self.git("checkout", "-q", "main")
        self.release(TAG, error="newer release tag v1.0.0")
        self.assertEqual(self.git("tag", "-l", TAG), "")


if __name__ == "__main__":
    unittest.main()
