"""Read the event logs of GitHub Copilot: the VS Code agent host and Copilot CLI."""
from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path

from transcript import TOKEN_FIELDS, answers_text, load_jsonl, parse_ts, type_name

NAME, ASSISTANT, PROVIDER = "GitHub Copilot", "Copilot", "github"
VERSION_FIELD = "copilot_version"
CREDITS = ("copilot_ai_credits", "Copilot AI credits", "AI-Copilot-Credits")
PRICE_NOTE = ("GitHub's recorded charge in AI credits, at the credit price as of {date}; "
              "credits included in a plan may mean no extra payment")


# What event logs consist of, see "When a format changes" in
# https://github.com/emboss/text-first-starter/blob/main/doc/skills/ai-commit/README.md
USED = frozenset((
    "session.start", "session.resume", "session.model_change", "session.auto_mode_resolved",
    "session.compaction_complete", "session.usage_record",
    "user.message", "assistant.message", "tool.execution_start", "tool.execution_complete", "tool.user_requested",
    "human_response.recorded", "permission.completed", "skill.invoked", "skill.invoked_ref", "abort"))
IGNORED = frozenset((
    # Private reasoning
    "assistant.reasoning",
    # Instructions and context for the model
    "system.message", "system.notification", "instruction.update", "instruction.update_delivery",
    "skill.context_delivered", "skill.context_delivered_ref", "session.tool_baseline", "session.tool_update",
    "tool_search.activated",
    # Repeats the summary of the task_complete tool call
    "session.task_complete",
    # Bookkeeping
    "assistant.turn_start", "assistant.turn_end", "hook.start", "hook.end", "session.compaction_start",
    "session.autopilot_objective_changed", "session.binary_asset",
    "session.canvas.recorded", "session.canvas.removed", "session.completion_receipt", "session.context_changed",
    "session.context_cleared", "session.error", "session.info", "session.warning", "session.handoff",
    "session.journal_link", "session.mode_changed", "session.mode_notice_delivered", "session.model_deselected",
    "session.permission_grants_recorded", "session.permission_recovery", "session.permissions_changed",
    "session.plan_changed", "session.remote_steerable_changed", "session.request_body_compression_disabled",
    "session.schedule_cancelled", "session.schedule_created", "session.schedule_rearmed",
    "session.service_tier_changed", "session.session_limits_changed", "session.shutdown",
    "session.snapshot_rewind", "session.tool_outcomes_recorded", "session.truncation", "session.usage_checkpoint",
    "session.workspace_file_changed", "mcp.oauth_recovery_completed",
    "external_tool.requested", "external_tool.completed",
    "permission.requested", "permission.assentDetected", "permission.carriedForward",
    "permission.contextualAuthorization", "permission.messageAuthorization",
    "permission.messageAuthorizationDegraded", "permission.messageAuthorizationRead",
    "subagent.started", "subagent.completed", "subagent.failed", "subagent.configured", "subagent.selected",
    "subagent.deselected"))
ATTACHMENTS = {"file", "directory", "selection", "blob", "github_reference", "github_commit", "github_release",
               "github_actions_job", "github_repository", "github_file_diff", "github_tree_comparison", "github_url",
               "github_file", "github_snippet", "extension_context", "session_reference"}
RESPONSES = {"ask_user", "user_input", "exit_plan_mode"}
INTERRUPTS = {"user_initiated", "user_abort", "remote_command"}
# Objects whose fields check_formats.py compares as well
INSIDE = {"data", "data.context", "data.response", "data.result", "data.usage", "data.usage.copilotUsage",
          "data.compactionTokensUsed"}
TAGS = frozenset()  # the reader doesn't look for any


def obj(value):
    return value if isinstance(value, dict) else {}


def string(value):
    return value if isinstance(value, str) else ""


def items(value):
    return value if isinstance(value, list) else []


def record_type(r):
    return type_name(r.get("type"))


def record_version(r):
    return string(obj(r.get("data")).get("copilotVersion"))


def injected(source: str) -> bool:
    """Skills and other agents add messages in the user's role."""
    return source.startswith(("skill-", "agent-")) or source == "system"


def unknown(r):
    """Names of everything in this record that the reader has no rule for."""
    name = record_type(r)
    if name not in USED:
        return [] if name in IGNORED else [name]
    data = obj(r.get("data"))
    if name == "user.message":
        source = string(data.get("source"))
        found = [] if source in ("", "user") or injected(source) else [f"{name}.source/{type_name(source)}"]
        kinds = (obj(a).get("type") for a in items(data.get("attachments")))
        return found + [f"{name}.attachments/{type_name(kind)}" for kind in kinds if string(kind) not in ATTACHMENTS]
    if name == "human_response.recorded":
        kind = obj(data.get("response")).get("responseKind")
        return [] if string(kind) in RESPONSES else [f"{name}.responseKind/{type_name(kind)}"]
    if name == "abort" and data.get("reason") not in INTERRUPTS | {"autopilot_credit_limit"}:
        return [f"{name}.reason/{type_name(data.get('reason'))}"]
    return []


# -------------------------------------------------------------------- sessions

def transcripts():
    home = Path(os.environ.get("COPILOT_HOME") or Path.home() / ".copilot") / "session-state"
    return sorted(home.glob("*/events.jsonl"))


def header(path: Path) -> dict:
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip():
                return obj(json.loads(line))
    return {}


def discover(root: Path, session: str, notes: list[str]):
    """Read only the first event of sessions outside this repository."""
    found = {}
    for path in transcripts():
        sid = path.parent.name
        if not re.fullmatch(r"[\w.-]+", sid):
            continue
        try:
            first = header(path)
            if not first:
                continue  # nothing was said yet
            cwd = string(obj(obj(first.get("data")).get("context")).get("cwd"))
            here = sid == session or (Path(cwd).is_absolute() and Path(cwd).resolve().is_relative_to(root))
        except (OSError, ValueError, RuntimeError):
            notes.append("Skipped an unreadable Copilot session.")
            continue
        if here:
            found[sid] = path
    return found, defaultdict(list)  # subagents are part of their session's file


# --------------------------------------------------------------------- entries

SKILL = re.compile(r"^/ai-commit(?=\s|$)")
PATCH_SECTION = re.compile(r"(?m)^\*\*\* (Add|Update|Delete) File: (.+)\n")


def amount(n) -> bool:
    return type(n) in (int, float) and 0 <= n < math.inf


def counts(usage: dict) -> dict | None:
    """Keep the request's recorded charge separate from the optional breakdown."""
    fields = ("inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens")
    total, output, read, write = (usage.get(k, 0) for k in fields)
    if (not {"inputTokens", "outputTokens"} <= usage.keys()
            or any(type(n) is not int or n < 0 for n in (total, output, read, write)) or read + write > total):
        return None
    found = dict(input=total - read - write, output=output, cache_read=read, cache_write=write)
    bill = obj(usage.get("copilotUsage"))
    nano = bill.get("totalNanoAiu")
    complete = usage.get("aiCreditsStatus") in (None, "complete") and amount(nano)
    return dict(found, credits=nano / 1e9 if complete else None, details=items(bill.get("tokenDetails")))


def message_parts(data: dict) -> list[dict]:
    """The message as the chat shows it, never the version transformed for the model."""
    parts, names = [{"type": "text", "text": string(data.get("content"))}], []
    for a in map(obj, items(data.get("attachments"))):
        if string(a.get("mimeType")).startswith("image/"):
            parts.append({"type": "image"})
        elif string(a.get("displayName") or a.get("title")):
            names.append(f"`{a.get('displayName') or a.get('title')}`")
    if names:
        parts.append({"type": "text", "text": "*Attached: " + ", ".join(names) + "*"})
    return parts


def arguments(value) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    return value if isinstance(value, dict) else {"input": value}


def read(path: Path, paths: dict, notes: list[str]):
    """Convert the events into the exporter's content blocks."""
    records = load_jsonl(path, notes)
    if not records or records[0].get("type") != "session.start":
        raise ValueError("Invalid Copilot session")
    # A response or denial is its own event, but belongs to the result of the tool call.
    responses, denied, executed, completed = {}, {}, {}, set()
    for r in records:
        data = obj(r.get("data"))
        call = string(data.get("toolCallId"))
        if r.get("type") == "human_response.recorded":
            responses[call] = data
        elif r.get("type") == "tool.execution_start":
            executed[call] = data
        elif r.get("type") == "tool.execution_complete":
            completed.add(call)
        elif r.get("type") == "permission.completed" and data.get("decisionSource") == "human_response":
            result = obj(data.get("result"))
            if result.get("kind") == "denied-interactively-by-user":
                denied[call] = string(result.get("feedback"))

    entries, calls = [], {}
    version = model = effort = ""
    prompt, replied, skill_next = None, False, False
    for r in records:
        data, event = obj(r.get("data")), string(r.get("type"))
        sub = bool(r.get("agentId") or data.get("parentToolCallId") or obj(data.get("usage")).get("parentToolCallId"))
        base = {"timestamp": string(r.get("timestamp")), "version": version, "isSidechain": sub}

        def emit(kind, content=None, **extra):
            entry = dict(base, uuid=f"{r.get('id')}:{kind}", kind=kind,
                         type="assistant" if kind == "assistant" else "user", **extra)
            if content is not None:
                entry["message"] = {"content": content}
            entries.append(entry)
            return entry

        names = unknown(r)
        if names:  # without a uuid, so that it can't mark the end of an export
            entries.append(dict(base, kind="unknown", type="user", unknown=names))
        if event in ("session.start", "session.resume", "session.model_change"):
            version = string(data.get("copilotVersion")) or version
            model = string(data.get("newModel") or data.get("selectedModel")) or model
            effort = string(data.get("reasoningEffort")) or effort
        elif event == "session.auto_mode_resolved":
            chosen = string(data.get("chosenModel"))
            if not chosen:
                notes.append("Copilot automatic model selection has no recorded model.")
            if chosen and not sub:
                model = chosen
            notice = string(data.get("selectionReason"))
            if notice:
                emit("assistant", [{"type": "text", "text": notice}], model=chosen, effort=effort, synthetic=True)
            elif chosen:
                emit("", model=chosen)
        elif event == "user.message":
            source = string(data.get("source"))
            if (sub or source not in ("", "user") or data.get("isAutopilotContinuation")
                    or data.get("agentAuthored")):
                if not sub and source == "skill-ai-commit" and prompt:
                    prompt["skill"] = True
                continue
            shell = data.get("agentMode") == "shell"
            content = message_parts(data)
            prompt = emit("shell" if shell else "prompt", content,
                          skill=skill_next or bool(SKILL.match(content[0]["text"].lstrip())),
                          queued=data.get("delivery") in ("steering", "queued"))
            replied = skill_next = False
        elif event in ("skill.invoked", "skill.invoked_ref"):
            if not sub and data.get("name") == "ai-commit" and data.get("trigger") != "context-load":
                # Either order: the invocation may be recorded before or after the message.
                if prompt and (data.get("trigger") == "agent-invoked" or not replied):
                    prompt["skill"] = True
                else:
                    skill_next = True
        elif event == "assistant.message":
            text = string(data.get("content"))
            content = [{"type": "text", "text": text}] if text else []
            for request in map(obj, items(data.get("toolRequests"))):
                id_ = string(request.get("toolCallId"))
                inp = arguments(obj(executed.get(id_)).get("arguments", request.get("arguments")))
                block = {"type": "tool_use", "id": id_, "name": string(request.get("name")), "input": inp,
                         "summary": string(inp.get("path"))}
                calls[id_] = block
                content.append(block)
            replied = replied or not sub
            emit("assistant", content, model=string(data.get("model")) or model, effort=effort)
        elif event in ("tool.execution_complete", "human_response.recorded", "permission.completed"):
            id_ = string(data.get("toolCallId"))
            # An interruption can leave a recorded decision without a tool result.
            if event != "tool.execution_complete" and id_ in completed:
                continue
            if event == "permission.completed" and id_ not in denied:
                continue
            call, result = calls.get(id_, {}), obj(data.get("result"))
            success = data.get("success") is True
            block = {"type": "tool_result", "tool_use_id": id_, "is_error": not success, "content": ""}
            if call.get("name") in ("ask_user", "exit_plan_mode"):
                block["content"] = string(result.get("content"))
                recorded = responses.get(id_)
                if recorded:
                    block["response"], block["actor"] = obj(recorded.get("response")), recorded.get("actor")
                elif success:
                    notes.append("A Copilot question or plan review has no recorded response. "
                                 "It is not counted as a user decision.")
            if id_ in denied:
                block["denied"] = denied[id_]
            emit("tool_result", [block])
            if success and call.get("name") in ("create", "edit", "apply_patch"):
                emit("edit", name=call["name"], input=call["input"])
        elif event == "tool.user_requested":
            command = string(obj(data.get("arguments")).get("command"))
            if command and not sub:
                prompt, replied = emit("shell", [{"type": "text", "text": command}]), False
        elif event == "session.usage_record":
            usage = obj(data.get("usage"))
            if not sub:
                effort = string(usage.get("reasoningEffort")) or effort
            found = counts(usage)
            if found is None:
                notes.append("Copilot usage missing or inconsistent. Token totals are incomplete.")
            else:
                emit("usage", usage=found, model=string(usage.get("model")) or model,
                     response_id=string(obj(usage.get("accounting")).get("usageId")))
        elif event == "session.compaction_complete":
            if data.get("success") is True and not sub:
                emit("compact")
            used = obj(data.get("compactionTokensUsed"))
            if used:
                found = counts(used)
                if found is None:
                    notes.append("Copilot compaction usage is incomplete. Token totals are too low.")
                else:
                    emit("usage", usage=found, model=string(used.get("model")) or model, response_id="")
        elif event == "abort" and data.get("reason") in INTERRUPTS and not sub:
            emit("interrupt")
    return entries


def subagents(s: dict, children: dict, ignored: set[str], notes: list[str]) -> list[dict]:
    """Their events are in the session's file and marked with an agent ID."""
    return [e for e in s["entries"] if e.get("isSidechain")
            and (ts := parse_ts(e.get("timestamp"))) and s["t0"] <= ts <= s["t1"]]


# ------------------------------------------------------------------------ cost

def usage(entries):
    return {e["response_id"] or e["uuid"]: dict(e["usage"], model=e["model"] or "unknown")
            for e in entries if e.get("kind") == "usage"}


def price(m: dict, prices: dict) -> dict[str, float] | None:
    if m["credits"] is None:
        return None
    # The exporter divides by a million. Only itemize if the rows explain the entire charge.
    factor = prices["ai_credit_usd"] * 1e6
    unitemized = {"unitemized": m["credits"] * factor}
    charge = dict.fromkeys(TOKEN_FIELDS, 0.0)
    for row in map(obj, m["details"]):
        kind = string(row.get("tokenType"))
        n, rate, size = (row.get(k) for k in ("tokenCount", "costPerBatch", "batchSize"))
        if kind not in charge or not all(map(amount, (n, rate, size))) or not size:
            return unitemized
        charge[kind] += n * rate / size
    if not m["details"] or sum(charge.values()) / 1e9 != m["credits"]:
        return unitemized
    return {k: v / 1e9 * factor for k, v in charge.items()}


# ----------------------------------------------------------------------- edits

def replace_once(content: str, old: str, new: str) -> str | None:
    """Reject ambiguous matches, even when they overlap."""
    first = content.find(old)
    if first < 0 or first != content.rfind(old):
        return None
    return content.replace(old, new, 1)


def patched(content: str, hunks: str) -> str | None:
    """Apply the hunks of an apply_patch call. None unless each fits in exactly one place."""
    content = "\n" + content
    for hunk in re.split(r"(?m)^@@.*\n?", hunks):
        lines = [line for line in hunk.splitlines() if not line.startswith("***")]
        if not lines:
            continue
        old = "".join(line[1:] + "\n" for line in lines if not line.startswith("+"))
        new = "".join(line[1:] + "\n" for line in lines if not line.startswith("-"))
        if not old:
            return None
        content = replace_once(content, "\n" + old, "\n" + new)
        if content is None:
            return None
    return content[1:]


def edit_tracker(entries, root: Path):
    """Follows files the AI created. Copilot doesn't record what an older file contained."""
    def file(files: dict, name: str):
        try:
            rel = Path(os.path.realpath(root / name)).relative_to(root).as_posix()
        except ValueError:
            return None  # outside the repository
        return files.setdefault(rel, {"content": None, "between": 0})

    def apply(e: dict, files: dict) -> None:
        if e.get("kind") != "edit":
            return
        name, inp = e["name"], e["input"]
        if name == "apply_patch":
            patch = string(inp.get("input") or inp.get("patch"))
            parts = PATCH_SECTION.split(patch)
            for action, target, body in zip(parts[1::3], parts[2::3], parts[3::3]):
                f = file(files, target.strip())
                if f is None:
                    continue
                if action == "Add":
                    f["content"] = "".join(line[1:] + "\n" for line in body.splitlines() if line.startswith("+"))
                elif action == "Delete" or "*** Move to:" in body:
                    f["content"] = None
                elif f["content"] is not None:
                    f["content"] = patched(f["content"], body)
            return
        f = file(files, string(inp.get("path")))
        if f is None:
            return
        if name == "create":
            f["content"] = string(inp.get("file_text"))
            return
        old, new = string(inp.get("old_str")), string(inp.get("new_str"))
        f["content"] = replace_once(f["content"], old, new) if f["content"] is not None and old else None

    return apply


# -------------------------------------------------------------- what was said

def fields(schema) -> list[dict]:
    """The fields of an ask_user form: name, question and the labels of its options."""
    found = []
    for name, spec in obj(obj(schema).get("properties")).items():
        spec = obj(spec)
        many = obj(spec.get("items"))
        choices = items(spec.get("oneOf") or many.get("anyOf"))
        labels = {obj(c).get("const"): obj(c).get("title") or obj(c).get("const") for c in choices}
        values = items(spec.get("enum") or many.get("enum"))
        titles = items(spec.get("enumNames"))
        labels.update({v: titles[i] if i < len(titles) else v for i, v in enumerate(values)})
        found.append({"name": name, "question": spec.get("title") or name, "labels": labels})
    return found


def shown(value, labels: dict) -> str:
    if isinstance(value, list):
        return ", ".join(shown(v, labels) for v in value)
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(labels.get(value, value)) if isinstance(value, (str, int, float)) else json.dumps(value)


def by_user(result: dict) -> bool:
    return bool(result.get("response")) and result.get("actor") == "human_response"


def refused(response: dict) -> bool:
    return bool(response.get("action") or response.get("dismissed"))


def plan(inp: dict, response: dict) -> str:
    if response.get("planContent"):
        return str(response["planContent"]).strip()
    summary = str(response.get("summary") or inp.get("summary") or "").strip()
    return (summary + "\n\n" if summary else "") + "*(The full plan is not recorded in the transcript.)*"


def question(inp: dict, result: dict) -> str:
    response = obj(result.get("response"))
    answered = by_user(result) and not refused(response)
    message = str(response.get("message") or inp.get("message") or "")
    asked = str(response.get("question") or inp.get("question") or "")
    if message:
        form = fields(response.get("requestedSchema") or inp.get("requestedSchema"))
        options = [{"question": f["question"], "options": list(f["labels"].values())} for f in form]
        out = message if answered else message + "\n\n" + answers_text(options)
    else:
        choices = items(response.get("choices") or inp.get("choices"))
        out = "" if answered else answers_text([{"question": asked, "options": choices}])
    if not answered and not result.get("is_error"):
        if response.get("content") or response.get("answer"):
            out += "\n\n*Answered automatically, not by the user.*"
        elif not response and result.get("content"):
            out += f"\n\n*Recorded result:* {result['content']}"
    return out


def spoken(block, result, detail):
    name, inp = block.get("name"), obj(block.get("input"))
    if name == "task_complete":
        return "" if result.get("is_error") else str(inp.get("summary") or "")
    if name == "ask_user":
        return question(inp, result)
    if name == "exit_plan_mode":
        response = obj(result.get("response"))
        if result.get("is_error") and not response:
            return ""
        out = "**📋 Proposed plan**\n\n" + plan(inp, response)
        if response and not by_user(result):
            out += "\n\n*Answered automatically, not by the user.*"
        elif not response and result.get("content"):
            out += f"\n\n*Recorded result:* {result['content']}"
        return out
    return ""


def decision(name, inp, text, result, detail, summary):
    response = obj(result.get("response"))
    if "denied" in result:
        return "tool_calls_rejected", f"rejected `{name}` {summary}".rstrip(), result["denied"]
    if not by_user(result):
        return "", "", ""
    if name == "exit_plan_mode":
        feedback = str(response.get("feedback") or "")
        if response.get("approved") is True:
            return "plans_approved", "approved the plan", feedback
        if response.get("approved") is False:
            return "plans_rejected", "rejected the plan", feedback
    if name == "ask_user":
        if refused(response):
            return "tool_calls_rejected", "declined to answer Copilot's question", ""
        if response.get("responseKind") == "user_input":
            answers = [{"question": response.get("question"), "options": items(response.get("choices")),
                        "answer": response.get("answer")}]
        else:
            content = obj(response.get("content"))
            answers = [{"question": f["question"], "options": list(f["labels"].values()),
                        "answer": shown(content[f["name"]], f["labels"]) if f["name"] in content else None}
                       for f in fields(response.get("requestedSchema") or inp.get("requestedSchema"))]
        return "answers", "answered Copilot's question", answers_text(answers)
    return "", "", ""
