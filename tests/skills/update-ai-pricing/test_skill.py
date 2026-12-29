"""Check the pricing skill's invocation policy and safety instructions offline."""

import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
SKILL = PROJECT / ".agents/skills/update-ai-pricing"


class SkillFileTest(unittest.TestCase):
    def setUp(self):
        self.text = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    def test_only_the_user_starts_the_skill(self):
        self.assertIn("\ndisable-model-invocation: true\n", self.text)
        policy = (SKILL / "agents/openai.yaml").read_text(encoding="utf-8")
        self.assertIn("allow_implicit_invocation: false", policy)

    def test_unverified_prices_and_dates_are_preserved(self):
        self.assertIn("Preserve existing model IDs\n   and unverifiable values", self.text)
        self.assertIn("keep the previous `as_of` date", self.text)

    def test_no_staging_or_committing(self):
        self.assertIn("Never stage or commit changes", self.text)


if __name__ == "__main__":
    unittest.main()
