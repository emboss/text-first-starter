"""Real commits with the real Git hooks."""

import json
import re
import unittest

from .helpers import TEMPLATE, RepoTestCase

PROPOSAL = """Add the second thing

Goal: make it work
password: hunter2secret

## Key decisions
SQLite over Postgres
"""


class CommitTests:
    def setUp(self):
        super().setUp()
        self.session = self.repo.session("a").user("Go").assistant("ok").ai_commit()

    def test_commit_is_refused_while_the_placeholder_is_there(self):
        self.repo.export(self.session)
        r = self.repo.commit(check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("subject line is still missing", r.stderr)
        self.assertEqual(self.repo.message(), "Initial commit")
        # The recovery command from the error message
        self.repo.commit("-e", "-F", ".git/COMMIT_EDITMSG", subject="Second try")
        self.assertTrue(self.repo.message().startswith("Second try\n"))
        self.assertEqual(len(self.repo.trailer("Human-Edits")), 1)

    def test_commit_with_own_subject(self):
        self.repo.export(self.session)
        self.repo.commit(subject="Real subject")
        self.assertEqual(self.repo.message(), f"""Real subject

AI-Transcript: doc/ai-log/2030-01-01-1000-test-work.md
AI-Session: a
AI-Client: {self.name}
AI-Model: {self.model}
AI-Effort: high
AI-Prompts: 1
AI-Tokens: output 1000, input 1000, cache-write {self.writes}, cache-read {self.reads}
AI-Cost-Estimate: {self.cost} USD
Human-Edits: unspecified (measured: no staged file to compare with AI edits)""")
        self.assertEqual(self.repo.git("status", "--short"), "")

    def test_legacy_coauthors_ignored_and_human_trailer_kept(self):
        self.repo.export(self.session)
        state = self.repo.state()
        state["pending"]["co_authors"] = ["Co-Authored-By: Claude <noreply@anthropic.com>"]
        self.repo.write(".git/ai-log/state.json", json.dumps(state))
        self.repo.commit("-m", "Subject\n\nCo-Authored-By: Sam <sam@example.org>")
        self.assertEqual(self.repo.trailer("Co-Authored-By"), ["Sam <sam@example.org>"])

    def test_first_commit_of_a_repository(self):
        repo = self.make_repo(initial_commit=False)
        repo.export(repo.session("a").user("Go").assistant("ok"))
        repo.commit(subject="First")
        self.assertEqual(len(repo.trailer("AI-Transcript")), 1)

    def test_commit_before_the_first_export(self):
        self.repo.write("x.txt", "x")
        self.repo.git("add", "x.txt")
        r = self.repo.commit("-m", "Unrelated")
        self.assertEqual((self.repo.message(), r.stderr), ("Unrelated", ""))
        self.assertFalse((self.repo.path / ".git/ai-log").exists())

    def test_later_commits_do_not_get_the_trailers(self):
        self.repo.export(self.session)
        self.assertIsNotNone(self.repo.state()["pending"])
        self.repo.commit(subject="With log")
        self.assertIsNone(self.repo.state()["pending"])
        self.repo.write("x.txt", "x")
        self.repo.git("add", "x.txt")
        self.repo.commit("-m", "Unrelated")
        self.assertEqual(self.repo.message(), "Unrelated")

    def test_proposal_can_be_accepted_as_it_is(self):
        """Also with `commit -a`, from a subfolder."""
        self.assertIn("proposal", self.repo.export(self.session, "--message-stdin", stdin=PROPOSAL))
        (self.repo.path / "sub").mkdir()
        self.repo.commit("-a", cwd=self.repo.path / "sub")
        message = self.repo.message()
        self.assertTrue(message.startswith("Add the second thing\n\nGoal: make it work\npassword: [REDACTED]\n\n"
                                           "Key decisions\nSQLite over Postgres\n\nAI-Transcript: "), message)
        self.assertEqual(self.repo.trailer("AI-Message-Draft"), ["yes"])
        self.assertEqual(self.repo.trailer("Co-Authored-By"), [])
        self.assertEqual(len(self.repo.trailer("AI-Transcript")), 1)

    def test_message_from_the_command_line_is_kept(self):
        self.repo.export(self.session, "--message-stdin", stdin=PROPOSAL)
        self.repo.commit("-m", "My message")
        self.assertTrue(self.repo.message().startswith("My message\n\nAI-Transcript: "))
        self.assertEqual(self.repo.trailer("AI-Session"), ["a"])
        self.assertNotIn("second thing", self.repo.message())
        self.assertEqual(self.repo.trailer("Co-Authored-By"), [])

    def test_partial_commit_without_the_log_gets_no_trailers(self):
        self.repo.write("x.txt", "x")
        self.repo.git("add", "x.txt")
        self.repo.export(self.session)
        self.repo.commit("-m", "Only x", "x.txt")
        self.assertEqual(self.repo.message(), "Only x")
        self.assertRegex(self.repo.git("status", "--short"), r"^A  doc/ai-log/2030")
        self.repo.commit(subject="Now the log")
        self.assertEqual(len(self.repo.trailer("AI-Transcript")), 1)

    def test_amend(self):
        self.repo.export(self.session)
        self.repo.commit(subject="One")
        before = self.repo.message()
        self.repo.commit("--amend")
        self.assertEqual(self.repo.message(), before)
        # A second log in the same commit: both stay referenced.
        self.session.user("More").assistant("ok")
        self.repo.export(self.session)
        self.repo.commit("--amend")
        self.assertEqual(len(self.repo.trailer("AI-Transcript")), 2)
        self.assertEqual(self.repo.trailer("Co-Authored-By"), [])
        self.assertEqual(self.repo.trailer("AI-Session"), ["a"])
        # Documented in doc/ai-log/README.md: -m replaces the whole message.
        self.repo.commit("--amend", "-m", "Replaced")
        self.assertEqual(self.repo.message(), "Replaced")

    def test_manual_corrections_to_the_log_are_committed(self):
        self.repo.export(self.session)
        (log,) = self.repo.log_files()
        log.write_text(log.read_text(encoding="utf-8").replace("Go", "[removed by hand]"), encoding="utf-8")
        self.repo.commit(subject="One")
        self.assertIn("[removed by hand]", self.repo.git("show", f"HEAD:doc/ai-log/{log.name}"))

    def test_a_broken_state_file_does_not_block_commits(self):
        self.repo.export(self.session)
        (self.repo.path / ".git/ai-log/state.json").write_text("{broken", encoding="utf-8")
        r = self.repo.commit("-m", "Still works")
        self.assertEqual(self.repo.message(), "Still works")
        self.assertIn("hook skipped", r.stderr)

    def test_query_from_the_readme(self):
        self.repo.export(self.session)
        self.repo.commit(subject="With log")
        readme = (TEMPLATE / "doc/ai-log/README.md").read_text(encoding="utf-8")
        format_ = re.search(r"git log --format='([^']*AI-Cost-Estimate[^']*)'", readme).group(1)
        first, second = self.repo.git("log", f"--format={format_}").splitlines()
        self.assertRegex(first, rf"^\w+ With log +{re.escape(self.cost)} USD$")
        self.assertRegex(second, r"^\w+ Initial commit$")


class ExistingHooksTest(RepoTestCase):
    """The ways to combine our hooks with others, from doc/ai-log/README.md."""

    HOOKS = ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit")

    def setUp(self):
        self.repo = self.make_repo(hooks=False)
        self.session = self.repo.session("a").user("Go").write("a.txt", "from AI\n")
        self.repo.write("a.txt", "changed by hand\n")

    def link(self, *names):
        for name in names:
            (self.repo.path / ".git/hooks").mkdir(exist_ok=True)
            (self.repo.path / ".git/hooks" / name).symlink_to(f"../../.githooks/{name}")

    def assert_both_run(self, *own):
        self.assertNotIn("WARNING", self.repo.export(self.session))
        self.repo.git("add", "-A")
        refused = self.repo.commit(check=False)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("subject line is still missing", refused.stderr)
        r = self.repo.commit(subject="My commit")
        for name in own:
            self.assertIn(f"own {name}", r.stderr)
        self.assertIn("minor", self.repo.trailer("Human-Edits")[0])
        self.assertIsNone(self.repo.state()["pending"])

    def test_own_hooks_call_ours_and_the_others_are_linked(self):
        self.repo.own_hook("pre-commit", call="pre-commit")
        self.repo.own_hook("commit-msg", call="commit-msg")
        self.link("prepare-commit-msg", "post-commit")
        self.assert_both_run("pre-commit", "commit-msg")

    def test_husky(self):
        """Git runs a generated file in .husky/_, which runs the user's hook in .husky."""
        for name in self.HOOKS:
            self.repo.own_hook(name, folder=".husky", call=name)
            wrapper = self.repo.path / ".husky/_" / name
            wrapper.parent.mkdir(exist_ok=True)
            wrapper.write_text('#!/bin/sh\nsh -e "$(dirname "$(dirname "$0")")/$(basename "$0")" "$@"\n', encoding="utf-8")
            wrapper.chmod(0o755)
        self.repo.git("config", "core.hooksPath", ".husky/_")
        self.assert_both_run(*self.HOOKS)

    def configure(self):
        for name in self.HOOKS:
            self.repo.git("config", f"hook.ai-commit-{name}.event", name)
            self.repo.git("config", f"hook.ai-commit-{name}.command", f".githooks/{name}")

    def test_hooks_in_the_git_config(self):
        self.repo.own_hook("pre-commit")
        self.configure()
        if not self.repo.git("hook", "list", "post-commit", check=False):  # before Git 2.54
            self.assertIn("not active: pre-commit, prepare-commit-msg, commit-msg, post-commit.", self.repo.export(self.session))
            self.skipTest("this version of Git ignores hooks in the config")
        self.repo.git("config", "hook.ai-commit-post-commit.enabled", "false")
        self.assertIn("not active: post-commit.", self.repo.export(self.session))
        self.repo.git("config", "hook.ai-commit-post-commit.enabled", "true")
        self.assert_both_run("pre-commit")

    def test_warning_names_the_hooks_that_do_not_call_ours(self):
        self.repo.own_hook("pre-commit")
        self.repo.own_hook("commit-msg", call="pre-commit")  # copied, but the name not adapted
        self.repo.own_hook("post-commit", call="post-commit")
        (self.repo.path / ".git/hooks/post-commit").chmod(0o644)  # Git ignores it
        self.link("prepare-commit-msg")
        self.assertIn("not active: pre-commit, commit-msg, post-commit.", self.repo.export(self.session))


class HumanEditTests:
    V1 = "".join(f"line {i}\n" for i in range(30))
    V2 = V1.replace("line 3\n", "LINE THREE\n")

    def commit(self, session, *args) -> str:
        """-> the Human-Edits trailer"""
        self.repo.export(session, *args)
        self.repo.git("add", "-A")
        self.repo.commit(subject="Work")
        (value,) = self.repo.trailer("Human-Edits")
        self.assertIn(f"| Human edits | {value} |", self.repo.log())
        return value

    def test_minor_edits_and_other_files(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).write("b.txt", "b\n")
        self.repo.write("a.txt", self.V1.replace("line 7\n", "human 7\n"))
        self.repo.write("b.txt", "b\n")
        self.repo.write("c.txt", "c\n")
        self.assertEqual(self.commit(s),
                         "minor (measured: 1 line changed in 1 of 2 files AI edited; 1 other file not compared)")

    def test_major_edits(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        self.repo.write("a.txt", self.V1.replace("line", "human"))
        self.assertEqual(self.commit(s), "major (measured: 30 lines changed in 1 of 1 file AI edited)")

    def test_own_assessment_is_shown_next_to_the_measurement(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        self.repo.write("a.txt", self.V1)
        self.assertEqual(self.commit(s, "--human-edits", "major"),
                         "major (declared; measured: 0 lines changed in 0 of 1 file AI edited)")

class ClaudeCommitTest(CommitTests, HumanEditTests, RepoTestCase):
    client = "claude"
    name, model, writes, reads, cost = "Claude Code", "claude-opus-5-6", 1000, 100000, "0.05"

    def test_no_human_edits(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).edit("a.txt", "line 3\n", "LINE THREE\n", self.V1)
        self.repo.write("a.txt", self.V2)
        self.assertEqual(self.commit(s), "none (measured: 0 lines changed in 0 of 1 file AI edited)")
        self.assertIn('\nhuman_edits: "none"\n', self.repo.log())

    def test_edit_changed_by_the_user_before_accepting_it(self):
        s = self.repo.session("a").user("Go").edit("c.txt", "c", "claude", before="c\n", accepted="human")
        self.repo.write("c.txt", "human\n")
        self.assertEqual(self.commit(s), "minor (measured: 1 line changed in 1 of 1 file AI edited)")

    def test_human_edit_between_two_edits_by_claude(self):
        changed = self.V1.replace("line 9\n", "human 9\n")
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).edit("a.txt", "line 3\n", "LINE THREE\n", changed)
        self.repo.write("a.txt", changed.replace("line 3\n", "LINE THREE\n"))
        self.assertEqual(self.commit(s), "minor (measured: 1 line changed in 1 of 1 file AI edited)")

    def test_rejected_edits_do_not_count(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        s.tool("Write", {"file_path": str(self.repo.path / "a.txt"), "content": "rejected"}, "rejected", error=True)
        self.repo.write("a.txt", self.V1)
        self.assertTrue(self.commit(s).startswith("none "))


class CopilotCommitTest(CommitTests, HumanEditTests, RepoTestCase):
    client = "copilot"
    name, model, writes, reads, cost = "GitHub Copilot", "claude-opus-5-6", 1000, 10000, "0.03"

    def test_edits_of_a_created_file_are_followed(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).edit("a.txt", "line 3\n", "LINE THREE\n")
        self.repo.write("a.txt", self.V2)
        self.assertEqual(self.commit(s), "none (measured: 0 lines changed in 0 of 1 file AI edited)")

    def test_patches_are_followed_only_where_they_fit(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).write("b.txt", "one\n")
        s.patch("*** Begin Patch\n*** Update File: a.txt\n@@\n line 2\n-line 3\n+LINE THREE\n line 4\n"
                "*** Update File: b.txt\n@@\n-changed by hand\n+two\n*** End Patch\n")
        self.repo.write("a.txt", self.V2)
        self.repo.write("b.txt", "two\n")
        self.assertEqual(self.commit(s),
                         "none (measured: 0 lines changed in 0 of 1 file AI edited; 1 other file not compared)")

    def test_older_files_and_failed_edits_are_not_guessed(self):
        s = self.repo.session("a").user("Go").edit("old.txt", "a", "b")
        s.tool("create", {"path": str(self.repo.path / "failed.txt"), "file_text": "x\n"}, error=True)
        self.repo.write("old.txt", "b\n")
        self.repo.write("failed.txt", "x\n")
        self.assertTrue(self.commit(s).startswith("unspecified "))


class CodexCommitTest(CommitTests, HumanEditTests, RepoTestCase):
    client = "codex"
    name, model, writes, reads, cost = "Codex", "gpt-5.3-codex", 0, 1000, "0.02"

    DIFF = "@@ -3,3 +3,3 @@\n line 2\n-line 3\n+LINE THREE\n line 4\n"

    def test_updates_of_a_created_file_are_followed(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).patch("a.txt", type="update", unified_diff=self.DIFF)
        self.repo.write("a.txt", self.V2)
        self.assertEqual(self.commit(s), "none (measured: 0 lines changed in 0 of 1 file AI edited)")

    def test_human_edit_between_two_updates(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        s.patch("a.txt", type="update", unified_diff=self.DIFF.replace("@@ -3,3 +3,3 @@", "@@ -4,3 +4,3 @@"))
        self.repo.write("a.txt", "human\n" + self.V2)  # moved everything down by one line
        self.assertEqual(self.commit(s), "minor (measured: 1 line changed in 1 of 1 file AI edited)")

    def test_moved_file_keeps_its_version(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        s.patch("a.txt", type="update", unified_diff=self.DIFF, move_path=str(self.repo.path / "b.txt"))
        self.repo.write("b.txt", self.V2)
        self.assertEqual(self.commit(s), "none (measured: 0 lines changed in 0 of 1 file AI edited)")

    def test_update_that_does_not_fit_is_not_guessed(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        s.patch("a.txt", type="update", unified_diff=self.DIFF.replace("line 2", "changed by hand"))
        self.repo.write("a.txt", self.V2)
        self.assertTrue(self.commit(s).startswith("unspecified "))

    def test_truncated_diff_is_not_measured(self):
        s = self.repo.session("a").user("Go").write("a.txt", "one\ntwo\n")
        s.patch("a.txt", type="update", unified_diff="@@ -1,2 +1,2 @@\n-one\n+ONE\n")
        self.repo.write("a.txt", "ONE\nTWO\n")
        self.assertTrue(self.commit(s).startswith("unspecified "))

    def test_update_of_an_older_file_is_not_measured(self):
        s = self.repo.session("a").user("Go").patch("a.txt", type="update", unified_diff=self.DIFF)
        self.repo.write("a.txt", self.V2)
        self.assertTrue(self.commit(s).startswith("unspecified "))


if __name__ == "__main__":
    unittest.main()
