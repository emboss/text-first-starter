"""The skill file is an instruction for a model, but the commands in it can be checked."""

import re
import subprocess
import sys
import unittest

from .helpers import TEMPLATE
from clients import CLIENTS

SKILL = TEMPLATE / ".agents/skills/ai-commit"


class SkillFileTest(unittest.TestCase):
    def setUp(self):
        self.text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.commands = re.findall(r"^ *(python3 \S+export_transcript\.py .*)$", self.text, re.M)

    def command(self, client):
        (command,) = [c for c in self.commands if f"--client {client} " in c]
        return command

    def test_one_command_per_client(self):
        self.assertEqual(len(self.commands), len(CLIENTS))
        for client in CLIENTS:
            with self.subTest(client=client):
                self.assertTrue((TEMPLATE / self.command(client).split()[1]).is_file())

    def test_every_client_passes_its_own_session(self):
        self.assertIn("--session ${CLAUDE_SESSION_ID} ", self.command("claude"))
        self.assertIn('--session "${CODEX_THREAD_ID:?', self.command("codex"))
        self.assertIn('--session "${COPILOT_AGENT_SESSION_ID:?', self.command("copilot"))

    def test_options_exist(self):
        script = TEMPLATE / ".ai-commit/export_transcript.py"
        known = subprocess.run([sys.executable, "-B", str(script), "--help"], capture_output=True, text=True).stdout
        options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", self.text))
        self.assertLessEqual({"--session", "--slug", "--human-edits", "--current-only", "--both", "--message-stdin"}, options)
        for option in options:
            self.assertRegex(known, rf"{option}\b")

    def test_claude_does_not_ask_for_permission(self):
        """allowed-tools has to match the command, see CLAUDE.md."""
        allowed = re.search(r"^allowed-tools: Bash\((.*) \*\)$", self.text, re.M).group(1)
        self.assertTrue(self.command("claude").startswith(allowed + " "))

    def test_only_the_user_starts_the_skill(self):
        self.assertIn("\ndisable-model-invocation: true\n", self.text)
        policy = (SKILL / "agents/openai.yaml").read_text(encoding="utf-8")
        self.assertIn("allow_implicit_invocation: false", policy)

    def test_unsupported_clients_stop(self):
        self.assertRegex(self.text, r"Other clients are not supported[^#]*\bstop\b")


if __name__ == "__main__":
    unittest.main()
