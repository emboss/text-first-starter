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

    def test_commands_recorded_as_system_entries_are_included(self):
        """Newer versions record local commands and their output outside of the user's messages."""
        s = self.repo.session("a").user("One").claude("ok")
        s.system_command("status", output="MY_TOKEN=hunter2secret\nAll \x1b[1mfine\x1b[0m").claude("not a reply to the command")
        self.repo.export(s.system_command("export", "notes.txt", output="\n".join(map(str, range(100)))))
        log = self.repo.log()
        self.assertRegex(log, r"### 🧑 User · \d\d:\d\d\n\n`/status`\n\n<details><summary>Output</summary>")
        self.assertIn("All fine", log)
        self.assertNotIn("hunter2", log)
        self.assertIn("`/export notes.txt`", log)
        self.assertIn("\n59\n… [truncated: 100 lines", log)
        self.assertIn("\nprompts: 1\n", log)
        self.assertNotIn("were left out", log)

    def test_commands_known_only_from_their_output_are_included(self):
        s = self.repo.session("a").user("One").claude("ok").system_command("clear").system_output("status", "All fine")
        s.system_output("export", "", args="MY_TOKEN=hunter2secret")
        s.command("review").system_output("review", "Reviewed")
        self.repo.export(s)
        log = self.repo.log()
        self.assertRegex(log, r"`/clear`\n\n### 🧑 User · \d\d:\d\d\n\n`/status`\n\n<details><summary>Output</summary>\n\n```\nAll fine")
        self.assertIn("`/export MY_TOKEN=", log)
        self.assertNotIn("hunter2", log)
        self.assertEqual(log.count("`/review`"), 1)
        self.assertIn("Reviewed", log)
        self.assertIn("\nprompts: 1\n", log)

    def test_unreadable_system_commands_are_reported(self):
        s = self.repo.session("a").user("One").claude("ok")
        for content in ("NEW SHAPE", "<command-message>NEW SHAPE</command-message>", []):
            s.add("system", subtype="local_command", content=content)
        self.repo.export(s)
        self.assertIn("`system/local_command without a known tag` (3×)", self.repo.log())
        self.assertNotIn("NEW SHAPE", self.repo.log())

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

    def test_long_output_is_cut_off(self):
        output = "\n".join(map(str, range(100)))
        self.repo.export(self.repo.session("a").user("Go").user("<bash-input>seq 100</bash-input>").user(f"<bash-stdout>{output}</bash-stdout>"))
        self.assertIn("\n59\n… [truncated: 100 lines / 289 chars in total]", self.repo.log())

    def test_secrets_are_masked_before_output_is_cut_off(self):
        """A key that starts before line 60 and ends after it used to be published in part."""
        key = "\n".join(["-----BEGIN RSA PRIVATE KEY-----", *(f"MIIKEYLINE{i}" for i in range(20)), "-----END RSA PRIVATE KEY-----"])
        output = "\n".join(f"line {i}" for i in range(50)) + "\n" + key
        s = self.repo.session("a").user("Go").user("<bash-input>cat key</bash-input>").user(f"<bash-stdout>{output}</bash-stdout>")
        self.repo.export(s.claude("After the key"))
        log = self.repo.log()
        self.assertIn("line 49", log)
        self.assertNotIn("KEYLINE", log)
        self.assertIn("After the key", log)

    def test_secrets_in_rejected_calls_are_masked_before_they_are_shortened(self):
        command = "x" * 70 + " MY_TOKEN=hunter2secret" + "y" * 50
        self.repo.export(self.repo.session("a").user("Go").tool("Bash", {"command": command}, REJECTED + "no", error=True))
        self.assertIn("rejected `Bash` xxx", self.repo.log())
        self.assertNotIn("hunter", self.repo.log())

    def test_thinking_is_left_out(self):
        s = self.repo.session("a").user("Go").claude([{"type": "thinking", "thinking": "THOUGHTS"}, {"type": "text", "text": "Reply"}])
        self.repo.export(s.claude([{"type": "thinking", "thinking": "MORE THOUGHTS"}]))
        self.assertIn("Reply", self.repo.log())
        self.assertNotIn("THOUGHTS", self.repo.log())

    def test_plans_are_kept_wherever_they_are_recorded(self):
        s = self.repo.session("a").user("Go")
        s.tool("ExitPlanMode", {}, "User has approved your plan.", {"plan": "1. From the result"})
        s.tool("ExitPlanMode", {}, REJECTED + "simpler please", error=True)
        s.claude([{"type": "tool_use", "id": "open", "name": "ExitPlanMode", "input": {"plan": "1. Never answered"}}])
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("**📋 Proposed plan**\n\n1. From the result\n\n### 🧑 User · approved the plan", log)
        self.assertRegex(log, r"\*\*📋 Proposed plan\*\*\n\n\*.*not recorded.*\*\n\n### 🧑 User · rejected the plan\n\nsimpler please")
        self.assertIn("**📋 Proposed plan**\n\n1. Never answered", log)

    def test_questions_without_an_answer_are_kept(self):
        def ask(text):
            return {"questions": [{"question": text, "options": [{"label": "SQLite"}, {"label": "Postgres"}]}]}
        s = self.repo.session("a").user("Go").tool("AskUserQuestion", ask("Which DB?"), REJECTED + "you decide", error=True)
        s.claude([{"type": "tool_use", "id": "open", "name": "AskUserQuestion", "input": ask("Which cache?")}])
        self.repo.export(s)
        log = self.repo.log()
        self.assertIn("**Which DB?**\n\n- Options: SQLite · Postgres\n- Answer: **(no answer)**\n\n"
                      "### 🧑 User · rejected `AskUserQuestion`\n\nyou decide", log)
        self.assertIn("**Which cache?**\n\n- Options: SQLite · Postgres\n- Answer: **(no answer)**", log)

    def test_invalid_calls_never_reached_the_user(self):
        error = "<tool_use_error>InputValidationError: ...</tool_use_error>"
        s = self.repo.session("a").user("Go").tool("AskUserQuestion", {"questions": "INVALID"}, error, error=True)
        s.tool("ExitPlanMode", {"plan": "INVALID"}, error, error=True).claude("Done")
        self.repo.export(s)
        self.assertIn("Done", self.repo.log())
        self.assertNotIn("INVALID", self.repo.log())
        self.assertNotIn("Proposed plan", self.repo.log())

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
