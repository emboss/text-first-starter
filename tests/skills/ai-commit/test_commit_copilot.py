"""Real commits with logs of GitHub Copilot. The shared tests are in test_commit.py."""

import unittest

from .helpers import RepoTestCase
from .test_commit import CommitTests, HumanEditTests


class CopilotCommitTest(CommitTests, HumanEditTests, RepoTestCase):
    client = "copilot"
    credit_line = "\nAI-Copilot-Credits: 3.10"
    name, model, writes, reads, cost = "GitHub Copilot", "claude-opus-5-6", 1000, 10000, "0.03"

    def test_edits_of_a_created_file_are_followed(self):
        s = self.repo.session("a").user("Go").write("a.txt", self.V1).edit("a.txt", "line 3\n", "LINE THREE\n")
        self.repo.write("a.txt", self.V2)
        self.assertEqual(self.commit(s), "none (measured: 0 lines changed in 0 of 1 file AI edited)")

    def test_overlapping_matches_cannot_be_compared(self):
        s = self.repo.session("a").user("Go").write("a.txt", "a\na\n").write("b.txt", "aaa\n")
        s.patch("*** Begin Patch\n*** Update File: a.txt\n@@\n-a\n+b\n*** End Patch\n")
        s.edit("b.txt", "aa", "b")
        self.repo.write("a.txt", "a\nb\n")
        self.repo.write("b.txt", "ab\n")
        self.assertTrue(self.commit(s).startswith("unspecified "))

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


if __name__ == "__main__":
    unittest.main()
