"""The export: which conversation ends up in the log, and how."""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import EXPORT, PROJECT, RepoTestCase
from clients import CLIENTS

SECRET = "hunter2secret"


class ConversationTests:
    def test_prompts_and_replies_are_complete(self):
        s = self.repo.session("a").user("First prompt\n\n- with a list").assistant("A **reply**").ai_commit()
        out = self.repo.export(s)
        log = self.repo.log()
        self.assertIn("First prompt\n\n- with a list", log)
        self.assertIn("A **reply**", log)
        self.assertNotIn("SKILL TURN", log)
        self.assertIn("Wrote and staged doc/ai-log/2030-01-01-1000-test-work.md", out)
        self.assertIn("A  doc/ai-log/2030-01-01-1000-test-work.md", self.repo.git("status", "--short"))

    def test_long_output_is_cut_off(self):
        self.repo.export(self.repo.session("a").user("Go").tool("Bash", {"command": "seq 100"}, "\n".join(map(str, range(100)))))
        self.assertIn("\n59\n… [truncated: 100 lines / 289 chars in total]", self.repo.log())

class RedactionInLogTests:
    def test_secrets_are_masked_before_output_is_cut_off(self):
        """A key that starts before line 60 and ends after it used to be published in part."""
        key = "\n".join(["-----BEGIN RSA PRIVATE KEY-----", *(f"MIIKEYLINE{i}" for i in range(20)), "-----END RSA PRIVATE KEY-----"])
        output = "\n".join(f"line {i}" for i in range(50)) + "\n" + key
        s = self.repo.session("a").user(f"password: {SECRET}").tool("Bash", {"command": "cat key"}, output)
        s.tool("Send", {"apiKey": SECRET, "body": f'{{"password": "{SECRET}"}}'}, "done")
        s.assistant("After the key")
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("line 49", log)
        self.assertNotIn("KEYLINE", log)
        self.assertIn("After the key", log)  # a key without its end must not swallow the rest of the log
        self.assertNotIn(SECRET, log)

    def test_own_strings_from_redact_txt(self):
        folder = self.repo.path / ".git/ai-log"
        folder.mkdir()
        (folder / "redact.txt").write_text("# comment\nACME GmbH\n", encoding="utf-8")
        self.repo.export(self.repo.session("a").user("Work for ACME GmbH").assistant("ok"))
        self.assertIn("Work for [REDACTED]", self.repo.log())


class SessionsTests:
    def test_all_sessions_of_the_repository_are_included(self):
        self.repo.session("a").user("Before the clear").assistant("ok")
        b = self.repo.session("b", start="2030-01-01T12:00:00").user("After the clear").assistant("ok")
        out = self.repo.export(b)
        log = self.repo.log()
        self.assertLess(log.index("Before the clear"), log.index("After the clear"))
        self.assertIn('sessions: ["a", "b"]', log)
        self.assertIn("## Session 1 of 2", log)
        self.assertIn("    a: Before the clear\n    b (current): After the clear\n", out)

    def test_a_repository_with_a_similar_path_is_not_included(self):
        self.repo.session("other", cwd=self.repo.path.with_name("app-2")).user("OTHER REPOSITORY").assistant("ok")
        self.repo.export(self.repo.session("a").user("This repository").assistant("ok"))
        self.assertNotIn("OTHER REPOSITORY", self.repo.log())

    def test_ignored_sessions(self):
        self.repo.session("private").user("PRIVATE").assistant("ok")
        folder = self.repo.path / ".git/ai-log"
        folder.mkdir()
        (folder / "ignore-sessions.txt").write_text("private\n", encoding="utf-8")
        self.repo.export(self.repo.session("a").user("Go").assistant("ok"))
        self.assertNotIn("PRIVATE", self.repo.log())

    def test_nothing_is_exported_twice(self):
        a = self.repo.session("a").user("First").assistant("ok")
        b = self.repo.session("b").user("Parallel").assistant("ok").ai_commit()
        self.repo.export(b)
        self.repo.commit("-m", "One")
        self.assertIn("Nothing to export", self.repo.export(b))
        # Session a was exported from session b and is then resumed.
        a.user("Second").assistant("ok")
        self.repo.export(a)
        log = self.repo.log_files()[-1].read_text(encoding="utf-8")
        self.assertIn("Second", log)
        self.assertNotIn("First", log)
        self.assertNotIn("Parallel", log)

    def test_current_only_leaves_other_sessions_for_later(self):
        # Both are older than the export, as in real life.
        self.repo.session("b", start="2020-01-01T09:00:00").user("Parallel").assistant("ok")
        a = self.repo.session("a", start="2020-01-01T10:00:00").user("Go").assistant("ok")
        self.assertIn("left for a later commit: b", self.repo.export(a, "--current-only"))
        self.assertNotIn("Parallel", self.repo.log())
        self.repo.commit("-m", "One")
        self.repo.export(a)
        self.assertIn("Parallel", "".join(f.read_text(encoding="utf-8") for f in self.repo.log_files()))

    def test_fresh_clone_does_not_export_old_conversations_again(self):
        s = self.repo.session("a", start="2020-01-01T10:00:00").user("Old").assistant("ok")
        self.repo.export(s)
        self.repo.commit("-m", "One")
        (self.repo.path / ".git/ai-log/state.json").unlink()
        self.assertIn("Nothing to export", self.repo.export(s))

    def test_without_a_session_id_the_newest_session_is_used(self):
        self.repo.session("a").user("Go").assistant("ok")
        self.assertIn("a (current): Go", self.repo.export())


    def test_current_session_may_have_started_in_a_parent_folder(self):
        self.repo.session("other", cwd=self.repo.path.parent).user("UNRELATED").assistant("ok")
        s = self.repo.session("a", cwd=self.repo.path.parent).user("Started above").assistant("ok")
        self.repo.export(s)
        self.assertIn("Started above", self.repo.log())
        self.assertNotIn("UNRELATED", self.repo.log())

    def test_current_session_may_have_started_in_another_worktree(self):
        s = self.repo.session("a").user("Started in the main checkout").assistant("ok")
        self.repo.git("worktree", "add", "-q", "../feature")
        out = self.repo.export(s, "--dry-run", cwd=self.repo.path.with_name("feature"))
        self.assertIn("Started in the main checkout", out)

    def test_unknown_session_is_an_error(self):
        self.repo.session("a").user("Go").assistant("ok")
        r = self.repo.run(sys.executable, EXPORT, "--client", self.client, "--session", "missing", check=False)
        self.assertIn("no readable", r.stderr)
        self.assertEqual(self.repo.log_files(), [])

    def test_fresh_clone_ignores_logs_that_only_quote_this_client(self):
        """A quoted front matter used to make another client's log count as one of this client's."""
        other = "codex" if self.client == "claude" else "claude"
        s = self.repo.session("a", start="2020-01-01T10:00:00").user("Not exported yet").assistant("ok")
        quote = f'See this log:\n\n---\n{CLIENTS[self.client].VERSION_FIELD}: "1.0"\n---\n'
        self.repo.export(self.repo.session("b", start="2020-01-01T11:00:00", client=other).user(quote).assistant("ok"))
        self.repo.commit("-m", "Log of the other client")
        (self.repo.path / ".git/ai-log/state.json").unlink()
        self.assertIn("Not exported yet", self.repo.export(s, "--dry-run"))


class RerunTests:
    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write everywhere")
    def test_read_only_git_directory_changes_nothing(self):
        """As in Codex's sandbox. The prepared log has to survive as well."""
        s = self.repo.session("a").user("First").assistant("ok")
        self.repo.export(s)
        before = self.repo.log(), self.repo.state()
        s.user("Second").assistant("ok")
        git_dir = self.repo.path / ".git"
        git_dir.chmod(0o555)
        self.addCleanup(git_dir.chmod, 0o755)
        r = self.repo.run(sys.executable, EXPORT, "--client", self.client, "--session", "a", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Nothing was changed", r.stderr)
        self.assertEqual((self.repo.log(), self.repo.state()), before)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write everywhere")
    def test_read_only_state_preserves_pending_log_and_index(self):
        s = self.repo.session("a").user("First").assistant("ok")
        self.repo.export(s)
        state = self.repo.path / ".git/ai-log/state.json"
        before = self.repo.log(), self.repo.git("write-tree"), state.stat().st_mtime_ns
        state.chmod(0o444)
        self.addCleanup(state.chmod, 0o600)
        s.user("Second").assistant("done")
        self.assertIn("Second", self.repo.export(s, "--dry-run"))
        r = self.repo.run(sys.executable, EXPORT, "--client", self.client, "--session", "a", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Nothing was changed", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual((self.repo.log(), self.repo.git("write-tree"), state.stat().st_mtime_ns), before)
        self.assertFalse((state.parent / "replaced").exists())

    def test_failed_staging_leaves_no_log_behind(self):
        s = self.repo.session("a").user("First").assistant("ok")
        self.repo.export(s)
        before = self.repo.log(), self.repo.state()
        lock = self.repo.path / ".git/index.lock"
        lock.touch()
        r = self.repo.run(sys.executable, EXPORT, "--client", self.client, "--session", "a", "--slug", "again", check=False)
        self.assertIn("git add", r.stderr)
        self.assertEqual((self.repo.log(), self.repo.state()), before)
        lock.unlink()
        self.assertIn("Replaced the uncommitted", self.repo.export(s))

    def test_rerun_replaces_the_uncommitted_log(self):
        s = self.repo.session("a").user("First").assistant("ok").ai_commit()
        self.repo.export(s)
        s.user("Second").assistant("ok")
        self.assertIn("Replaced the uncommitted", self.repo.export(s))
        self.assertIn("First", self.repo.log())
        self.assertIn("Second", self.repo.log())
        self.assertFalse((self.repo.path / ".git/ai-log/replaced").exists())

    def test_manual_changes_to_a_replaced_log_are_kept_as_a_copy(self):
        s = self.repo.session("a").user("Go").assistant("ok")
        self.repo.export(s)
        (log,) = self.repo.log_files()
        log.write_text(log.read_text(encoding="utf-8") + "MANUAL", encoding="utf-8")
        self.assertIn("does NOT contain", self.repo.export(s))
        self.assertNotIn("MANUAL", self.repo.log())
        self.assertIn("MANUAL", (self.repo.path / ".git/ai-log/replaced" / log.name).read_text(encoding="utf-8"))

    def test_dry_run_changes_nothing(self):
        out = self.repo.export(self.repo.session("a").user("Go").assistant("ok"), "--dry-run")
        self.assertIn("## Conversation", out)
        self.assertEqual(self.repo.log_files(), [])
        self.assertEqual(self.repo.git("status", "--short"), "")
        self.assertFalse((self.repo.path / ".git/ai-log").exists())


class SetupTests:
    def test_warning_while_the_hooks_are_inactive(self):
        repo = self.make_repo(hooks=False)
        s = repo.session("a").user("Go").assistant("ok")
        self.assertIn("WARNING: the Git hooks are not active", repo.export(s))
        repo.activate_hooks()
        self.assertNotIn("WARNING", repo.export(s))

    def test_logs_are_marked_as_generated_but_the_readme_is_not(self):
        out = self.repo.git("check-attr", "linguist-generated", "doc/ai-log/2030-01-01-1000-x.md", "doc/ai-log/README.md")
        self.assertEqual(out, "doc/ai-log/2030-01-01-1000-x.md: linguist-generated: true\n"
                              "doc/ai-log/README.md: linguist-generated: unspecified")


class ClaudeExportTest(ConversationTests, RedactionInLogTests, SessionsTests, RerunTests, SetupTests, RepoTestCase):
    client = "claude"


class CodexExportTest(ConversationTests, RedactionInLogTests, SessionsTests, RerunTests, SetupTests, RepoTestCase):
    client = "codex"


class RealSessionTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("AI_COMMIT_REAL_SESSION"), "no Claude session selected")
    def test_real_claude_session(self):
        self.check_session("claude", os.environ["AI_COMMIT_REAL_SESSION"], "Claude")

    @unittest.skipUnless(os.environ.get("AI_COMMIT_REAL_CODEX_SESSION"), "no Codex session selected")
    def test_real_codex_session(self):
        self.check_session("codex", os.environ["AI_COMMIT_REAL_CODEX_SESSION"], "Codex")

    def check_session(self, client, session, name):
        r = subprocess.run([sys.executable, "-B", str(PROJECT / EXPORT), "--current-only", "--dry-run",
                            "--client", client, "--session", session], cwd=PROJECT, capture_output=True)
        self.assertEqual(r.returncode, 0, "private dry run failed")
        log = r.stdout.decode("utf-8")
        header = log.partition("\n## Conversation\n")[0]
        # Plain checks with short messages: a failure must not print your conversation.
        for what, ok in {
            "model": re.search(r'^models: \["(?!unknown)', header, re.M),
            "effort": re.search(r'^effort: "(?!unknown)', header, re.M),
            "prompts": re.search(r"^prompts: [1-9]", header, re.M),
            "output tokens": re.search(r"^  output: [1-9]", header, re.M),
            "a user entry": "\n### 🧑 User" in log,
            "an assistant entry": f"\n### 🤖 {name}" in log,
            "no control characters": not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", log),
            "no home directory": not re.search(re.escape(str(Path.home())) + r"(?![\w.-])", log),
        }.items():
            with self.subTest(what):
                self.assertTrue(ok, f"not as expected: {what}")


if __name__ == "__main__":
    unittest.main()
