"""Read local Codex rollouts. Never render raw records or model context."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
from collections import Counter, defaultdict
from pathlib import Path

from transcript import answers_text, parse_ts, type_name

NAME, ASSISTANT, PROVIDER = "Codex", "Codex", "openai"
PRICE_NOTE = "API list prices as of {date}; a subscription is billed differently"
VERSION_FIELD = "codex_version"


# What rollouts consist of, see "When a format changes" in
# https://github.com/emboss/text-first-starter/blob/main/doc/skills/ai-commit/README.md
# "item/" stands for completed items.
USED = frozenset((
    "session_meta", "turn_context", "token_usage_record", "compacted",
    *("event_msg/" + t for t in ("user_message", "agent_message", "token_count", "patch_apply_end", "turn_aborted",
                                 "context_compacted", "task_started", "turn_started")),
    *("response_item/" + t for t in ("message", "function_call", "function_call_output", "custom_tool_call",
                                     "custom_tool_call_output", "local_shell_call", "web_search_call")),
    *("item/" + t for t in ("UserMessage", "AgentMessage", "FunctionCallOutput", "FileChange", "CommandExecution",
                            "McpToolCall", "DynamicToolCall", "WebSearch", "CollabAgentToolCall", "Plan",
                            "ContextCompaction"))))
IGNORED = frozenset((
    "world_state", "retained_context", "security_risk_score", "dynamic_tools_updated", "inter_agent_communication",
    "inter_agent_communication_metadata", "event_msg/task_complete", "event_msg/turn_complete",
    "event_msg/thread_settings_applied", "event_msg/HookPrompt", "item/HookPrompt",
    "response_item/additional_tools", "response_item/configuration_update",
    # Private reasoning
    "event_msg/agent_reasoning", "event_msg/reasoning", "item/Reasoning", "response_item/reasoning",
    # Effects of tool calls and exec scripts
    "event_msg/web_search_end", "item/Extension:web.search", "item/Extension:clock.sleep", "item/ImageView"))
PARTS = {"text", "input_text", "output_text", "image", "input_image", "local_image", "localimage"}
ROLES = {"user", "assistant", "developer", "system"}
ABORTED = {"interrupted", "user_interrupt", "replaced", "review_ended"}
# Objects whose fields check_formats.py compares as well
INSIDE = {"payload", "payload.item", "payload.usage", "payload.info", "payload.info.total_token_usage",
          "payload.info.last_token_usage"}


def record_type(r):
    record, p = r.get("type"), obj(r.get("payload"))
    if record == "event_msg" and p.get("type") == "item_completed":
        item = obj(p.get("item"))
        name = item.get("type")
        return type_name("item", f"{name}:{item.get('kind')}" if name == "Extension" else name)
    return type_name(record, p.get("type")) if record in ("event_msg", "response_item") else type_name(record)


def record_version(r):
    return string(obj(r.get("payload")).get("cli_version")) if r.get("type") == "session_meta" else ""


def unknown(r):
    """Names of everything in this record that the reader has no rule for."""
    name = record_type(r)
    if name not in USED:
        return [] if name in IGNORED else [name]
    p = obj(r["payload"].get("item")) if name.startswith("item/") else r["payload"]
    if name == "response_item/message" and p.get("role") not in ROLES:
        return [f"{name}.role/{type_name(p.get('role'))}"]
    if p.get("role") in ("developer", "system"):
        return []
    found = [f"{name}.{field}" for field in ("audio", "local_audio") if p.get(field)]
    if name == "event_msg/turn_aborted" and p.get("reason") not in ABORTED:
        found.append(f"{name}.reason/{type_name(p.get('reason'))}")
    for field in ("content", "output"):
        for part in p[field] if isinstance(p.get(field), list) else []:
            kind = obj(part).get("type")
            if string(kind).lower() not in PARTS:
                found.append(f"{name}.{field}/{type_name(kind)}")
    return found


def obj(value):
    return value if isinstance(value, dict) else {}


def string(value):
    return value if isinstance(value, str) else ""


def header(path):
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip():
                first = obj(json.loads(line))
                return obj(first.get("payload")) if first.get("type") == "session_meta" else {}
    return {}


def rollouts():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"
    return sorted(home.rglob("rollout-*.jsonl*"))


def transcripts():
    return [path for path in rollouts() if path.suffix == ".jsonl"]


def discover(root: Path, session: str, notes: list[str]):
    """Read only headers outside this repository. Never promote a child to a user session."""
    threads, children = {}, defaultdict(list)
    for path in rollouts():
        if path.name.endswith(".jsonl.zst"):
            notes.append("Compressed Codex rollouts were not scanned.")
            continue
        if path.suffix != ".jsonl":
            continue
        try:
            meta = header(path)
            cwd, sid = string(meta.get("cwd")), string(meta.get("id"))
            if not cwd or not re.fullmatch(r"[\w.-]+", sid):
                notes.append("Skipped a Codex rollout with missing or invalid metadata.")
                continue
            here = sid == session or Path(cwd).is_absolute() and Path(cwd).resolve().is_relative_to(root)
        except (OSError, ValueError, RuntimeError):
            notes.append("Skipped an unreadable Codex rollout header.")
            continue
        source = obj(meta.get("source"))
        spawn = obj(obj(source.get("subagent")).get("thread_spawn"))
        parent = string(meta.get("parent_thread_id")) or string(spawn.get("parent_thread_id"))
        if parent:
            children[parent].append(path)  # wherever it ran: it is only read together with its parent
        elif not here:
            continue
        elif "subagent" in source or meta.get("source") == "subagent":
            notes.append("Codex subagent without a parent was excluded.")
        else:
            if sid in threads:
                notes.append("Multiple rollouts for one Codex thread. Only the latest is included.")
            threads[sid] = path
    return threads, children


def read_records(path: Path, notes: list[str]):
    records = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                row = obj(json.loads(line))
            except ValueError:
                row = {}
            if (not isinstance(row.get("payload"), dict) or not isinstance(row.get("type"), str)
                    or not parse_ts(row.get("timestamp"))):
                notes.append("Skipped malformed or incomplete Codex records.")
                continue
            records.append(row)
    if not records or records[0]["type"] != "session_meta":
        raise ValueError("Invalid Codex rollout header")
    return records


def message_blocks(content):
    """Allow only public text and image placeholders."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    result = []
    for part in content if isinstance(content, list) else []:
        kind = string(obj(part).get("type")).lower()
        if kind in ("text", "input_text", "output_text") and isinstance(part.get("text"), str):
            result.append({"type": "text", "text": part["text"]})
        elif kind in ("image", "input_image", "local_image", "localimage"):
            result.append({"type": "image"})
    return result


# Legacy response_item messages with role=user can also be generated by the harness.
CONTEXT = ("# AGENTS.md instructions for ", "<environment_context>", "<permissions instructions>",
           "<user_instructions>", "<instructions>", "<skill>", "<turn_aborted>", "<subagent_notification>",
           "<collaboration_mode>", "<developer_instructions>", "<app-context>", "<system-reminder>")
SKILL = re.compile(r"^(?:\$ai-commit|\[\$ai-commit\]\([^)]+\))(?=\s|$)")


def message_text(parts):
    return "\n".join(b.get("text", "") for b in parts).strip()


# Answers to request_user_input_async come back as a user message.
REPLY = re.compile(r"<send_user_message_question_reply>(.*)</send_user_message_question_reply>", re.S)
TAGS = frozenset((*(start.strip("<>") for start in CONTEXT if start.startswith("<")), "send_user_message_question_reply"))


def async_answers(text):
    match = REPLY.fullmatch(text)
    try:
        rows = json.loads(match.group(1)) if match else None
    except ValueError:
        rows = None
    valid = isinstance(rows, list) and rows and all(isinstance(r, dict) and "answer" in r for r in rows)
    return [{"question": string(r.get("question")), "answer": r["answer"]} for r in rows] if valid else None


def output_fields(output):
    """Function results can contain JSON directly or in a list of text blocks."""
    if isinstance(output, list):
        output = "".join(b.get("text", "") for b in message_blocks(output))
    return arguments(output)


def sync_answers(inp, output):
    fields = output_fields(output)
    if "answers" not in fields:
        return None  # distinguish an unreadable result from an empty set of answers
    answers = fields["answers"]
    if not isinstance(answers, dict):
        return [{"answer": answers}] if answers else []
    asked = {q.get("id"): q for q in map(obj, inp.get("questions") or [])}
    return [{"question": string(obj(asked.get(id_)).get("question")) or id_,
             "options": [obj(o).get("label", "") for o in obj(asked.get(id_)).get("options") or []],
             "answer": obj(a).get("answers", a)} for id_, a in answers.items()]


def asked_questions(inp):
    """The questions of request_user_input and request_user_input_async, which name the fields differently."""
    return [{"question": string(q.get("question")) or string(q.get("title")) or string(q.get("id")),
             "options": [o.get("label", "") if isinstance(o, dict) else o for o in q.get("options") or []]}
            for q in map(obj, inp.get("questions") or [])]


def spoken(block, result, detail):
    if block.get("public_message"):
        return block["public_message"]
    return answers_text(block.get("open") or [])


def decision(name, inp, text, result, detail, summary):
    if result.get("answers"):
        return "answers", "answered Codex's question", answers_text(result["answers"])
    return "", "", ""


LITERAL = r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`"
SCRIPT_TOKEN = re.compile(LITERAL + r"|//[^\n]*", re.S)
COMMAND = re.compile(r"\bcmd[\"']?\s*:\s*(" + LITERAL + ")", re.S)
PATCH_FILE = re.compile(r"(?m)^\*\*\* (?:Update File|Delete File|Add File|Move to): (.+)$")


def unquote(literal):
    try:
        return json.loads(literal)
    except ValueError:
        return literal[1:-1]


def readable(script):
    """Show "a\\nb" in an exec script as a template literal with real line breaks. Same meaning in JavaScript."""
    def expand(match):
        text = unquote(match[0]) if match[0][0] == '"' else ""
        if "\n" not in text:
            return match[0]
        return "`" + text.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${") + "`"
    return SCRIPT_TOKEN.sub(expand, script)


def summary(name, inp):
    """What a call is about, in full. The exporter shortens it after masking secrets."""
    text = string(inp.get("input"))
    if name == "exec":
        command = COMMAND.search(text)
        # Decode the original command before masking. Only expand scripts to find patch paths.
        return unquote(command[1]) if command else ", ".join(PATCH_FILE.findall(readable(text)))
    if name == "apply_patch":
        return ", ".join(obj(inp.get("changes")) or PATCH_FILE.findall(text))
    argv = inp.get("command")
    if isinstance(argv, list) and all(isinstance(arg, str) for arg in argv):
        if (len(argv) == 3 and Path(argv[0]).name in ("sh", "bash", "zsh", "dash", "fish")
                and argv[1] in ("-c", "-lc")):
            return argv[2]
        return shlex.join(argv)
    return ""


def arguments(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    return value if isinstance(value, dict) else {"input": value}


def tool(call_id, name, inp):
    block = {"type": "tool_use", "name": name, "id": call_id, "input": inp, "summary": summary(name, inp)}
    if name in ("request_user_input", "request_user_input_async"):
        block["open"] = asked_questions(inp)
    return block


def result(call_id, output, error, call, notes):
    block = {"type": "tool_result", "tool_use_id": call_id, "is_error": error}
    if call.get("name") == "request_user_input":
        answers = sync_answers(call["input"], output)
        if answers:
            block["answers"] = answers
            answered = {a.get("question") for a in answers}
            call["open"] = [q for q in call["open"] if q["question"] not in answered] if None not in answered else []
        elif answers is None:
            notes.append("A Codex question has no readable answer.")
    elif call.get("name") == "send_message_to_user_async":
        if error or output_fields(output).get("accepted") is False:
            call.pop("public_message", None)
    if isinstance(output, list):
        output = message_blocks(output)
    elif not isinstance(output, str):
        output = json.dumps(output, ensure_ascii=False)
    block["content"] = output
    return block


def usage_counts(raw):
    """Return mutually exclusive categories. Reasoning is already part of output."""
    fields = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens")
    counts = [raw.get(k, 0) for k in fields]
    if not {"input_tokens", "output_tokens"} <= raw.keys() or any(type(n) is not int or n < 0 for n in counts):
        return None
    total, read, write, output = counts
    if read + write > total:
        return None
    return dict(input=total - read - write, cache_read=read, cache_write=write, output=output)


def record_turns(records):
    """Local turn keys for matching different views of the same exchange.

    Older rollouts may have no turn IDs. A new context or a prompt after a
    response still separates exchanges, even if the same text is used again.
    """
    turns, responded = [], set()
    current, turn_id = 0, ""
    for i, row in enumerate(records):
        record, p = row["type"], row["payload"]
        event = p.get("type") if record == "event_msg" else None
        item = obj(p.get("item")).get("type") if event == "item_completed" else None
        role = p.get("role") if record == "response_item" and p.get("type") == "message" else None
        user = role == "user" or event == "user_message" or item == "UserMessage"
        explicit = string(p.get("turn_id"))
        if (record == "turn_context" or event in ("task_started", "turn_started")
                or (explicit and turn_id and explicit != turn_id) or (user and current in responded)):
            current, turn_id = i, ""
        turn_id = explicit or turn_id
        # A request can end with usage and no assistant text. A rate-limit
        # notification alone is not evidence that the assistant replied.
        if (role == "assistant" or event == "agent_message" or item == "AgentMessage"
                or record == "token_usage_record" or (event == "token_count" and p.get("info"))):
            responded.add(current)
        turns.append(current)
    return turns, responded


def usage_records(records, turns, notes):
    """Associate usage with record positions before filtering out old and skill turns."""
    modern = {turns[i] for i, r in enumerate(records) if r["type"] == "token_usage_record"
              and usage_counts(obj(r["payload"].get("usage"))) is not None}
    prev, seen, usage = None, set(), {}
    previous_last = None
    for i, r in enumerate(records):
        p = r["payload"]
        if i and turns[i] != turns[i - 1]:
            previous_last = None
        if r["type"] == "token_usage_record":
            key = string(p.get("response_id"))
            if key and key in seen:
                continue
            seen.add(key)
            counts = usage_counts(obj(p.get("usage")))
        elif r["type"] == "event_msg" and p.get("type") == "token_count":
            info = obj(p.get("info"))
            if not info:
                continue  # rate limits only
            total = usage_counts(obj(info.get("total_token_usage")))
            last = usage_counts(obj(info.get("last_token_usage")))
            old, prev = prev, total
            # Keep the cumulative baseline even when this turn has per-response usage.
            if turns[i] in modern:
                continue
            if total and old:
                counts = {k: total[k] - old[k] for k in total}
                if not any(counts.values()):
                    continue
                if any(v < 0 for v in counts.values()):
                    notes.append("Codex token counters reset. Usage may be incomplete.")
                    counts = last
                elif last and counts != last:
                    notes.append("Aggregated Codex usage. Exact API call count and cost unavailable.")
                    counts["aggregate"] = True
            else:
                counts = last or total
                if not total:
                    notes.append("Missing cumulative Codex usage. Repeated snapshots counted once, totals may be incomplete.")
                    if last and last == previous_last:
                        continue
            previous_last = last if not total else None
        else:
            continue
        if counts is None:
            notes.append("Codex usage missing or inconsistent. Token totals are incomplete.")
        elif any(counts.values()):
            usage[i] = counts
    return usage


def inherited_prefix(records, paths, notes):
    """Legacy forks copy a prefix. Never compare unrelated threads, even at identical times."""
    meta = records[0]["payload"]
    parent = string(meta.get("forked_from_id"))
    if not parent or meta.get("history_base"):
        return 0
    if parent not in paths:
        notes.append("Codex fork parent unavailable. Some inherited history may be repeated.")
        return 0
    original = read_records(paths[parent], notes)
    end = 0
    for i, (old, new) in enumerate(zip(original[1:], records[1:]), 1):
        if old["type"] != new["type"]:
            break
        if old["payload"] != new["payload"]:
            if old["type"] != "token_usage_record" or old["payload"].get("usage") != new["payload"].get("usage"):
                break
        end = i
    return end


def read(path: Path, paths: dict, notes: list[str]):
    """Convert both legacy and paginated rollouts into the exporter's content blocks."""
    records = read_records(path, notes)
    meta = records[0]["payload"]
    sid = string(meta.get("id"))
    prefix = inherited_prefix(records, paths, notes)
    turns, responded = record_turns(records)
    counts = usage_records(records, turns, notes)
    # A resumed thread may switch from legacy events to completed items.
    # Pair views by occurrence, so repeated prompts remain distinct.
    events = [r["payload"] for r in records if r["type"] == "event_msg"]
    items = [obj(p.get("item")) for p in events if p.get("type") == "item_completed"]
    user_events, completed, replies = set(), Counter(), Counter()
    for turn, row in zip(turns, records):
        if row["type"] != "event_msg":
            continue
        event = row["payload"]
        if event.get("type") == "user_message":
            user_events.add(turn)
        elif event.get("type") == "agent_message":
            replies[turn, string(event.get("message")).strip()] += 1
        elif event.get("type") == "item_completed":
            item = obj(event.get("item"))
            if item.get("type") in ("UserMessage", "AgentMessage"):
                role = "user" if item["type"] == "UserMessage" else "assistant"
                if role == "user":
                    user_events.add(turn)
                completed[turn, role, message_text(message_blocks(item.get("content")))] += 1
    patch_ids = {string(e.get("call_id")) or string(e.get("id")) for e in events + items
                 if e.get("type") in ("patch_apply_end", "FileChange") and e.get("changes")}
    declined = {string(e.get("call_id")) or string(e.get("id")) for e in events + items
                if e.get("status") == "declined"}
    failed = {string(e.get("call_id")) or string(e.get("id")) for e in events + items
              if e.get("status") in ("failed", "declined") or e.get("success") is False}
    raw = [r["payload"] for r in records if r["type"] == "response_item"]
    calls = {string(p.get("call_id")) for p in raw if p.get("type") in ("function_call", "custom_tool_call")}
    outputs = {string(p.get("call_id")) for p in raw if p.get("type") in
               ("function_call_output", "custom_tool_call_output")}
    has_compaction = any(r["type"] == "compacted" for r in records)
    model, effort, cwd = "", "", meta.get("cwd")
    entries, seen, calls_made = [], set(), {}
    public_replies, notifications = Counter(), []
    in_skill, asked = False, {}  # question -> (its options, asked by this skill?, the open questions of that call)
    boundary = meta.get("subagent_history_start_ordinal")
    if boundary is None:
        boundary = meta.get("forked_from_ordinal_exclusive")
    for i, r in enumerate(records):
        p, record = r["payload"], r.get("type")
        t = string(p.get("type"))
        if record == "turn_context":
            model, effort = string(p.get("model")), string(p.get("effort"))
            cwd = string(p.get("cwd")) or cwd
            continue
        ordinal = r.get("ordinal")
        if isinstance(boundary, int) and isinstance(ordinal, int) and ordinal < boundary:
            continue
        if i <= prefix:
            continue
        digest = None
        if isinstance(ordinal, int):
            identity = f"{sid}:{ordinal}"
        else:
            digest = hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()
            identity = f"{sid}:{i}:{digest}"
        base = {"timestamp": r["timestamp"], "version": string(meta.get("cli_version")),
                "model": model, "effort": effort, "legacy_digest": digest}

        def emit(kind, content=None, **extra):
            entry = dict(base, uuid=f"{identity}:{kind}", kind=kind,
                         type="assistant" if kind == "assistant" else "user", **extra)
            if content is not None:
                entry["message"] = {"content": content}
            entries.append(entry)

        def emit_call(call):
            calls_made[call["id"]] = call
            if call["name"] == "send_message_to_user_async":
                if call["id"] not in failed and p.get("status") not in ("failed", "declined"):
                    call["public_message"] = string(call["input"].get("message"))
                    notifications.append((turns[i], call))
            elif call["name"] == "request_user_input_async":
                for q in call["open"]:
                    asked[q["question"]] = q["options"], in_skill, call["open"]
            emit("assistant", [call])

        names = unknown(r)
        if names:  # without a uuid, so that it can't mark the end of an export
            entries.append(dict(base, kind="unknown", type="user", unknown=names))
        if i in counts:
            emit("usage", usage=counts[i], response_id=string(p.get("response_id")),
                 model=string(p.get("model")) or model)
            continue
        if record == "event_msg" and t == "item_completed":
            p = obj(p.get("item"))
            t, record = string(p.get("type")), "item"
        if record == "compacted" or (not has_compaction and t in ("context_compacted", "ContextCompaction")):
            emit("compact")
            continue
        if record not in ("response_item", "event_msg", "item"):
            continue

        role = ""
        if record == "response_item" and t == "message":
            role, view, content = string(p.get("role")), "raw", p.get("content")
        elif record == "event_msg" and t in ("user_message", "agent_message"):
            role, view = ("user" if t == "user_message" else "assistant"), "event"
            content = p.get("message")
        elif record == "item" and t in ("UserMessage", "AgentMessage"):
            role, view = ("user" if t == "UserMessage" else "assistant"), "item"
            content = p.get("content")
        if role:
            if role == "assistant" and p.get("phase") not in (None, "commentary", "final_answer"):
                notes.append("Omitted Codex messages outside commentary and final answers.")
                continue
            turn = turns[i]
            if role not in ("user", "assistant") or (view == "raw" and role == "user" and turn in user_events):
                continue
            parts = message_blocks(content)
            if p.get("images") or p.get("local_images"):
                parts.append({"type": "image"})
            text = message_text(parts)
            if role == "user" and view == "raw":
                if text.startswith(CONTEXT):
                    continue
                # When the thread has user-facing events, only fall back to
                # raw messages in older exchanges with a recorded response.
                if user_events and turn not in responded:
                    notes.append("Omitted unconfirmed Codex user context without a recorded response.")
                    continue
            if view == "raw" and role == "assistant" and replies[turn, text]:
                replies[turn, text] -= 1
                continue
            if view != "item" and completed[turn, role, text]:
                completed[turn, role, text] -= 1
                continue
            if not parts:
                notes.append("Codex message content unavailable.")
                continue
            answers = async_answers(text) if role == "user" else None
            if answers:
                known = [asked.get(a["question"], ([], False, [])) for a in answers]
                for a, (options, _, still_open) in zip(answers, known):
                    a["options"] = options
                    still_open[:] = [q for q in still_open if q["question"] != a["question"]]
                in_skill = all(by_skill for _, by_skill, _ in known)
                emit("answer", [{"type": "answers", "answers": answers}], skill=in_skill)
                continue
            if role == "user":
                in_skill = bool(SKILL.match(text))
            else:
                public_replies[turn, text] += 1
            emit("prompt" if role == "user" else "assistant", parts, skill=role == "user" and in_skill)
            continue

        call_id = string(p.get("call_id")) or string(p.get("id")) or identity
        if t in ("function_call", "custom_tool_call", "local_shell_call", "web_search_call"):
            if call_id in seen:
                continue
            seen.add(call_id)
            name = string(p.get("name")) or t
            inp = arguments(p.get("arguments", p.get("input", p.get("action", {}))))
            block = tool(call_id, name, inp)
            if t in ("local_shell_call", "web_search_call"):
                block["no_result"] = True  # none is recorded for these
            emit_call(block)
            if name == "apply_patch" and call_id not in patch_ids and call_id not in failed:
                patch = string(inp.get("input", inp.get("patch")))
                touched = PATCH_FILE.findall(patch)
                if touched:
                    emit("edit", changes={name: {} for name in touched}, cwd=cwd)
        elif t in ("function_call_output", "custom_tool_call_output", "FunctionCallOutput"):
            if record == "item" and call_id in outputs:
                continue
            output = p.get("output", p.get("content", ""))
            call = calls_made.get(call_id, {})
            emit("tool_result", [result(call_id, output, p.get("status") in ("failed", "declined"), call, notes)])
            if p.get("status") == "declined" and call_id not in declined:
                emit("declined", [call] if call else [])
        elif t in ("patch_apply_end", "FileChange"):
            status, changes = string(p.get("status")).lower(), obj(p.get("changes"))
            call = calls_made.get(call_id) or tool(call_id, "apply_patch", {"changes": changes})
            if call_id not in calls:
                emit("assistant", [call])
            if call_id not in outputs:
                emit("tool_result", [result(call_id, p.get("stdout") or p.get("stderr") or status,
                                            status in ("failed", "declined"), call, notes)])
            if status == "declined":
                emit("declined", [call])
            elif p.get("success") is True or (status == "completed" and p.get("success") is not False):
                emit("edit", changes=changes, cwd=string(p.get("environment_cwd")) or cwd)
        elif t in ("CommandExecution", "McpToolCall", "DynamicToolCall", "WebSearch", "CollabAgentToolCall"):
            call = calls_made.get(call_id)
            if not call:
                inp = p.get("arguments", {"command": p.get("command", p.get("query", ""))})
                call = tool(call_id, string(p.get("tool")) or t, arguments(inp))
            if call_id not in calls:
                emit_call(call)
            if call_id not in outputs:
                output = p.get("aggregated_output", p.get("result", p.get("output", "")))
                emit("tool_result", [result(call_id, output, p.get("status") in ("failed", "declined"), call, notes)])
            if p.get("status") == "declined":
                emit("declined", [call])
        elif t == "Plan":
            emit("assistant", message_blocks(p.get("text")))
        elif t == "turn_aborted" and p.get("reason") in ("interrupted", "user_interrupt"):
            emit("interrupt")
    # A public message may also appear before or after its tool call as an ordinary reply.
    for turn, block in notifications:
        key = turn, block.get("public_message", "").strip()
        if public_replies[key]:
            public_replies[key] -= 1
            block.pop("public_message", None)
    return entries


def usage(entries):
    return {e["response_id"] or e["uuid"]: dict(e["usage"], model=e["model"] or "unknown")
            for e in entries if e["kind"] == "usage"}


def price(m, pricing):
    rate = pricing["models"].get(m["model"])
    # Rollouts don't report write lifetimes, so the rate cannot be inferred.
    if not rate or m["cache_write"] or m.get("aggregate"):
        return None
    long_prompt = rate.get("long_prompt")
    if long_prompt and m["input"] + m["cache_read"] > long_prompt["over_tokens"]:
        rate = long_prompt
    return {k: m[k] * rate[k] for k in ("input", "cache_read", "output")}


LINE = re.compile(r"[^\n]*\n|[^\n]+")
HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def patched(text, diff):
    """Apply a unified diff. None unless every hunk has exactly one place where it fits."""
    lines, hunks, touched = LINE.findall(text), [], []
    for line in LINE.findall(diff):
        head = HUNK.match(line)
        if head:
            # An empty range ("-3,0") means: insert after line 3.
            old_count, new_count = int(head[2] or 1), int(head[4] or 1)
            start = int(head[1]) - (old_count != 0)
            target = int(head[3]) - (new_count != 0)
            hunks.append((start, target, old_count, new_count, [], []))
            touched = []
        elif not hunks:
            if not line.startswith(("--- ", "+++ ")):
                return None
        elif line.rstrip("\r\n") == "\\ No newline at end of file" and touched:
            for side in touched:
                side[-1] = side[-1].rstrip("\n")
            touched = []
        elif line[0] in " +-":
            touched = [side for side, marks in zip(hunks[-1][-2:], (" -", " +")) if line[0] in marks]
            for side in touched:
                side.append(line[1:])
        else:
            return None
    if not hunks:
        return None
    out, done, shift, delta = [], 0, 0, 0
    for start, target, old_count, new_count, old, new in hunks:
        if (len(old) != old_count or len(new) != new_count or old == new
                or start < 0 or target != start + delta):
            return None
        delta += new_count - old_count
        at = start + shift
        if old:
            # Even a match at the recorded offset is ambiguous if the user
            # could have shifted a second copy into that position.
            places = (i for i in range(done, len(lines) - len(old) + 1)
                      if lines[i] == old[0] and lines[i:i + len(old)] == old)
            at = next(places, None)
            if at is None or next(places, None) is not None:
                return None
            shift = at - start
        elif not done <= at <= len(lines):
            return None
        out += lines[done:at] + new
        done = at + len(old)
    return "".join(out + lines[done:])


def edit_tracker(entries, root):
    """A file has a known version from its confirmed creation on, for as long as the recorded diffs fit."""
    def relative(e, name):
        try:
            return (Path(e["cwd"]) / name).resolve().relative_to(root).as_posix()
        except (OSError, RuntimeError, ValueError, TypeError):
            return None  # outside the repository

    def apply(e, files):
        for name, change in e.get("changes", {}).items():
            change = obj(change)
            source, moved = relative(e, name), change.get("move_path")
            target = relative(e, moved) if isinstance(moved, str) and moved else source
            known = files.get(source) or {"content": None, "between": 0}
            content = None
            if change.get("type") == "add" and isinstance(change.get("content"), str):
                content = change["content"]
            elif change.get("type") == "update" and known["content"] is not None:
                content = patched(known["content"], string(change.get("unified_diff")))
            if source and source != target:
                files[source] = {"content": None, "between": 0}
            if target:
                files[target] = {"content": content, "between": known["between"]}

    return apply


def subagents(s, children, ignored, notes):
    """Include child usage and edits only, scoped to the exported parent turns."""
    found, visited = [], {s["id"]}
    queue = list(children[s["id"]])
    # Ordinals are local to a rollout. Compare only legacy copies of the same record.
    inherited = {e["legacy_digest"] for e in s["piece"] if e.get("legacy_digest")}
    while queue:
        path = queue.pop()
        try:
            meta = header(path)
            child = meta["id"]
            if child in visited or child in ignored or f"codex:{child}" in ignored:
                continue
            visited.add(child)
            entries = read(path, {}, notes)
        except (OSError, ValueError, TypeError, KeyError):
            notes.append("Unable to account for a Codex subagent.")
            continue
        queue.extend(children[child])
        own = [e for e in entries if e.get("legacy_digest") not in inherited
               and s["t0"] <= parse_ts(e["timestamp"]) <= s["t1"]]
        if own and not any(e["kind"] == "usage" for e in own):
            notes.append("Usage missing for a Codex subagent.")
        found.extend(own)
    return found
