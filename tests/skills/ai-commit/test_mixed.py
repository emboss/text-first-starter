"""Client selection and on-disk compatibility across commits."""

import json

from .helpers import RepoTestCase


class MixedTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.a = self.repo.session("same", start="2020-01-02T00:00:00").user("Claude work").assistant("ok")
        self.b = self.repo.session("same", start="2020-01-01T00:00:00", client="codex").user("Codex work").assistant("ok")

    def test_combined_log_and_resume(self):
        self.repo.export(self.a, "--both")
        log = self.repo.log()
        self.assertNotIn("copilot_ai_credits", log)
        self.assertLess(log.index("Codex work"), log.index("Claude work"))
        for expected in ('clients: ["claude", "codex"]', 'output: 2000', 'prompts: 2',
                         "🤖 Claude", "🤖 Codex", 'models: ["claude-opus-5-6", "gpt-5.3-codex"]'):
            self.assertIn(expected, log)
        self.repo.commit(subject="Both clients")
        self.assertEqual(self.repo.trailer("AI-Session"), ["codex:same", "claude:same"])
        self.assertEqual(self.repo.trailer("AI-Client"), ["Claude Code, Codex"])
        self.assertEqual(self.repo.trailer("Co-Authored-By"), [])
        self.b.user("Next prompt").assistant("next")
        out = self.repo.export(self.b, "--both", "--dry-run")
        self.assertIn("Next prompt", out)
        self.assertNotIn("Codex work", out)
        self.assertNotIn("Claude work", out)

    def test_credits_only_cover_copilot_while_usd_covers_every_client(self):
        self.repo.session("c", client="copilot").user("Go").assistant("Done")
        out = self.repo.export(self.b, "--both")
        self.assertIn("Copilot AI credits", out)
        log = self.repo.log()
        self.assertIn("copilot_ai_credits: 3.1\n", log)
        self.assertIn("| Copilot AI credits | 3.10 |", log)
        self.assertIn("cost_usd_estimate: 0.0989\n", log)
        self.repo.commit(subject="All clients")
        self.assertEqual(self.repo.trailer("AI-Copilot-Credits"), ["3.10"])
        self.assertEqual(self.repo.trailer("AI-Cost-Estimate"), ["0.10 USD"])

    def test_independent_history_and_fresh_clone(self):
        self.repo.export(self.a)
        self.assertNotIn("Codex work", self.repo.log())
        self.repo.commit(subject="Claude only")
        self.assertIn("Codex work", self.repo.export(self.b, "--dry-run"))
        (self.repo.path / ".git/ai-log/state.json").unlink()
        self.assertIn("Codex work", self.repo.export(self.b, "--dry-run"))
        self.assertIn("Nothing to export", self.repo.export(self.a))

    def test_current_deferral_survives_other_client_commit(self):
        self.repo.session("b", start="2020-01-01T00:00:00").user("Later please")
        self.repo.export(self.a, "--current-only")
        self.repo.commit(subject="Claude")
        self.repo.export(self.b)
        self.repo.commit(subject="Codex")
        self.assertIn("Later please", self.repo.export(self.a, "--dry-run"))

    def test_inactive_hooks_settle_at_next_export(self):
        self.repo.git("config", "--unset", "core.hooksPath")
        self.repo.export(self.b)
        self.repo.commit("-m", "Without hooks")
        self.repo.activate_hooks()
        self.repo.export(self.a, "--both")
        self.assertNotIn("Codex work", self.repo.log_files()[-1].read_text())
        self.repo.commit(subject="Claude")
        self.assertIn("Nothing to export", self.repo.export(self.a, "--both"))

    def test_previous_pending_format(self):
        self.repo.export(self.a)
        pending = self.repo.state()["pending"]
        pending.update(pending.pop("updates")["claude"])
        pending["claude_files"] = pending.pop("files")
        old = dict(exported=[], settled_at=None, deferred=[], pending=pending)
        self.repo.write(".git/ai-log/state.json", json.dumps(old))
        self.repo.commit(subject="From an older version")
        self.assertTrue(self.repo.trailer("Human-Edits"))
        self.assertIn("Nothing to export", self.repo.export(self.a))
        self.assertIn("Codex work", self.repo.export(self.b, "--dry-run"))

    def test_qualified_ignore_and_invalid_scope(self):
        folder = self.repo.path / ".git/ai-log"
        folder.mkdir()
        (folder / "ignore-sessions.txt").write_text("codex:same\n")
        self.assertNotIn("Codex work", self.repo.export(self.a, "--both", "--dry-run"))
        self.repo.export(self.a, "--current-only", "--both", check=False)
        self.assertEqual(self.repo.log_files(), [])
