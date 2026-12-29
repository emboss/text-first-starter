"""The skill file is an instruction for a model, but the commands and names in it can be checked."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
SKILL = PROJECT / ".agents/skills/sync-transcript-formats"
SCRIPT = PROJECT / "template/.ai-commit/check_formats.py"
CLIENTS = sorted(p.stem for p in (SCRIPT.parent / "clients").glob("*.py") if p.stem != "__init__")


class SkillFileTest(unittest.TestCase):
    def setUp(self):
        self.text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.commands = re.findall(r"^ *(python3 .*)$", self.text, re.M)

    def test_options_exist(self):
        known = subprocess.run([sys.executable, "-B", str(SCRIPT), "--help"], capture_output=True, text=True).stdout
        options = {option for command in self.commands for option in re.findall(r"(?<![\w-])--[a-z]+", command)}
        self.assertEqual(options, {"--client", "--sample", "--variants", "--where", "--update"})
        for option in options:
            self.assertRegex(known, rf"{option}\b")

    def test_check_does_not_ask_for_permission(self):
        """allowed-tools has to match the commands, see CLAUDE.md."""
        allowed = re.search(r"^allowed-tools: Bash\((.*) \*\)$", self.text, re.M).group(1)
        self.assertTrue((PROJECT / allowed.split()[1]).is_file())
        for command in self.commands:
            self.assertTrue(command.startswith(allowed + " "), command)

    def test_every_client_is_an_argument(self):
        hint = re.search(r'^argument-hint: "\[(.*)\]"$', self.text, re.M).group(1)
        self.assertEqual(sorted(hint.split("|")), CLIENTS)
        for client in CLIENTS:
            self.assertIn(f"`test_{client}.py`", self.text)
            self.assertTrue((PROJECT / f"tests/skills/ai-commit/test_{client}.py").is_file())

    def test_only_the_user_starts_the_skill(self):
        self.assertIn("\ndisable-model-invocation: true\n", self.text)
        policy = (SKILL / "agents/openai.yaml").read_text(encoding="utf-8")
        self.assertIn("allow_implicit_invocation: false", policy)

    def test_conversation_is_never_dropped_or_exposed(self):
        self.assertIn("If in doubt, leave it unknown.", self.text)
        self.assertIn("Never read or print raw transcripts", self.text)

    def test_no_commits(self):
        self.assertIn("Don't commit or stage anything.", self.text)


if __name__ == "__main__":
    unittest.main()
