"""What only Copilot records: questions, plan reviews, denials, injected messages and its own charges."""

import unittest

from .helpers import RepoTestCase
from clients.copilot import counts, price

FORM = {"type": "object", "properties": {"db": {"type": "string", "title": "Database",
                                                "oneOf": [{"const": "sqlite", "title": "SQLite"},
                                                          {"const": "pg", "title": "Postgres"}]}}}
QUESTION = {"message": "Which database?", "requestedSchema": FORM}


class CopilotTest(RepoTestCase):
    client = "copilot"

    def log(self, session):
        self.repo.export(session)
        return self.repo.log()

    def start(self, prompt="Go"):
        return self.repo.session("a").user(prompt)

    def answer(self, actor="human_response", **response):
        response = {"responseKind": "ask_user", **QUESTION, "content": {"db": "sqlite"}, **response}
        return self.log(self.start().respond("ask_user", QUESTION, response, actor))

    def test_question_and_answer(self):
        log = self.answer()
        self.assertIn("Which database?", log)
        self.assertIn("answered Copilot's question\n\n**Database**\n\n- Options: SQLite · Postgres\n"
                      "- Answer: **SQLite**", log)
        self.assertIn("answers: 1", log)

    def test_declined_question_still_shows_the_options(self):
        log = self.answer(content={}, action="decline")
        self.assertIn("- Options: SQLite · Postgres", log)
        self.assertIn("declined to answer Copilot's question", log)
        self.assertNotIn("answers: 1", log)

    def test_automatic_answer_is_not_a_user_decision(self):
        log = self.answer(actor="host_automation")
        self.assertIn("Answered automatically, not by the user.", log)
        self.assertIn("answers: 0", log)

    def test_question_without_a_recorded_response(self):
        log = self.log(self.start().tool("ask_user", QUESTION, "User responded: db=sqlite"))
        self.assertIn("*Recorded result:* User responded: db=sqlite", log)
        self.assertIn("answers: 0", log)
        self.assertIn("has no recorded response", log)

    def test_plan_review(self):
        for approved, expected in ((True, "approved the plan"), (False, "rejected the plan")):
            with self.subTest(approved=approved):
                repo = self.make_repo()
                response = {"responseKind": "exit_plan_mode", "planContent": "# The full plan", "approved": approved,
                            "feedback": "Smaller steps"}
                repo.export(repo.session("a").user("Go").respond("exit_plan_mode", {"summary": "Short"}, response))
                self.assertIn("**📋 Proposed plan**\n\n# The full plan", repo.log())
                self.assertIn(f"{expected}\n\nSmaller steps", repo.log())

    def test_denied_tool_call(self):
        s = self.start()
        call = s.call("bash", {"command": "rm -rf build"})
        s.add("permission.completed", toolCallId=call, decisionSource="human_response",
              result={"kind": "denied-interactively-by-user", "feedback": "Keep it"})
        log = self.log(s.done(call, "denied", error=True))
        self.assertIn("rejected `bash` rm -rf build\n\nKeep it", log)
        self.assertIn("tool_calls_rejected: 1", log)

    def test_denial_by_policy_is_not_a_user_decision(self):
        s = self.start()
        call = s.call("bash", {"command": "ls"})
        s.add("permission.completed", toolCallId=call, decisionSource="host_policy",
              result={"kind": "denied-by-rules"})
        self.assertIn("tool_calls_rejected: 0", self.log(s.done(call, error=True).assistant("ok")))

    def test_final_summary_of_autopilot_is_shown(self):
        self.assertIn("All done.", self.log(self.start().tool("task_complete", {"summary": "All done."})))

    def test_only_what_the_user_typed_is_theirs(self):
        s = self.start("Typed").assistant("ok")
        s.user("SKILL INSTRUCTIONS", source="skill-pdf").user("AGENT MESSAGE", source="agent-x")
        s.user("CONTINUE", isAutopilotContinuation=True)
        log = self.log(s.assistant("Done"))
        for text in ("SKILL INSTRUCTIONS", "AGENT MESSAGE", "CONTINUE"):
            self.assertNotIn(text, log)
        self.assertIn("\nprompts: 1\n", log)

    def test_message_as_displayed_with_attachments_and_queueing(self):
        files = [{"type": "file", "path": "/x/a.py", "displayName": "a.py"},
                 {"type": "blob", "mimeType": "image/png", "data": "IMAGEDATA"}]
        s = self.start().assistant("ok").user("And this", transformedContent="<context>HIDDEN</context>",
                                             attachments=files, delivery="steering")
        log = self.log(s.assistant("ok"))
        self.assertIn("sent while Copilot was working\n\nAnd this\n\n*[image]*\n\n*Attached: `a.py`*", log)
        self.assertNotIn("HIDDEN", log)
        self.assertNotIn("IMAGEDATA", log)

    def test_skill_started_in_other_words_is_left_out(self):
        s = self.start("Work").assistant("ok").user("Commit with the skill")
        s.add("skill.invoked", name="ai-commit", trigger="agent-invoked").assistant("SKILL TURN")
        log = self.log(s)
        self.assertNotIn("Commit with the skill", log)
        self.assertNotIn("SKILL TURN", log)

    def test_interruption(self):
        log = self.log(self.start().assistant("Working").add("abort", reason="user_initiated"))
        self.assertIn("interrupted Copilot", log)

    def test_subagents_count_but_are_not_shown(self):
        log = self.log(self.start().assistant("SUBAGENT TEXT", agent="x").assistant("ok"))
        self.assertNotIn("SUBAGENT TEXT", log)
        self.assertIn("\nsubagent_api_calls: 1\n", log)

    def test_compaction_is_marked_and_charged(self):
        used = {"model": "claude-opus-5-6", "inputTokens": 500, "outputTokens": 500}
        s = self.start().assistant("ok").add("session.compaction_complete", success=True, compactionTokensUsed=used,
                                             summaryContent="SUMMARY")
        log = self.log(s.assistant("ok"))
        self.assertIn("Context was compacted here.", log)
        self.assertIn("\napi_calls: 3\n", log)
        self.assertNotIn("SUMMARY", log)
        # The compaction has no charge, so the total is not the whole truth.
        self.assertIn("(unpriced usage: claude-opus-5-6)", log)


class CopilotCostTest(unittest.TestCase):
    USAGE = {"inputTokens": 3000, "outputTokens": 10, "cacheReadTokens": 1000, "cacheWriteTokens": 1000,
             "copilotUsage": {"tokenDetails": [
                 {"tokenType": "input", "tokenCount": 1000, "costPerBatch": 4e11, "batchSize": 1_000_000},
                 {"tokenType": "output", "tokenCount": 10, "costPerBatch": 0, "batchSize": 1_000_000}]}}

    def test_recorded_charge_and_exclusive_categories(self):
        found = counts(self.USAGE)
        self.assertEqual((found["input"], found["cache_read"], found["cache_write"]), (1000, 1000, 1000))
        # 1000 tokens at 400 credits per million = 0.4 credits of $0.01, given per million like the other clients
        self.assertEqual(price(found, {"ai_credit_usd": 0.01})["input"], 4000)

    def test_incomplete_or_unknown_charges_are_not_guessed(self):
        unknown = {"tokenDetails": [{"tokenType": "audio", "tokenCount": 1, "costPerBatch": 1, "batchSize": 1}]}
        for change in ({"aiCreditsStatus": "partial"}, {"copilotUsage": unknown}, {"copilotUsage": {}}):
            with self.subTest(change=change):
                self.assertIsNone(price(counts({**self.USAGE, **change}), {"ai_credit_usd": 0.01}))

    def test_inconsistent_token_counts(self):
        self.assertIsNone(counts({**self.USAGE, "inputTokens": 100}))


if __name__ == "__main__":
    unittest.main()
