"""Check the instructions and examples. Whether a client follows them needs a manual check."""

import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
SKILL = PROJECT / "template/.agents/skills/document-codebase/SKILL.md"
README = PROJECT / "doc/skills/document-codebase/README.md"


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
        self.assertEqual(basic, ["/document-codebase", "$document-codebase"])
        argument = scoped[0].partition(" ")[2]
        self.assertTrue(argument, "Missing scope in the example")
        self.assertEqual(scoped, [f"{command} {argument}" for command in basic])

    def test_ignored_folders_allow_named_files_and_readmes(self):
        self.assertIn("except each folder's README.md", self.skill)
        self.assertIn("only if the user names it", self.skill)

    def test_ask_for_reasons_instead_of_inventing_them(self):
        self.assertIn("Never invent a reason", self.skill)
        self.assertRegex(self.skill, r"what the code can't answer[^.]*ask the user")

    def test_keep_sensitive_information_out_of_documentation(self):
        for item in ("passwords", "tokens", "personal data"):
            with self.subTest(item=item):
                self.assertRegex(self.skill, rf"Never copy[^.]*\b{item}\b")

    def test_propose_files_and_wait_for_approval_before_writing(self):
        self.assertRegex(self.skill, r"Before writing[^.]*list each file.*wait for approval.*Write what was approved")

    def test_extend_existing_files_and_use_existing_documentation_locations(self):
        self.assertIn("Extend existing files instead of replacing", self.skill)
        self.assertRegex(self.skill, r"already has a place.*docs/.*CONTRIBUTING\.md[^.]*use that instead")

    def test_unanswered_questions_use_the_documented_heading(self):
        self.assertRegex(self.skill, r'unanswered[^.]*heading "Open questions"')
        self.assertIn("Open questions", " ".join(self.readme.split()))

    def test_agents_rules_depend_on_the_folders_present(self):
        self.assertRegex(self.skill, r"if doc/plans/ exists[^.]*save every approved plan[^.]*before the implementation")
        self.assertRegex(self.skill, r"YAML front matter[^.]*clients and models")
        self.assertIn("exact model IDs", self.skill)
        for folder in ("doc/research/", "doc/plans/", "doc/ai-log/"):
            with self.subTest(folder=folder):
                self.assertRegex(self.skill, rf"if [^:]*{folder}[^:]*exists: [^.]*ignore the files"
                                             r"[^.]*unless the user adds one[^.]*not binding")

    def test_propose_importing_agents_when_claude_md_exists(self):
        self.assertRegex(self.skill, r"If there is a CLAUDE\.md.*Propose to add the line @AGENTS\.md")

    def test_no_code_changes_or_commits(self):
        self.assertIn("Don't change any code", self.skill)
        self.assertIn("Don't commit", self.skill)
