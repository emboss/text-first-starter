"""The skill files are instructions for a model, but the command in them can be checked."""

import re
import subprocess
import sys
import unittest

from helpers import PROJECT
from clients import CLIENTS

SKILLS = {"claude": ".claude/skills/ai-commit", "codex": ".agents/skills/ai-commit"}


class SkillFileTest(unittest.TestCase):
    def commands(self, client):
        """-> the text of the skill and its export commands"""
        text = (PROJECT / SKILLS[client] / "SKILL.md").read_text(encoding="utf-8")
        return text, re.findall(r"^ *(python3 \S+export_transcript\.py .*)$", text, re.M)

    def test_every_client_has_a_skill(self):
        self.assertEqual(set(SKILLS), set(CLIENTS))

    def test_command_names_the_client_and_an_existing_script(self):
        for client in SKILLS:
            for command in self.commands(client)[1] or [""]:
                with self.subTest(client=client, command=command):
                    self.assertTrue((PROJECT / command.split()[1]).is_file())
                    self.assertIn(f"--client {client} ", command)

    def test_options_exist(self):
        script = PROJECT / ".ai-commit/export_transcript.py"
        known = subprocess.run([sys.executable, "-B", str(script), "--help"], capture_output=True, text=True).stdout
        for client in SKILLS:
            options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", self.commands(client)[0]))
            self.assertLessEqual({"--session", "--slug", "--human-edits", "--current-only", "--both", "--message-stdin"}, options)
            for option in options:
                self.assertRegex(known, rf"{option}\b", client)

    def test_claude_does_not_ask_for_permission(self):
        """allowed-tools has to match the command, see CLAUDE.md."""
        text, commands = self.commands("claude")
        allowed = re.search(r"^allowed-tools: Bash\((.*) \*\)$", text, re.M).group(1)
        for command in commands:
            self.assertTrue(command.startswith(allowed + " "), command)

    def test_only_the_user_starts_the_skill(self):
        self.assertIn("\ndisable-model-invocation: true\n", self.commands("claude")[0])
        policy = (PROJECT / SKILLS["codex"] / "agents/openai.yaml").read_text(encoding="utf-8")
        self.assertIn("allow_implicit_invocation: false", policy)


if __name__ == "__main__":
    unittest.main()
