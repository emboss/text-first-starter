"""Secrets, control characters and local paths, without a repository."""

import unittest
from pathlib import Path

from . import helpers  # noqa: F401  (makes the scripts importable)
from export_transcript import Cleaner

SECRET = "hunter2secret"


class RedactionTest(unittest.TestCase):
    def setUp(self):
        self.cleaner = Cleaner(Path("/work/app"), ["ACME GmbH"])

    def test_secrets_are_masked(self):
        for text in (
            f"password: {SECRET}",
            f"-  password: {SECRET}",                                    # diff
            f"  12\tdb.password={SECRET}",                               # .properties with line numbers
            f"the password: {SECRET} ok",                                # prose
            f"password is: {SECRET}",
            f"MY_TOKEN={SECRET}",
            f"export DB_PASSWORD='{SECRET}'",
            f'"apiKey":"{SECRET}',                                       # cut off, no closing quote
            f'{{\\"password\\": \\"{SECRET}\\"}}',                       # JSON inside a JSON string
            f"\x1b[1mpassword: {SECRET}\x1b[0m",                         # terminal colours
            f"https://user:{SECRET}@host/path",
            f"postgres://bob:{SECRET}@db/x",
            f"Authorization: Bearer {SECRET}0123456789",
            f"curl -H 'Authorization: Basic {SECRET}0123456789'",
            f"-----BEGIN RSA PRIVATE KEY-----\n{SECRET}\n-----END RSA PRIVATE KEY-----",
            f"-----BEGIN PRIVATE KEY-----\n{SECRET}",                    # cut off, no end marker
            "ghp_" + SECRET * 3,
            "sk-ant-" + SECRET * 3,
        ):
            with self.subTest(text=text):
                cleaned = self.cleaner.text(text)
                self.assertNotIn(SECRET, cleaned)
                self.assertIn("[REDACTED", cleaned)

    def test_short_inline_password(self):
        self.assertEqual(self.cleaner.text("Please revise. password=hunter2"), "Please revise. password=[REDACTED]")
        self.assertEqual(self.cleaner.text("if password == hash123:"), "if password == hash123:")
        self.assertEqual(self.cleaner.text("set max_password=1234567"), "set max_password=1234567")

    def test_ordinary_text_is_unchanged(self):
        for text in (
            "val token: String = next()",
            "  token: string;",
            "val token = lexer.nextToken()",
            "if (token == null)",
            "tile1.secretLayer = 3",
            "password: str | None",
            "MAX_TOKENS=4096",
            "tokens: 1234567",
            "AI-Tokens: output 23456, input 1",
            "äöü 🧑 → ok\ttab\nnew line",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.cleaner.text(text), text)

    def test_multiline_template_literals(self):
        secret = "const config = {password: `first\\`part\nsecondpart`, label: `first\nsecond`};"
        self.assertEqual(self.cleaner.text(secret),
                         "const config = {password: `[REDACTED]`, label: `first\nsecond`};")
        ordinary = "const config = {tokenCount: `first\nsecond`};"
        self.assertEqual(self.cleaner.text(ordinary), ordinary)

    def test_own_strings_are_masked(self):
        self.assertEqual(self.cleaner.text("for ACME GmbH only"), "for [REDACTED] only")

    def test_paths_are_shortened(self):
        text = f"/work/app/x.py /work/app-2/y.py {Path.home()}/z.py"
        self.assertEqual(self.cleaner.text(text), "./x.py /work/app-2/y.py ~/z.py")

    def test_secrets_are_recognized_by_their_key(self):
        entry = {"password": SECRET, "authToken": "abcdefgh", "tokens": "abcdefgh", "nested": [{"api_key": SECRET}]}
        self.assertEqual(self.cleaner.deep(entry), {
            "password": "[REDACTED]", "authToken": "[REDACTED]", "tokens": "abcdefgh", "nested": [{"api_key": "[REDACTED]"}]})

    def test_log_stays_a_text_file(self):
        cleaned = self.cleaner.text("a\x00b\x1b[31mred\x1b[0m\x7f lone surrogate: \ud83d")
        self.assertEqual(cleaned, "abred lone surrogate: ?")


if __name__ == "__main__":
    unittest.main()
