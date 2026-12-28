"""The export: which conversation ends up in the log, and how."""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import EXPORT, PROJECT, REJECTED, RepoTestCase

SECRET = "hunter2secret"


class ConversationTest(RepoTestCase):
    def test_prompts_and_replies_are_complete(self):
        s = self.repo.session("a").user("First prompt\n\n- with a list").claude("A **reply**").ai_commit()
        out = self.repo.export(s)
        log = self.repo.log()
        self.assertIn("First prompt\n\n- with a list", log)
        self.assertIn("A **reply**", log)
        self.assertNotIn("SKILL TURN", log)
        self.assertIn("Wrote and staged doc/ai-log/2030-01-01-1000-test-work.md", out)
        self.assertIn("A  doc/ai-log/2030-01-01-1000-test-work.md", self.repo.git("status", "--short"))

    def test_prompts_sent_while_claude_works_are_included(self):
        s = self.repo.session("a").user("First").claude("ok").queued("QUEUED PROMPT").queued("NOTE", mode="task-notification")
        self.repo.export(s)
        self.assertIn("sent while Claude was working\n\nQUEUED PROMPT", self.repo.log())
        self.assertNotIn("NOTE", self.repo.log())

    def test_only_real_prompts_are_counted(self):
        s = self.repo.session("a").command("model", output="Set model to \x1b[1mOpus\x1b[0m")
        s.user("One").claude("ok").user("[Request interrupted by user]")
        s.user("<bash-input>ls</bash-input>").user("<bash-stdout>x.txt</bash-stdout><bash-stderr></bash-stderr>")
        s.user("<task-notification>x</task-notification>").user("<local-command-caveat>x</local-command-caveat>", isMeta=True)
        s.queued("Two").claude("ok")
        s.command("review").claude("a skill that Claude answered counts as well")
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("\nprompts: 3\n", log)
        self.assertIn("`/model`", log)
        self.assertIn("Set model to Opus", log)
        self.assertIn("shell command\n\n```bash\nls\n```", log)
        self.assertNotIn("task-notification", log)

    def test_decisions_of_the_user_are_visible(self):
        s = self.repo.session("a").user("Go")
        s.tool("AskUserQuestion",
               {"questions": [{"question": "Which DB?", "options": [{"label": "SQLite"}, {"label": "Postgres"}]}]},
               "Your questions have been answered: ...",
               {"answers": {"Which DB?": "SQLite"}, "annotations": {"Which DB?": {"notes": "keep it simple"}}})
        s.tool("ExitPlanMode", {"plan": "1. Use Java"}, REJECTED + "use Kotlin instead", error=True)
        s.tool("ExitPlanMode", {"plan": "1. Use Kotlin"}, "User has approved your plan. You can now start coding.")
        s.tool("Bash", {"command": "rm x"}, REJECTED + "keep that file", error=True)
        s.tool("Bash", {"command": "false"}, "Exit code 1", error=True)  # failed, but not a decision
        s.user("[Request interrupted by user for tool use]")
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("answered Claude's question\n\n**Which DB?**\n\n- Options: SQLite · Postgres\n"
                      "- Answer: **SQLite**\n- Note: keep it simple", log)
        self.assertIn("**📋 Proposed plan**\n\n1. Use Java\n\n### 🧑 User · rejected the plan\n\nuse Kotlin instead", log)
        self.assertIn("**📋 Proposed plan**\n\n1. Use Kotlin\n\n### 🧑 User · approved the plan", log)
        self.assertIn("### 🧑 User · rejected `Bash` rm x\n\nkeep that file", log)
        self.assertIn("⏹️ interrupted Claude", log)
        self.assertIn("decisions:\n  answers: 1\n  plans_approved: 1\n  plans_rejected: 1\n"
                      "  tool_calls_rejected: 1\n  interruptions: 1\n", log)

    def test_long_output_is_cut_off(self):
        self.repo.export(self.repo.session("a").user("Go").tool("Bash", {"command": "seq 100"}, "\n".join(map(str, range(100)))))
        self.assertIn("\n59\n… [truncated: 100 lines / 289 chars in total]", self.repo.log())

    def test_metadata_and_cost(self):
        self.repo.export(self.repo.session("a").user("Go").claude("ok").claude("done"))
        log = self.repo.log()
        for expected in ('models: ["claude-opus-5-6"]', 'effort: "high"', "output: 2000", "cache_read: 200000",
                         "cost_usd_estimate: 0.104", "| **Estimated cost** | **$0.10** |",
                         "| Output | 2,000 | $0.04 |", "| Cache reads | 200,000 | $0.04 |"):
            self.assertIn(expected, log)

    def test_subagents_are_part_of_the_cost(self):
        s = self.repo.session("a").user("Go").claude("ok")
        sub = self.repo.session("sub", start="2030-01-01T10:00:00").claude("found it", model="claude-haiku-5-5")
        (transcript,) = self.repo.config.glob("projects/*/a.jsonl")
        folder = transcript.with_suffix("") / "subagents"
        folder.mkdir(parents=True)
        (self.repo.config / "projects" / transcript.parent.name / "sub.jsonl").rename(folder / "agent-1.jsonl")
        self.assertTrue(sub.entries)
        s.claude("done")
        self.repo.export(s)
        self.assertIn('models: ["claude-haiku-5-5", "claude-opus-5-6"]', self.repo.log())
        self.assertIn("subagent_api_calls: 1", self.repo.log())


class RedactionInLogTest(RepoTestCase):
    def test_secrets_are_masked_before_output_is_cut_off(self):
        """A key that starts before line 60 and ends after it used to be published in part."""
        key = "\n".join(["-----BEGIN RSA PRIVATE KEY-----", *(f"MIIKEYLINE{i}" for i in range(20)), "-----END RSA PRIVATE KEY-----"])
        output = "\n".join(f"line {i}" for i in range(50)) + "\n" + key
        s = self.repo.session("a").user(f"password: {SECRET}").tool("Bash", {"command": "cat key"}, output)
        s.tool("Send", {"apiKey": SECRET, "body": f'{{"password": "{SECRET}"}}'}, "done")
        s.claude("After the key")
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
        self.repo.export(self.repo.session("a").user("Work for ACME GmbH").claude("ok"))
        self.assertIn("Work for [REDACTED]", self.repo.log())


class SessionsTest(RepoTestCase):
    def test_all_sessions_of_the_repository_are_included(self):
        self.repo.session("a").user("Before the clear").claude("ok")
        b = self.repo.session("b", start="2030-01-01T12:00:00").user("After the clear").claude("ok")
        out = self.repo.export(b)
        log = self.repo.log()
        self.assertLess(log.index("Before the clear"), log.index("After the clear"))
        self.assertIn('sessions: ["a", "b"]', log)
        self.assertIn("## Session 1 of 2", log)
        self.assertIn("    a: Before the clear\n    b (current): After the clear\n", out)

    def test_a_repository_with_a_similar_path_is_not_included(self):
        self.repo.session("other", cwd=self.repo.path.with_name("app-2")).user("OTHER REPOSITORY").claude("ok")
        self.repo.export(self.repo.session("a").user("This repository").claude("ok"))
        self.assertNotIn("OTHER REPOSITORY", self.repo.log())

    def test_ignored_sessions(self):
        self.repo.session("private").user("PRIVATE").claude("ok")
        folder = self.repo.path / ".git/ai-log"
        folder.mkdir()
        (folder / "ignore-sessions.txt").write_text("private\n", encoding="utf-8")
        self.repo.export(self.repo.session("a").user("Go").claude("ok"))
        self.assertNotIn("PRIVATE", self.repo.log())

    def test_nothing_is_exported_twice(self):
        a = self.repo.session("a").user("First").claude("ok")
        b = self.repo.session("b").user("Parallel").claude("ok").ai_commit()
        self.repo.export(b)
        self.repo.commit("-m", "One")
        self.assertIn("Nothing to export", self.repo.export(b))
        # Session a was exported from session b and is then resumed.
        a.user("Second").claude("ok")
        self.repo.export(a)
        log = self.repo.log_files()[-1].read_text(encoding="utf-8")
        self.assertIn("Second", log)
        self.assertNotIn("First", log)
        self.assertNotIn("Parallel", log)

    def test_current_only_leaves_other_sessions_for_later(self):
        # Both are older than the export, as in real life.
        self.repo.session("b", start="2020-01-01T09:00:00").user("Parallel").claude("ok")
        a = self.repo.session("a", start="2020-01-01T10:00:00").user("Go").claude("ok")
        self.assertIn("left for a later commit: b", self.repo.export(a, "--current-only"))
        self.assertNotIn("Parallel", self.repo.log())
        self.repo.commit("-m", "One")
        self.repo.export(a)
        self.assertIn("Parallel", "".join(f.read_text(encoding="utf-8") for f in self.repo.log_files()))

    def test_fresh_clone_does_not_export_old_conversations_again(self):
        s = self.repo.session("a", start="2020-01-01T10:00:00").user("Old").claude("ok")
        self.repo.export(s)
        self.repo.commit("-m", "One")
        (self.repo.path / ".git/ai-log/state.json").unlink()
        self.assertIn("Nothing to export", self.repo.export(s))

    def test_without_a_session_id_the_newest_session_is_used(self):
        self.repo.session("a").user("Go").claude("ok")
        self.assertIn("a (current): Go", self.repo.export())


class RerunTest(RepoTestCase):
    def test_rerun_replaces_the_uncommitted_log(self):
        s = self.repo.session("a").user("First").claude("ok").ai_commit()
        self.repo.export(s)
        s.user("Second").claude("ok")
        self.assertIn("Replaced the uncommitted", self.repo.export(s))
        self.assertIn("First", self.repo.log())
        self.assertIn("Second", self.repo.log())
        self.assertFalse((self.repo.path / ".git/ai-log/replaced").exists())

    def test_manual_changes_to_a_replaced_log_are_kept_as_a_copy(self):
        s = self.repo.session("a").user("Go").claude("ok")
        self.repo.export(s)
        (log,) = self.repo.log_files()
        log.write_text(log.read_text(encoding="utf-8") + "MANUAL", encoding="utf-8")
        self.assertIn("does NOT contain", self.repo.export(s))
        self.assertNotIn("MANUAL", self.repo.log())
        self.assertIn("MANUAL", (self.repo.path / ".git/ai-log/replaced" / log.name).read_text(encoding="utf-8"))

    def test_dry_run_changes_nothing(self):
        out = self.repo.export(self.repo.session("a").user("Go").claude("ok"), "--dry-run")
        self.assertIn("## Conversation", out)
        self.assertEqual(self.repo.log_files(), [])
        self.assertEqual(self.repo.git("status", "--short"), "")
        self.assertFalse((self.repo.path / ".git/ai-log").exists())


class SetupTest(RepoTestCase):
    def test_warning_while_the_hooks_are_inactive(self):
        repo = self.make_repo(hooks=False)
        s = repo.session("a").user("Go").claude("ok")
        self.assertIn("WARNING: the Git hooks are not active", repo.export(s))
        repo.activate_hooks()
        self.assertNotIn("WARNING", repo.export(s))

    def test_logs_are_marked_as_generated_but_the_readme_is_not(self):
        out = self.repo.git("check-attr", "linguist-generated", "doc/ai-log/2030-01-01-1000-x.md", "doc/ai-log/README.md")
        self.assertEqual(out, "doc/ai-log/2030-01-01-1000-x.md: linguist-generated: true\n"
                              "doc/ai-log/README.md: linguist-generated: unspecified")


@unittest.skipUnless(os.environ.get("AI_COMMIT_REAL_SESSION"), "set AI_COMMIT_REAL_SESSION=<session id> to run it")
class RealSessionTest(unittest.TestCase):
    """Dry run on one of your own sessions: does the script still understand the
    format Claude Code writes? Needs a Git repository; changes and prints nothing."""

    def test_real_session(self):
        r = subprocess.run([sys.executable, "-B", str(PROJECT / EXPORT), "--current-only", "--dry-run",
                            "--session", os.environ["AI_COMMIT_REAL_SESSION"]], cwd=PROJECT, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        log = r.stdout.decode("utf-8")
        header = log.partition("\n## Conversation\n")[0]
        # Plain checks with short messages: a failure must not print your conversation.
        for what, ok in {
            "model": re.search(r'^models: \["claude-', header, re.M),
            "effort": re.search(r'^effort: "(?!unknown)', header, re.M),
            "prompts": re.search(r"^prompts: [1-9]", header, re.M),
            "output tokens": re.search(r"^  output: [1-9]", header, re.M),
            "a user entry": "\n### 🧑 User" in log,
            "a Claude entry": "\n### 🤖 Claude" in log,
            "no control characters": not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", log),
            "no home directory": not re.search(re.escape(str(Path.home())) + r"(?![\w.-])", log),
        }.items():
            with self.subTest(what):
                self.assertTrue(ok, f"not as expected: {what}")


if __name__ == "__main__":
    unittest.main()
