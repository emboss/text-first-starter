"""Check the instructions and examples. Whether a client follows them needs a manual check."""

import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
SKILL = PROJECT / "template/.agents/skills/doc-gardening/SKILL.md"
README = PROJECT / "doc/skills/doc-gardening/README.md"


class SkillFileTest(unittest.TestCase):
    def setUp(self):
        text = SKILL.read_text(encoding="utf-8")
        self.skill = " ".join(text.replace("**", "").replace("`", "").split())
        self.readme = README.read_text(encoding="utf-8")

    def test_usage_by_client(self):
        usage = self.readme.split("## Usage")[1].split("\n## ")[0]
        rows = [[cell.strip(" `") for cell in line.strip("|").split("|")]
                for line in usage.splitlines() if line.startswith("|")]
        clients, _, basic, scoped = rows[:4]
        self.assertEqual(clients, ["Claude Code, GitHub Copilot", "Codex"])
        self.assertEqual(basic, ["/doc-gardening", "$doc-gardening"])
        argument = scoped[0].partition(" ")[2]
        self.assertTrue(argument, "Missing file or topic in the scoped example")
        self.assertEqual(scoped, [f"{command} {argument}" for command in basic])

    def test_ignored_folders_allow_named_files_and_readmes(self):
        self.assertRegex(self.skill, r"Don't read[^.]*unless the user names a specific file")
        self.assertIn("Only the README.md in each folder", self.skill)

    def test_links_into_ignored_folders_are_findings(self):
        self.assertRegex(self.skill, r"links to a file in them[^.]*as a finding")

    def test_finding_categories_match_the_documentation(self):
        # A category in the description or an example alone isn't enough.
        summary = " ".join(self.readme.split())
        for category in ("outdated", "contradictory", "superseded", "missing"):
            with self.subTest(category=category):
                self.assertRegex(self.skill, rf"kind of problem[^.]*\b{category}\b")
                self.assertRegex(summary, rf"lists what is[^.]*\b{category}\b")

    def test_numbered_findings_include_evidence_and_proposals(self):
        self.assertIn("Number the findings", self.skill)
        self.assertIn("| # | Where | Problem | Evidence | Proposal |", self.skill)

    def test_ask_which_side_is_right_when_code_and_documentation_disagree(self):
        self.assertIn("code may be the mistake", self.skill)
        self.assertIn("ask which one is right", self.skill)

    def test_report_first_then_change_only_approved_findings(self):
        self.assertRegex(self.skill, r"Change nothing yet.*Number the findings.*Change only the approved findings")
        self.assertIn("only the text they concern", self.skill)

    def test_update_links_after_deletions_and_renames(self):
        self.assertRegex(self.skill, r"deleting or renaming[^.]*update the links[^.]*AGENTS\.md")

    def test_no_code_changes_or_commits(self):
        self.assertIn("Don't change code", self.skill)
        self.assertIn("Don't commit", self.skill)
