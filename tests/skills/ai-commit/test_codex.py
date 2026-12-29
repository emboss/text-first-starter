"""Codex rollout details not covered by the shared export and commit tests."""

import json
import sys
import unittest

from .helpers import EXPORT, RepoTestCase
from clients.codex import patched, readable


class CodexRolloutTest(RepoTestCase):
    client = "codex"

    def test_completed_items_and_injected_context(self):
        s = self.repo.session("a")
        s.response("message", role="user", content=[{"type": "input_text", "text": "PRIVATE CONTEXT"}])
        s.response("message", role="developer", content="PRIVATE instructions")
        s.response("reasoning", encrypted_content="PRIVATE reasoning")
        s.user("Go").item("UserMessage", content=[{"type": "text", "text": "Go"}])
        s.assistant("First reply").item("AgentMessage", content=[{"type": "Text", "text": "First reply"}])
        s.item("UserMessage", content=[{"type": "text", "text": "Second prompt"}])
        s.item("Plan", text="Proposed steps")
        s.event("turn_aborted", reason="interrupted")
        s.add("compacted", message="PRIVATE summary")
        s.item("UserMessage", content=[{"type": "text", "text": "[$ai-commit](path) current"}])
        s.item("AgentMessage", content=[{"type": "Text", "text": "SKILL TURN"}]).usage()
        log = self.repo.export(s, "--dry-run")
        self.assertEqual(log.count("First reply"), 1)
        for text in ("prompts: 2", "Second prompt", "Proposed steps", "interrupted Codex",
                     "Context was compacted", "output: 1000", 'codex_version: "0.180.0"'):
            self.assertIn(text, log)
        for text in ("PRIVATE", "ai-commit", "SKILL TURN"):
            self.assertNotIn(text, log)

    def test_role_only_and_literal_skill_mention(self):
        s = self.repo.session("a")
        s.response("message", role="user", content="# AGENTS.md instructions for PRIVATE")
        s.response("message", role="user", content="Explain $ai-commit")
        s.response("message", role="assistant", content="This is a reply")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("This is a reply", log)
        self.assertIn("Explain $ai-commit", log)
        self.assertNotIn("PRIVATE", log)
        self.assertIn("tokens: null", log)
        self.assertIn("cost_usd_estimate: null", log)

    def test_legacy_token_snapshots_and_resume(self):
        def snapshot(total):
            usage = dict(input_tokens=100, cached_input_tokens=80, output_tokens=10, reasoning_output_tokens=3)
            return s.event("token_count", info={"last_token_usage": usage,
                           "total_token_usage": {k: v * total for k, v in usage.items()}})
        s = self.repo.session("a").user("First")
        snapshot(1)
        snapshot(1)
        s.event("token_count", info=None).user("$ai-commit")
        snapshot(2)
        self.repo.export(s)
        log = self.repo.log()
        for value in ("input: 20", "output: 10", "cache_read: 80", "api_calls: 1"):
            self.assertIn(value, log)
        self.repo.commit(subject="First")
        s.user("After").event("agent_message", message="Done")
        snapshot(3)
        self.assertIn("output: 10", self.repo.export(s, "--dry-run"))

    def test_repeated_exchange_across_formats_is_two_turns(self):
        s = self.repo.session("a").user("Continue").assistant("Done")
        s.context().item("UserMessage", content=[{"type": "text", "text": "Continue"}])
        s.item("AgentMessage", content=[{"type": "Text", "text": "Done"}]).usage()
        log = self.repo.export(s, "--dry-run")
        self.assertEqual(log.count("Continue"), 2)
        self.assertEqual(log.count("Done"), 2)
        self.assertIn("prompts: 2", log)
        self.assertIn("output: 2000", log)

    def test_same_reply_in_raw_and_legacy_turns_is_kept(self):
        s = self.repo.session("a").response("message", role="user", content="First")
        s.response("message", role="assistant", content="Same reply").usage()
        s.context().user("Second").assistant("Same reply")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("First", log)
        self.assertEqual(log.count("Same reply"), 2)

    def test_unconfirmed_context_before_first_turn_is_excluded(self):
        s = self.repo.session("a").response("message", role="user", content="PRIVATE CONTEXT")
        s.context().user("Real prompt").assistant("ok")
        log = self.repo.export(s, "--dry-run")
        self.assertNotIn("PRIVATE CONTEXT", log)
        self.assertIn("Real prompt", log)
        self.assertIn("prompts: 1", log)

    def test_legacy_usage_without_assistant_text_before_new_prompt(self):
        s = self.repo.session("a").user("First")
        old = dict(input_tokens=100, output_tokens=40)
        s.event("token_count", info={"total_token_usage": old, "last_token_usage": old})
        s.user("Second").usage(input_tokens=200, cached_input_tokens=0, output_tokens=60)
        log = self.repo.export(s, "--dry-run")
        self.assertIn("api_calls: 2", log)
        self.assertIn("input: 300", log)
        self.assertIn("output: 100", log)

    def test_usage_across_legacy_and_modern_turns(self):
        for turn_id in ("new", None):
            with self.subTest(turn_id=turn_id):
                s = self.repo.session(turn_id or "untagged").user("First").event("agent_message", message="Legacy")
                old = dict(input_tokens=100, output_tokens=40)
                s.event("token_count", info={"total_token_usage": old, "last_token_usage": old})
                s.add("turn_context", turn_id=turn_id, model="gpt-5.3-codex", effort="high")
                s.item("UserMessage", content=[{"type": "text", "text": "Second"}])
                s.item("AgentMessage", content=[{"type": "Text", "text": "Modern"}])
                new = dict(input_tokens=200, output_tokens=60)
                s.add("token_usage_record", turn_id=turn_id, response_id="modern", usage=new)
                s.event("token_count", info={"total_token_usage": dict(input_tokens=300, output_tokens=100),
                                             "last_token_usage": new})
                log = self.repo.export(s, "--current-only", "--dry-run")
                self.assertIn("api_calls: 2", log)
                self.assertIn("input: 300", log)
                self.assertIn("output: 100", log)
                self.assertIn("cost_usd_estimate: 0.0019", log)

    def test_overlapping_accounting_and_model_change(self):
        s = self.repo.session("a").user("Go").assistant("ok")
        row = s.entries[-1]["payload"]
        s.add("token_usage_record", **row)
        s.event("token_count", info={"total_token_usage": row["usage"], "last_token_usage": row["usage"]})
        s.context("unknown-model", "medium").user("Again").assistant("done")
        log = self.repo.export(s, "--dry-run")
        for value in ("output: 2000", 'effort: "high, medium"', 'cost_unpriced_models: ["unknown-model"]',
                      "api_calls: 2", "input: 2000"):
            self.assertIn(value, log)

    def test_patch_and_answers(self):
        s = self.repo.session("a").user("Go")
        s.response("custom_tool_call", name="apply_patch", call_id="abc",
                   input="*** Begin Patch\n*** Update File: x\n+password: hunter2secret\n*** End Patch")
        s.response("custom_tool_call_output", call_id="abc", output="Patch output")
        s.event("patch_apply_end", call_id="abc", status="declined")
        s.tool("request_user_input", {"questions": []}, json.dumps({"answers": {"q": {"answers": ["Kotlin"]}}}))
        log = self.repo.export(s, "--dry-run")
        for value in ("hunter2secret", "Patch output"):
            self.assertNotIn(value, log)
        for value in ("tool_calls: 2", "answers: 1", "Kotlin", "tool_calls_rejected: 1", "rejected `apply_patch` x"):
            self.assertIn(value, log)

    def test_rejected_calls_are_named(self):
        s = self.repo.session("a").user("Go")
        s.response("function_call", call_id="a", name="exec_command", arguments='{"cmd": "rm x"}')
        s.response("function_call_output", call_id="a", output="rejected", status="declined")
        s.patch("a.txt", status="declined", type="update", unified_diff="DIFF")
        s.item("CommandExecution", id="c", command="rm y", status="declined")
        s.exec('await tools.exec_command({cmd: "rm z"});', status="declined")
        log = self.repo.export(s, "--dry-run")
        for text in ("`exec_command` rm x", "`apply_patch` a.txt", "`CommandExecution` rm y", "`exec` rm z"):
            self.assertRegex(log, rf"### 🧑 User · \d\d:\d\d · rejected {text}\n")
        self.assertIn("tool_calls_rejected: 4", log)
        self.assertIn("tool_calls: 4", log)
        self.assertNotIn("DIFF", log)

    def test_rejected_command_arguments_are_readable(self):
        s = self.repo.session("a").user("Go")
        s.item("CommandExecution", id="a", command=["/bin/bash", "-lc", "rm y\necho HIDDEN"], status="declined")
        s.item("CommandExecution", id="b", command=["git", "switch", "main"], status="declined")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("rejected `CommandExecution` rm y\n", log)
        self.assertIn("rejected `CommandExecution` git switch main\n", log)
        self.assertNotIn("HIDDEN", log)

    def test_rejected_exec_scripts_show_only_commands_or_files(self):
        s = self.repo.session("a").user("Go")
        for script in ('await tools.exec_command({cmd: "MY_TOKEN=hunter2secret ./run"});',
                       'await tools.apply_patch("*** Begin Patch\\n*** Update File: a.txt\\n+HIDDEN\\n*** End Patch");',
                       'text(await tools.web__run({search_query: [{q: "HIDDEN"}]}));',
                       'const a = {password: "examplepassword\\nsecondsecret", label: "x"};'):
            s.exec(script, status="declined")
        log = self.repo.export(s, "--dry-run")
        self.assertEqual(log.count("rejected `exec`\n"), 2)
        self.assertIn("rejected `exec` a.txt\n", log)
        self.assertIn("MY_TOKEN=[REDACTED]", log)
        for value in ("hunter2secret", "examplepassword", "secondsecret", "const a", "tools.", "HIDDEN"):
            self.assertNotIn(value, log)

    def test_rejected_multiline_command_is_masked_before_shortening(self):
        s = self.repo.session("a").user("Go")
        command = 'echo "password: `firstsecret\n' + 'x\n' * 70 + 'lastsecret`"'
        s.exec("await tools.exec_command({cmd: " + json.dumps(command) + "});", status="declined")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("[REDACTED]", log)
        self.assertNotIn("firstsecret", log)

    def test_answers_in_text_blocks(self):
        s = self.repo.session("a").user("Go")
        questions = [{"id": "db", "question": "Which DB?", "options": [{"label": "SQLite"}]}]
        answer = json.dumps({"answers": {"db": {"answers": ["SQLite"]}}})
        s.tool("request_user_input", {"questions": questions}, [{"type": "input_text", "text": answer}])
        log = self.repo.export(s, "--dry-run")
        self.assertIn("**Which DB?**\n\n- Options: SQLite\n- Answer: **SQLite**", log)
        self.assertEqual(log.count("Which DB?"), 1)
        self.assertIn("answers: 1", log)
        self.assertNotIn("no readable answer", log)

    def test_public_messages_from_tools_are_kept_once_per_occurrence(self):
        s = self.repo.session("a").user("Go")

        def send(message):
            s.tool("send_message_to_user_async", {"message": message}, '{"accepted":true}')

        send("First update")
        send("Second update")
        s.assistant("Second update")
        s.item("AgentMessage", content=[{"type": "Text", "text": "Second update"}])
        send("Second update")
        s.context().user("Again").assistant("First update")
        send("Final update MY_TOKEN=hunter2secret")
        log = self.repo.export(s, "--dry-run")
        self.assertEqual(log.count("First update"), 2)
        self.assertEqual(log.count("Second update"), 2)
        self.assertIn("First update\n\nSecond update", log)
        self.assertIn("Final update MY_TOKEN=[REDACTED]", log)
        self.assertIn("tool_calls: 4", log)
        for text in ("hunter2secret", "accepted", "send_message_to_user_async"):
            self.assertNotIn(text, log.split("## Conversation")[1])

    def test_completed_items_keep_messages_and_answers(self):
        s = self.repo.session("a").user("Go")
        s.item("DynamicToolCall", id="a", tool="send_message_to_user_async",
               arguments={"message": "Public update"}, result={"accepted": True})
        s.item("DynamicToolCall", id="b", tool="request_user_input",
               arguments={"questions": [{"id": "q", "question": "Which size?"}]},
               result=[{"type": "output_text", "text": '{"answers":'},
                       {"type": "output_text", "text": '{"q":{"answers":["Small"]}}}'}])
        s.item("WebSearch", id="c", query="PRIVATE QUERY", results=["PRIVATE RESULT"])
        log = self.repo.export(s.assistant("Done"), "--dry-run")
        self.assertIn("Public update", log)
        self.assertIn("**Which size?**\n\n- Answer: **Small**", log)
        self.assertIn("tool_calls: 3", log)
        self.assertNotIn("PRIVATE", log)

    def test_failed_messages_are_left_out(self):
        s = self.repo.session("a").user("Go")
        s.tool("send_message_to_user_async", {"message": "NOT ACCEPTED"}, '{"accepted":false}')
        s.response("function_call", call_id="a", name="send_message_to_user_async", arguments='{"message":"FAILED"}')
        s.response("function_call_output", call_id="a", status="failed", output="tool error")
        log = self.repo.export(s.assistant("Done"), "--dry-run")
        for text in ("NOT ACCEPTED", "FAILED", "tool error"):
            self.assertNotIn(text, log)

    def test_questions_without_an_answer_are_kept(self):
        s = self.repo.session("a").user("Go").ask("Which DB?", "SQLite", "Postgres").ask("Which cache?")
        questions = [{"id": "1", "question": "Which color?", "options": [{"label": "Red"}]}, {"id": "2", "question": "Which size?"}]
        s.tool("request_user_input", {"questions": questions}, json.dumps({"answers": {"2": {"answers": ["Small"]}}}))
        s.reply("Which cache?", "Redis").assistant("ok")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("**Which DB?**\n\n- Options: SQLite · Postgres\n- Answer: **(no answer)**", log)
        self.assertIn("**Which color?**\n\n- Options: Red\n- Answer: **(no answer)**", log)
        self.assertIn("**Which size?**\n\n- Answer: **Small**", log)
        self.assertIn("**Which cache?**\n\n- Answer: **Redis**", log)
        for question in ("Which DB?", "Which color?", "Which size?", "Which cache?"):
            self.assertEqual(log.count(question), 1, question)
        self.assertIn("answers: 2", log)

    def test_question_with_an_unreadable_result_is_reported(self):
        s = self.repo.session("a").user("Go").tool("request_user_input", {"questions": [{"id": "1", "question": "Sure?"}]}, "NEW FORMAT")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("**Sure?**", log)
        self.assertIn("no readable answer", log)

    def test_async_answers_are_decisions(self):
        s = self.repo.session("a").user("Go").ask("Which DB?", "SQLite", "Postgres").assistant("Meanwhile")
        s.reply("Which DB?", "SQLite").assistant("Using SQLite")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("answered Codex's question\n\n**Which DB?**\n\n- Options: SQLite · Postgres\n- Answer: **SQLite**", log)
        for value in ("prompts: 1", "answers: 1", "Using SQLite"):
            self.assertIn(value, log)
        self.assertNotIn("question_reply", log)

    def test_new_work_after_only_an_answer_is_exported(self):
        s = self.repo.session("a").user("Go").ask("Which DB?").assistant("Waiting")
        self.repo.export(s)
        self.repo.commit(subject="One")
        s.reply("Which DB?", "SQLite").assistant("Using SQLite")
        self.assertIn("Using SQLite", self.repo.export(s, "--dry-run"))

    def test_answers_to_the_skill_itself_are_left_out(self):
        s = self.repo.session("a").user("Go").assistant("Done").user("$ai-commit mesage").ask("Did you mean message?")
        s.reply("Did you mean message?", "Yes").assistant("SKILL TURN")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("answers: 0", log)
        self.assertNotIn("SKILL TURN", log)

    def test_unreadable_reply_is_kept_as_a_prompt(self):
        s = self.repo.session("a").user("<send_user_message_question_reply>UNKNOWN FORMAT</send_user_message_question_reply>")
        self.assertIn("UNKNOWN FORMAT", self.repo.export(s.assistant("ok"), "--dry-run"))

    def test_subagent_in_another_folder_counts(self):
        s = self.repo.session("a").user("Parent").assistant("done")
        self.repo.session("child", cwd=self.repo.path.parent, parent_thread_id="a").user("INTERNAL").assistant("ok")
        self.assertIn("subagent_api_calls: 1", self.repo.export(s, "--dry-run"))

    def test_subagent_is_usage_only(self):
        s = self.repo.session("a").user("Parent").assistant("done")
        self.repo.session("child", source={"subagent": {"thread_spawn": {"parent_thread_id": "a"}}}).user(
            "INTERNAL").assistant("Subagent reply")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("subagent_api_calls: 1", log)
        self.assertIn("output: 2000", log)
        self.assertNotIn("Subagent reply", log)
        self.assertNotIn("INTERNAL", log)

    def test_bad_current_does_not_replace_prepared_log(self):
        self.repo.export(self.repo.session("a").user("Ready").assistant("ok"))
        log = self.repo.log()
        self.repo.session("bad").path.write_text("{bad")
        r = self.repo.run(sys.executable, EXPORT, "--client", "codex", "--session", "bad", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(log, self.repo.log())

    def test_incomplete_tail_and_compressed_file_reported(self):
        s = self.repo.session("a").user("Ready").assistant("ok")
        with s.path.open("a") as f:
            f.write("{partial")
        s.path.with_suffix(".jsonl.zst").touch()
        log = self.repo.export(s, "--dry-run")
        self.assertIn("incomplete Codex records", log)
        self.assertIn("Compressed Codex", log)
        self.assertIn("Ready", log)

    def test_independent_simultaneous_identical_prompts(self):
        self.repo.session("a").user("Go").assistant("alpha")
        b = self.repo.session("b").user("Go").assistant("beta")
        log = self.repo.export(b, "--dry-run")
        self.assertIn("prompts: 2", log)
        self.assertIn("alpha", log)
        self.assertIn("beta", log)

    def test_fork_excludes_inherited_history_even_if_parent_ignored(self):
        self.repo.session("a").user("INHERITED").assistant("Old reply")
        s = self.repo.session("b", forked_from_id="a").user("INHERITED").assistant("Old reply")
        s.user("New work").assistant("New reply")
        folder = self.repo.path / ".git/ai-log"
        folder.mkdir()
        (folder / "ignore-sessions.txt").write_text("a\n")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("New reply", log)
        self.assertNotIn("INHERITED", log)

    def test_upgraded_thread_keeps_older_messages(self):
        s = self.repo.session("a").user("First prompt").assistant("Original reply")
        s.context().item("UserMessage", content=[{"type": "text", "text": "Second prompt"}])
        s.item("AgentMessage", content=[{"type": "Text", "text": "Later reply"}]).usage()
        log = self.repo.export(s, "--dry-run")
        for text in ("First prompt", "Original reply", "Second prompt", "Later reply", "prompts: 2", "output: 2000"):
            self.assertIn(text, log)

    def test_declined_patch_does_not_invalidate_successful_add(self):
        s = self.repo.session("a").user("Go").write("a.txt", "ok\n")
        s.response("custom_tool_call", name="apply_patch", call_id="abc",
                   input="*** Begin Patch\n*** Update File: a.txt\n+change\n*** End Patch")
        s.event("patch_apply_end", call_id="abc", status="declined")
        self.repo.write("a.txt", "ok\n")
        self.repo.export(s)
        self.repo.git("add", "a.txt")
        self.repo.commit(subject="Declined")
        self.assertTrue(self.repo.trailer("Human-Edits")[0].startswith("none "))

    def test_metadata_is_cleaned_before_trailers_and_front_matter(self):
        s = self.repo.session("a").context("sk-" + "secret" * 6).user("Go").assistant("ok")
        out = self.repo.export(s)
        self.repo.commit(subject="Clean")
        for value in (out, self.repo.log(), self.repo.message()):
            self.assertNotIn("secretsecret", value)

    def test_only_completed_tool_result_and_call_are_paired(self):
        s = self.repo.session("a").user("Go")
        s.item("CommandExecution", id="a", command="echo synthetic", aggregated_output="success")
        s.item("FileChange", id="b", status="completed", changes={"a.txt": {"type": "add", "content": "added"}})
        log = self.repo.export(s, "--dry-run")
        self.assertIn("tool_calls: 2", log)
        for value in ("echo synthetic", "success", "added"):
            self.assertNotIn(value, log)

    def test_skill_with_args_does_not_hide_unrelated_prompt(self):
        s = self.repo.session("a").user("Question").assistant("Response").ai_commit()
        s.user("Additional request").assistant("Additional reply")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("Additional request", log)
        self.assertNotIn("SKILL TURN", log)
        self.assertIn("output: 2000", log)

    def test_analysis_and_internal_messages_excluded(self):
        s = self.repo.session("a").user("Go")
        s.response("message", role="assistant", phase="analysis", content="PRIVATE")
        s.response("message", role="assistant", phase="commentary", content="Working")
        s.response("message", role="assistant", phase="final_answer", content="Done")
        log = self.repo.export(s, "--dry-run")
        self.assertIn("Working", log)
        self.assertIn("Done", log)
        self.assertNotIn("PRIVATE", log)

    def test_repeated_last_only_snapshot_is_not_double_charged(self):
        s = self.repo.session("a").user("Go")
        info = {"last_token_usage": {"input_tokens": 200, "output_tokens": 100}}
        s.event("token_count", info=info).event("token_count", info=info)
        log = self.repo.export(s, "--dry-run")
        self.assertIn("output: 100", log)
        self.assertIn("incomplete", log)

    def test_child_ordinals_are_local_to_each_thread(self):
        s = self.repo.session("a").user("Root").assistant("Done")
        child = self.repo.session("b", parent_thread_id="a", subagent_history_start_ordinal=1)
        child.user("Child").assistant("Done")
        for thread in (s, child):
            thread.path.write_text("".join(json.dumps(dict(row, ordinal=i)) + "\n"
                                           for i, row in enumerate(thread.entries)))
        log = self.repo.export(s, "--dry-run")
        self.assertIn("subagent_api_calls: 1", log)
        self.assertIn("output: 2000", log)

    def test_recorded_decline_is_different_from_tool_failure(self):
        s = self.repo.session("a").user("Go")
        for call, status in [("a", "declined"), ("b", "failed")]:
            s.response("function_call", call_id=call, name="exec_command", arguments='{"cmd":"false"}')
            s.response("function_call_output", call_id=call, output="Failed", status=status)
        self.assertIn("tool_calls_rejected: 1", self.repo.export(s, "--dry-run"))


class ReadableTest(unittest.TestCase):
    def test_multiline_strings_become_template_literals(self):
        for script, expected in [
            ('f({"cmd": "cat <<EOF\\nprice: `${x}`\\nEOF", workdir: "/"});', 'f({"cmd": `cat <<EOF\nprice: \\`\\${x}\\`\nEOF`, workdir: "/"});'),
            ('// it\'s "quoted\ntext(\'"\');\nf("a\\nb");', '// it\'s "quoted\ntext(\'"\');\nf(`a\nb`);'),
            ("text(1);", "text(1);"),
        ]:
            with self.subTest(script=script):
                self.assertEqual(readable(script), expected)


class PatchedTest(unittest.TestCase):
    """Following a file through the diffs Codex records."""

    def test_hunks(self):
        for text, diff, expected in [
            ("a\nb\nc\n", "@@ -2 +2 @@\n-b\n+B\n", "a\nB\nc\n"),
            ("a\nb\nc\n", "@@ -1,0 +2 @@\n+new\n", "a\nnew\nb\nc\n"),
            ("", "@@ -0,0 +1,2 @@\n+a\n+b\n", "a\nb\n"),
            ("a\nb\nc\nd\n", "@@ -1 +1,2 @@\n-a\n+A\n+x\n@@ -4 +5 @@\n-d\n+D\n", "A\nx\nb\nc\nD\n"),
            ("a\nb", "@@ -2 +2 @@\n-b\n\\ No newline at end of file\n+c\n", "a\nc\n"),
            ("a\n", "@@ -1 +1 @@\n-a\n+b\n\\ No newline at end of file\n", "b"),
            ("--x\n", "--- a\n+++ a\n@@ -1 +1 @@\n---x\n+++y\n", "++y\n"),       # content that looks like a header
            ("a\fb\nc\n", "@@ -2 +2 @@\n-c\n+C\n", "a\fb\nC\n"),           # only \\n separates lines
            ("human\na\nb\n", "@@ -1,2 +1,2 @@\n a\n-b\n+B\n", "human\na\nB\n"),  # lines moved
        ]:
            with self.subTest(diff=diff):
                self.assertEqual(patched(text, diff), expected)

    def test_invalid_or_ambiguous_hunk_at_expected_position(self):
        for diff in ("@@ -1 +1 @@\n-a\n+b\n",  # both lines match, including the first
                     "@@ -1,2 +1,2 @@\n-a\n+a\n",  # incomplete counts
                     "@@ -1,2 +1,2 @@\n a\n-a\n",  # missing addition
                     "@@ -1 +1 @@\n",
                     "@@ -1 +1 @@\n\\ No newline at end of file\n-a\n+b\n",
                     "@@ -1,2 +1,2 @@\n a\n-a\n+b\n@@ -3 +3 @@\n"):
            with self.subTest(diff=diff):
                self.assertIsNone(patched("a\na\n", diff))

    def test_no_guessing(self):
        for text, diff in [("a\n", ""), ("a\n", "@@ ..."), ("a\n", "@@ -1 +1 @@\n-x\n+y\n"),
                           ("h\na\na\n", "@@ -1 +1 @@\n-a\n+b\n"),  # fits in two places
                           ("a\n", "@@ -5,0 +6 @@\n+x\n")]:
            with self.subTest(diff=diff):
                self.assertIsNone(patched(text, diff))


if __name__ == "__main__":
    unittest.main()
