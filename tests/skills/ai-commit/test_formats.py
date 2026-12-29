"""Noticing that a client changed its transcript format, during an export and with check_formats.py."""

import json
import sys
import unittest

from .helpers import EXPORT, TEMPLATE, RepoTestCase
from check_formats import VARIANTS, mask, matches
from clients import CLIENTS
from transcript import type_name

CHECK = ".ai-commit/check_formats.py"
PRIVATE = "Private words"


class ReaderRulesTest(unittest.TestCase):
    def test_a_type_is_either_used_or_ignored(self):
        for client, module in CLIENTS.items():
            self.assertFalse(module.USED & module.IGNORED, client)

    def test_snapshot_only_describes_types_the_readers_use(self):
        snapshot = json.loads((TEMPLATE / ".ai-commit/formats.json").read_text(encoding="utf-8"))
        self.assertEqual(set(snapshot), set(CLIENTS))
        for client, known in snapshot.items():
            self.assertLessEqual(set(known["types"]), CLIENTS[client].USED)

    def test_names_that_could_be_content_are_not_published(self):
        self.assertEqual(type_name("item", "Plan:x"), "item/Plan:x")
        for name in (PRIVATE, "a`b", "x" * 61, "", None, 5, {}):
            self.assertEqual(type_name("item", name), "item/?")


class FormatTests:
    """Scenarios for every client. `add_unknown` writes a record type that doesn't exist."""

    def note(self, log):
        """The front matter line with the notes."""
        return next(line for line in log.splitlines() if line.startswith("notes: "))

    def test_unknown_types_are_named(self):
        s = self.add_unknown(self.add_unknown(self.repo.session("a").user("Go").assistant("ok")))
        out = self.repo.export(s)
        expected = f"Unknown {self.name} entries were left out: `{self.unknown}` (2×), version {self.version}."
        self.assertIn(expected, out)
        self.assertIn(expected, self.note(self.repo.log()))
        self.assertIn("check_formats.py", out)
        self.assertNotIn("check_formats.py", self.repo.log())
        self.assertNotIn(PRIVATE, out + self.repo.log())
        self.assertNotIn("(partial)", self.repo.log())  # although the name contains "token"

    def test_known_types_cause_no_note(self):
        out = self.repo.export(self.repo.session("a").user("Go").assistant("ok").tool("Bash", {"command": "ls"}).ai_commit())
        self.assertIn("notes: []", self.repo.log())
        self.assertNotIn("check_formats.py", out)

    def test_each_unknown_entry_is_reported_only_once(self):
        s = self.add_unknown(self.repo.session("a").user("Go")).assistant("ok")
        self.repo.export(s)
        self.repo.commit(subject="One")
        self.repo.export(s.user("More").assistant("ok"))
        self.assertIn("notes: []", self.repo.log_files()[-1].read_text(encoding="utf-8"))

    def test_unknown_entries_of_sessions_without_new_conversation_are_not_reported(self):
        old = self.add_unknown(self.repo.session("old", start="2020-01-01T10:00:00").user("Old").assistant("ok"))
        with self.path(old).open("a", encoding="utf-8") as f:
            f.write("{broken\n")
        s = self.repo.session("a", start="2020-01-01T12:00:00").user("Go").assistant("ok")
        self.repo.export(s)
        self.assertIn("malformed", self.note(self.repo.log()))
        self.repo.commit(subject="One")
        self.repo.export(s.user("More").assistant("ok"))
        self.assertIn("notes: []", self.repo.log_files()[-1].read_text(encoding="utf-8"))

    def test_changed_prompt_type_in_the_current_session_is_an_error_with_a_hint(self):
        s = self.add_unknown(self.repo.session("a")).assistant("Reply")
        r = self.repo.run(sys.executable, EXPORT, "--client", self.client, "--session", "a", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"`{self.unknown}` (1×)", r.stderr)
        self.assertIn("check_formats.py", r.stderr)
        self.assertEqual(self.repo.log_files(), [])

    def test_other_session_without_a_recognizable_prompt_is_reported(self):
        self.add_unknown(self.repo.session("b")).assistant("One").assistant("Two")
        self.repo.export(self.repo.session("a").user("Go").assistant("ok"))
        self.assertIn(f"A {self.name} session with 2 replies but no recognizable prompt was left out.", self.note(self.repo.log()))

    def test_tool_calls_without_results_are_reported(self):
        s = self.repo.session("a").user("Go")
        for _ in range(6):
            s.tool("Bash", {"command": "ls"})
        kept = [e for e in s.entries if not self.is_result(e)]
        path = self.path(s)
        path.write_text("".join(json.dumps(e) + "\n" for e in kept), encoding="utf-8")
        self.assertIn(f"6 of 6 {self.name} tool calls have no recorded result.", self.repo.export(s))

    # ---- check_formats.py

    def check(self, *args):
        return self.repo.run(sys.executable, CHECK, "--client", self.client, *args, check=False)

    def many(self, n=25):
        s = self.repo.session("a")
        for _ in range(n):
            s.user(PRIVATE).assistant(PRIVATE)
        return s

    def rewrite(self, s, change):
        for e in s.entries:
            change(e)
        self.path(s).write_text("".join(json.dumps(e) + "\n" for e in s.entries), encoding="utf-8")

    def accept(self):
        (self.repo.path / ".ai-commit/formats.json").unlink()
        self.assertEqual(self.check("--update").returncode, 0)

    def test_check_accepts_what_it_has_seen(self):
        self.many()
        self.accept()
        r = self.check()
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)
        self.assertIn("  OK\n", r.stdout)
        self.assertNotIn(PRIVATE, r.stdout)

    def test_check_reports_unknown_types(self):
        s = self.many()
        self.accept()
        self.add_unknown(s)
        r = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"{self.unknown} (1×, version {self.version})", r.stdout)
        self.assertNotIn(PRIVATE, r.stdout)
        self.assertEqual(self.check("--update").returncode, 1, "only a rule in the reader settles this")

    def test_check_reports_changed_fields(self):
        s = self.many()
        self.accept()
        self.rewrite(s, self.rename_usage)
        r = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stdout, r"`[\w.]*usage` is missing in 25 of \d+ \(version")
        self.assertIn("consumption` (dict)", r.stdout)
        self.assertNotIn("output_tokens` is missing", r.stdout)  # covered by its parent
        self.assertIn("No token usage found", r.stdout)

    def test_new_fields_are_only_information(self):
        s = self.many()
        self.accept()
        self.rewrite(s, lambda e: e.update(brand_new=1))
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("`brand_new` (number)", r.stdout)

    def test_check_survives_a_transcript_the_reader_cannot_handle(self):
        s = self.many()
        self.accept()
        self.rewrite(s, self.break_reader)
        r = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stdout, r"\w+Error in \w+\.py:\d+")
        self.assertNotIn(PRIVATE, r.stdout + r.stderr)

    def test_unreadable_transcript_gives_a_hint(self):
        broken = self.many(1)
        self.rewrite(broken, self.break_reader)
        r = self.repo.run(sys.executable, EXPORT, "--client", self.client, "--session", "a", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn(PRIVATE, r.stderr)

    def test_sample_is_masked(self):
        self.add_unknown(self.many(1))
        r = self.check("--sample", self.unknown)
        self.assertEqual(r.returncode, 0)
        self.assertIn("Xxxxxxx xxxxx".lower(), r.stdout)
        self.assertNotIn("Private", r.stdout)
        self.assertIsInstance(json.loads(r.stdout), dict)
        self.assertEqual(self.check("--sample", "nothing/like/this").returncode, 1)

    def two_shapes(self):
        """Three records of the unknown type. The newest has an additional field."""
        s = self.many(1)
        for _ in range(3):
            self.add_unknown(s)
        s.entries[-1]["brand_new"] = 1
        self.rewrite(s, lambda e: None)

    def test_every_variant_of_a_type_can_be_shown(self):
        self.two_shapes()
        r = self.check("--sample", self.unknown, "--variants")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted((v["count"], "brand_new" in v["record"]) for v in json.loads(r.stdout)), [(1, True), (2, False)])
        self.assertIn("2 of 2 variants, 3 records", r.stderr)
        self.assertNotIn("Private", r.stdout + r.stderr)

    def test_variants_that_are_left_out_are_counted(self):
        s = self.many(1)
        for i in range(VARIANTS + 2):
            self.add_unknown(s)
            s.entries[-1][f"field_{i}"] = 1
        self.rewrite(s, lambda e: None)
        r = self.check("--sample", self.unknown, "--variants")
        self.assertEqual(len(json.loads(r.stdout)), VARIANTS)
        self.assertIn(f"{VARIANTS} of {VARIANTS + 2} variants", r.stderr)

    def test_sample_can_be_limited_by_a_field(self):
        self.two_shapes()
        for kind, expected in (("missing", False), ("number", True)):
            r = self.check("--sample", self.unknown, "--where", f"brand_new={kind}")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual("brand_new" in json.loads(r.stdout), expected)
            self.assertNotIn("Private", r.stdout + r.stderr)
        r = self.check("--sample", self.unknown, "--where", "brand_new=list")
        self.assertEqual((r.returncode, r.stdout), (1, ""))

    def test_options_for_samples_are_checked(self):
        for args in (["--variants"], ["--where", "x=str"], ["--sample", "x", "--where", "x"], ["--sample", "x", "--where", "x=text"]):
            self.assertEqual(self.check(*args).returncode, 2, args)


class ClaudeFormatTest(FormatTests, RepoTestCase):
    client, name, version, unknown = "claude", "Claude Code", "2.1.358", "user_token_v2"

    def add_unknown(self, s):
        return s.add("user_token_v2", message={"role": "user", "content": PRIVATE})

    def path(self, s):
        return next(self.repo.config.glob(f"projects/*/{s.name}.jsonl"))

    def is_result(self, e):
        return isinstance(e["message"]["content"], list) and e["message"]["content"][0]["type"] == "tool_result"

    def rename_usage(self, e):
        if "usage" in e["message"]:
            e["message"]["consumption"] = e["message"].pop("usage")

    def break_reader(self, e):
        e.update(type="attachment", attachment=PRIVATE)

    def test_message_of_another_kind_is_named(self):
        s = self.repo.session("a").user("Go").assistant("ok").add("user", message=PRIVATE).assistant("ok")
        self.repo.export(s)
        self.assertIn("`user without message.content` (1×)", self.note(self.repo.log()))

    def test_unknown_bookkeeping_without_a_uuid_is_named_too(self):
        s = self.repo.session("a").user("Go").add("new-state")
        del s.entries[-1]["uuid"]
        self.repo.export(s.assistant("ok"))
        self.assertIn("`new-state` (1×)", self.note(self.repo.log()))

    def test_unknown_blocks_origins_and_modes_are_named(self):
        s = self.repo.session("a").user([{"type": "text", "text": "Go"}, {"type": "document", "source": PRIVATE}])
        s.user("Spoken", origin={"kind": "voice"}).queued("ls", mode="shell").assistant("ok")
        s.tool("Read", {}, result=[{"type": "video"}])
        self.repo.export(s)
        for name in ("user.content/document", "user.origin/voice", "attachment/queued_command.commandMode/shell",
                     "tool_result.content/video"):
            self.assertIn(f"`{name}` (1×)", self.note(self.repo.log()))

    def test_malformed_lines_are_reported(self):
        s = self.repo.session("a").user("Go").assistant("ok")
        path = self.path(s)
        path.write_text("{broken\n" + path.read_text(encoding="utf-8") + "{still being written", encoding="utf-8")
        self.repo.export(s)
        self.assertIn("Skipped malformed transcript lines.", self.note(self.repo.log()))

    def test_api_errors_need_no_token_usage(self):
        s = self.repo.session("a").user("Go").claude("API Error", model="<synthetic>")
        self.repo.export(s)
        self.assertIn("notes: []", self.repo.log())


class CodexFormatTest(FormatTests, RepoTestCase):
    client, name, version, unknown = "codex", "Codex", "0.180.0", "event_msg/user_token_v2"

    def add_unknown(self, s):
        return s.event("user_token_v2", message=PRIVATE)

    def path(self, s):
        return s.path

    def is_result(self, e):
        return e["payload"].get("type") == "function_call_output"

    def rename_usage(self, e):
        if "usage" in e["payload"]:
            e["payload"]["consumption"] = e["payload"].pop("usage")

    def break_reader(self, e):
        if e["type"] == "session_meta":
            e["type"] = "session_start"

    def test_unknown_items_parts_and_reasons_are_named(self):
        s = self.repo.session("a").user("Go").item("Hologram", text=PRIVATE)
        s.item("AgentMessage", content=[{"type": "Text", "text": "ok"}, {"type": "Video", "data": PRIVATE}]).usage()
        s.event("turn_aborted", reason="bored").response("message", role="narrator", content=PRIVATE)
        self.repo.export(s)
        for name in ("item/Hologram", "item/AgentMessage.content/Video", "event_msg/turn_aborted.reason/bored",
                     "response_item/message.role/narrator"):
            self.assertIn(f"`{name}` (1×)", self.note(self.repo.log()))

    def test_searches_have_no_result_by_design(self):
        s = self.repo.session("a").user("Go")
        for i in range(6):
            s.response("web_search_call", id=f"s{i}", action={"query": "x"})
        self.repo.export(s.assistant("ok"))
        self.assertIn("notes: []", self.repo.log())


class CopilotFormatTest(FormatTests, RepoTestCase):
    client, name, version, unknown = "copilot", "GitHub Copilot", "1.0.0", "user.token_v2"

    def add_unknown(self, s):
        return s.add("user.token_v2", content=PRIVATE)

    def path(self, s):
        return s.path

    def is_result(self, e):
        return e["type"] == "tool.execution_complete"

    def rename_usage(self, e):
        if "usage" in e["data"]:
            e["data"]["consumption"] = e["data"].pop("usage")

    def break_reader(self, e):
        if e["type"] == "session.start":
            e["type"] = "session_start"

    def test_unknown_sources_attachments_responses_and_reasons_are_named(self):
        s = self.repo.session("a").user("Go").user("Spoken", source="voice").user("Look", attachments=[{"type": "video"}])
        s.respond("ask_user", {}, {"responseKind": "hologram"}).add("abort", reason="bored").assistant("ok")
        self.repo.export(s)
        for name in ("user.message.source/voice", "user.message.attachments/video",
                     "human_response.recorded.responseKind/hologram", "abort.reason/bored"):
            self.assertIn(f"`{name}` (1×)", self.note(self.repo.log()))


class MaskTest(unittest.TestCase):
    def test_structure_stays_and_content_goes(self):
        self.assertEqual(mask({
            "type": "user", "text": "<reply>\nSag 42 Äpfel", "n": 1234, "ok": True, "none": None, "status": "two words",
            "timestamp": "2026-12-28T18:00:00.000Z", "id": "abc-12345", "parentId": "abc-12345", "otherId": "zzz-99999",
            "files": {"/home/me/secret.txt": "x"}, "list": ["a", "b", "c", "d"], "long": "word " * 100}), {
            "type": "user", "text": "<xxxxx>\nxxx xx xxxxx", "n": 1, "ok": True, "none": None, "status": "xxx xxxxx",
            "timestamp": "2030-01-01T10:00:00.000Z", "id": "id-1", "parentId": "id-1", "otherId": "id-2",
            "files": {"key-1": "x"}, "list": ["x", "x", "x"], "long": "xxxx " * 40 + "…"})

    def test_only_tags_of_the_client_stay_readable(self):
        text = "<command-name>/secret</command-name> <customer>Private</customer> <command-name-x>"
        self.assertEqual(mask({"content": text}, CLIENTS["claude"].TAGS),
                         {"content": "<command-name>/xxxxxx</command-name> <xxxxxxxx>xxxxxxx</xxxxxxxx> <xxxxxxx-xxxx-x>"})
        self.assertNotIn("command", mask(text))

    def test_a_field_in_a_missing_object_is_not_missing_itself(self):
        inside = {"message", "message.usage"}
        for record, expected in (({"message": {}}, True), ({}, False), ({"message": None}, False), ({"message": {"usage": 1}}, False)):
            self.assertEqual(matches(record, inside, "message.usage", "missing"), expected, record)


if __name__ == "__main__":
    unittest.main()
