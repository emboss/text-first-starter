"""Real commits with the real Git hooks."""

import re
import unittest

from helpers import PROJECT, RepoTestCase

PROPOSAL = """Add the second thing

Goal: make it work
password: hunter2secret

## Key decisions
SQLite over Postgres
"""


class CommitTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.session = self.repo.session("a").user("Go").claude("ok").ai_commit()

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
        self.assertEqual(self.repo.message(), """Real subject

AI-Transcript: doc/ai-log/2030-01-01-1000-test-work.md
AI-Session: a
AI-Model: claude-opus-5-6
AI-Effort: high
AI-Prompts: 1
AI-Tokens: output 1000, input 1000, cache-write 1000, cache-read 100000
AI-Cost-Estimate: 0.05 USD
Human-Edits: unspecified (measured: no staged file to compare with Claude's edits)
Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>""")
        self.assertEqual(self.repo.git("status", "--short"), "")

    def test_first_commit_of_a_repository(self):
        repo = self.make_repo(initial_commit=False)
        repo.export(repo.session("a").user("Go").claude("ok"))
        repo.commit(subject="First")
        self.assertEqual(len(repo.trailer("AI-Transcript")), 1)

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
        self.assertEqual(len(self.repo.trailer("AI-Transcript")), 1)

    def test_message_from_the_command_line_is_kept(self):
        self.repo.export(self.session, "--message-stdin", stdin=PROPOSAL)
        self.repo.commit("-m", "My message")
        self.assertTrue(self.repo.message().startswith("My message\n\nAI-Transcript: "))
        self.assertEqual(self.repo.trailer("AI-Session"), ["a"])
        self.assertNotIn("second thing", self.repo.message())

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
        self.session.user("More").claude("ok")
        self.repo.export(self.session)
        self.repo.commit("--amend")
        self.assertEqual(len(self.repo.trailer("AI-Transcript")), 2)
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
        readme = (PROJECT / "doc/ai-log/README.md").read_text(encoding="utf-8")
        format_ = re.search(r"git log --format='([^']*AI-Cost-Estimate[^']*)'", readme).group(1)
        first, second = self.repo.git("log", f"--format={format_}").splitlines()
        self.assertRegex(first, r"^\w+ With log +0\.05 USD$")
        self.assertRegex(second, r"^\w+ Initial commit$")


class HumanEditsTest(RepoTestCase):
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

    def test_no_human_edits(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).edit("a.txt", "line 3\n", "LINE THREE\n", self.V1)
        self.repo.write("a.txt", self.V2)
        self.assertEqual(self.commit(s), "none (measured: 0 lines changed in 0 of 1 file Claude edited)")
        self.assertIn('\nhuman_edits: "none"\n', self.repo.log())

    def test_minor_edits_and_files_claude_did_not_write(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).write("b.txt", "b\n")
        self.repo.write("a.txt", self.V1.replace("line 7\n", "human 7\n"))
        self.repo.write("b.txt", "b\n")
        self.repo.write("c.txt", "c\n")
        self.assertEqual(self.commit(s),
                         "minor (measured: 1 line changed in 1 of 2 files Claude edited; 1 other file not compared)")

    def test_major_edits(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        self.repo.write("a.txt", self.V1.replace("line", "human"))
        self.assertEqual(self.commit(s), "major (measured: 30 lines changed in 1 of 1 file Claude edited)")

    def test_own_assessment_is_shown_next_to_the_measurement(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        self.repo.write("a.txt", self.V1)
        self.assertEqual(self.commit(s, "--human-edits", "major"),
                         "major (declared; measured: 0 lines changed in 0 of 1 file Claude edited)")

    def test_edit_changed_by_the_user_before_accepting_it(self):
        s = self.repo.session("a").user("Go").edit("c.txt", "c", "claude", before="c\n", accepted="human")
        self.repo.write("c.txt", "human\n")
        self.assertEqual(self.commit(s), "minor (measured: 1 line changed in 1 of 1 file Claude edited)")

    def test_human_edit_between_two_edits_by_claude(self):
        changed = self.V1.replace("line 9\n", "human 9\n")
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).edit("a.txt", "line 3\n", "LINE THREE\n", changed)
        self.repo.write("a.txt", changed.replace("line 3\n", "LINE THREE\n"))
        self.assertEqual(self.commit(s), "minor (measured: 1 line changed in 1 of 1 file Claude edited)")

    def test_rejected_edits_do_not_count(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1)
        s.tool("Write", {"file_path": str(self.repo.path / "a.txt"), "content": "rejected"}, "rejected", error=True)
        self.repo.write("a.txt", self.V1)
        self.assertTrue(self.commit(s).startswith("none "))


if __name__ == "__main__":
    unittest.main()
