"""Real commits with logs of Codex. The shared tests are in test_commit.py."""

import unittest

from .helpers import RepoTestCase
from .test_commit import CommitTests, HumanEditTests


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
