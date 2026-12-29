"""Claude-only message shapes and subagent layout."""

from .helpers import REJECTED, RepoTestCase


class ClaudeConversationTest(RepoTestCase):
    def test_prompts_sent_while_claude_works_are_included(self):
        s = self.repo.session("a").user("First").claude("ok").queued("QUEUED PROMPT").queued("NOTE", mode="task-notification")
        self.repo.export(s)
        self.assertIn("sent while Claude was working\n\nQUEUED PROMPT", self.repo.log())
        self.assertNotIn("NOTE", self.repo.log())

    def test_only_real_prompts_are_counted(self):
        s = self.repo.session("a").command("model", output="Set model to \x1b[1mOpus\x1b[0m")
        s.user("One").claude("ok").user("[Request interrupted by user]")
        s.user("<bash-input>ls</bash-input>").user("<bash-stdout>x.txt</bash-stdout><bash-stderr></bash-stderr>")
        s.user("<task-notification>x</task-notification>").user("<local-command-caveat>x</local-command-caveat>", isMeta=True)
        s.queued("Two").claude("ok")
        s.command("review").claude("a skill that Claude answered counts as well")
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("\nprompts: 3\n", log)
        self.assertIn("`/model`", log)
        self.assertIn("Set model to Opus", log)
        self.assertIn("shell command\n\n```bash\nls\n```", log)
        self.assertNotIn("task-notification", log)

    def test_decisions_of_the_user_are_visible(self):
        s = self.repo.session("a").user("Go")
        s.tool("AskUserQuestion",
               {"questions": [{"question": "Which DB?", "options": [{"label": "SQLite"}, {"label": "Postgres"}]}]},
               "Your questions have been answered: ...",
               {"answers": {"Which DB?": "SQLite"}, "annotations": {"Which DB?": {"notes": "keep it simple"}}})
        s.tool("ExitPlanMode", {"plan": "1. Use Java"}, REJECTED + "use Kotlin instead", error=True)
        s.tool("ExitPlanMode", {"plan": "1. Use Kotlin"}, "User has approved your plan. You can now start coding.")
        s.tool("Bash", {"command": "rm x"}, REJECTED + "keep that file", error=True)
        s.tool("Bash", {"command": "false"}, "Exit code 1", error=True)  # failed, but not a decision
        s.user("[Request interrupted by user for tool use]")
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("answered Claude's question\n\n**Which DB?**\n\n- Options: SQLite · Postgres\n"
                      "- Answer: **SQLite**\n- Note: keep it simple", log)
        self.assertIn("**📋 Proposed plan**\n\n1. Use Java\n\n### 🧑 User · rejected the plan\n\nuse Kotlin instead", log)
        self.assertIn("**📋 Proposed plan**\n\n1. Use Kotlin\n\n### 🧑 User · approved the plan", log)
        self.assertIn("### 🧑 User · rejected `Bash` rm x\n\nkeep that file", log)
        self.assertIn("⏹️ interrupted Claude", log)
        self.assertIn("decisions:\n  answers: 1\n  plans_approved: 1\n  plans_rejected: 1\n"
                      "  tool_calls_rejected: 1\n  interruptions: 1\n", log)

    def test_metadata_and_cost(self):
        self.repo.export(self.repo.session("a").user("Go").claude("ok").claude("done"))
        log = self.repo.log()
        for expected in ('models: ["claude-opus-5-6"]', 'effort: "high"', "output: 2000", "cache_read: 200000",
                         "cost_usd_estimate: 0.104", "| **Estimated cost** | **$0.10** |",
                         "| Output | 2,000 | $0.04 |", "| Cache reads | 200,000 | $0.04 |"):
            self.assertIn(expected, log)

    def test_subagents_are_part_of_the_cost(self):
        s = self.repo.session("a").user("Go").claude("ok")
        sub = self.repo.session("sub", start="2030-01-01T10:00:00").claude("found it", model="claude-haiku-5-5")
        (transcript,) = self.repo.config.glob("projects/*/a.jsonl")
        folder = transcript.with_suffix("") / "subagents"
        folder.mkdir(parents=True)
        (self.repo.config / "projects" / transcript.parent.name / "sub.jsonl").rename(folder / "agent-1.jsonl")
        self.assertTrue(sub.entries)
        s.claude("done")
        self.repo.export(s)
        self.assertIn('models: ["claude-haiku-5-5", "claude-opus-5-6"]', self.repo.log())
        self.repo.commit(subject="With a subagent")
        self.assertEqual(self.repo.trailer("AI-Model"), ["claude-opus-5-6"])
        self.assertIn("subagent_api_calls: 1", self.repo.log())
