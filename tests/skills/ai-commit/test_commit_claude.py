"""Real commits with logs of Claude Code. The shared tests are in test_commit.py."""

import unittest

from .helpers import RepoTestCase
from .test_commit import CommitTests, HumanEditTests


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


if __name__ == "__main__":
    unittest.main()
