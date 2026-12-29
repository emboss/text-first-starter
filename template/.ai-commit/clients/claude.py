"""Claude Code project discovery and transcript interpretation."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from transcript import (TOKEN_FIELDS, answers_text, blocks, changed_lines, content_of, load_jsonl, message_of,
                        parse_ts, text_of, type_name)

NAME, ASSISTANT, PROVIDER = "Claude Code", "Claude", "anthropic"
PRICE_NOTE = "API list prices as of {date}; a subscription is billed differently"
VERSION_FIELD = "claude_code_version"
SKILL_NAME = "ai-commit"


# What transcripts consist of, see "When a format changes" in
# https://github.com/emboss/text-first-starter/blob/main/doc/skills/ai-commit/README.md
USED = frozenset(("user", "assistant", "attachment/queued_command", "system/compact_boundary",
                  "system/local_command"))
IGNORED = frozenset((
    # Bookkeeping without conversation. "summary" and "progress" come from older versions.
    "ai-title", "api-request", "api-request-blob", "api-request-route", "api-request-shape", "atis-latch",
    "call-started", "cost-state", "custom-title", "data-flow-incomplete", "data-flow-records", "declined-call",
    "derived-from", "file-history-delta", "file-history-snapshot", "last-prompt", "mode", "permission-mode", "progress",
    "queue-operation", "session-owner", "summary", "tools-used", "attachment/thinking_drop",
    "system/api_error", "system/away_summary", "system/informational", "system/turn_duration",
    # Context that Claude Code adds by itself
    *("attachment/" + name for name in (
        "agent_listing_delta", "already_read_file", "auto_mode", "auto_mode_exit", "command_permissions",
        "compact_file_reference", "credential_org", "critical_system_reminder", "date", "deferred_tools_delta",
        "deferred_tools_record", "diagnostics", "dynamic_skill", "edited_text_file", "environment", "file",
        "instructions", "invoked_skills",
        "mcp_instructions_delta", "model", "opened_file_in_ide", "plan_mode", "plan_mode_exit", "prompt_snapshot",
        "remote_session_change", "session_context", "skill_listing", "total_tokens_reminder"))))
BLOCKS = {"user": {"text", "image", "tool_result"},
          "assistant": {"text", "thinking", "redacted_thinking", "tool_use"},
          "tool_result": {"text", "image", "tool_reference"}}
ORIGINS = {"human", "task-notification"}
QUEUED = {"prompt", "task-notification"}
# Objects whose fields check_formats.py compares as well
INSIDE = {"message", "message.usage", "message.usage.cache_creation", "attachment", "attachment.origin", "origin",
          "commandRun"}


def record_type(e: dict) -> str:
    if e.get("type") == "system":
        return type_name("system", e.get("subtype"))
    if e.get("type") == "attachment":
        return type_name("attachment", (e.get("attachment") or {}).get("type"))
    return type_name(e.get("type"))


def record_version(e: dict) -> str:
    return e["version"] if isinstance(e.get("version"), str) else ""


def unknown(e: dict) -> list[str]:
    """Names of everything in this entry that the reader has no rule for."""
    name = record_type(e)
    if name not in USED:
        return [] if name in IGNORED else [name]
    if e.get("isMeta") or e.get("isCompactSummary"):
        return []
    if name == "system/local_command":
        text = e["content"].lstrip() if isinstance(e.get("content"), str) else ""
        known = text.startswith(OUTPUT_TAGS) or text.startswith("<command-") and COMMAND_NAME_RE.search(text)
        return [] if known else [f"{name} without a known tag"]
    found = []
    source = e.get("attachment") if name.startswith("attachment/") else e
    origin = (source.get("origin") or {}).get("kind", "human")
    if origin not in ORIGINS:
        found.append(f"{name}.origin/{type_name(origin)}")
    if source is not e and source.get("commandMode", "prompt") not in QUEUED:
        found.append(f"{name}.commandMode/{type_name(source['commandMode'])}")
    if name in BLOCKS:
        found += unknown_blocks(name, content_of(e)) if "content" in message_of(e) else [f"{name} without message.content"]
    return found


def unknown_blocks(owner: str, content) -> list[str]:
    if isinstance(content, str) or content is None:
        return []
    found = []
    for b in content if isinstance(content, list) else [content]:
        t = b.get("type") if isinstance(b, dict) else None
        if t not in BLOCKS[owner]:
            found.append(f"{owner}.content/{type_name(t)}")
        elif t == "tool_result":
            found += unknown_blocks(t, b.get("content"))
    return found


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def started_in(path: Path, repo_root: Path) -> bool:
    """Whether the session ran in this repository. The directory name alone is
    ambiguous: /code/app and /code/app-2 share a prefix."""
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                cwd = json.loads(line).get("cwd")
            except (json.JSONDecodeError, AttributeError):
                continue
            if cwd:
                return Path(cwd) == repo_root or repo_root in Path(cwd).parents
    return False


def transcripts() -> list[Path]:
    projects = claude_home() / "projects"
    return sorted([*projects.glob("*/*.jsonl"), *projects.glob("*/*/subagents/*.jsonl")])


def discover(root: Path, session: str, notes: list[str]) -> tuple[dict[str, Path], dict]:
    projects = claude_home() / "projects"
    prefix = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    paths = {p.stem: p for p in sorted(projects.glob(prefix + "*/*.jsonl")) if started_in(p, root)}
    if session and session not in paths:
        # The session the user is in, started in a parent folder or another worktree.
        paths.update({p.stem: p for p in projects.glob("*/*.jsonl") if p.stem == session})
    return paths, {}


def read(path: Path, paths: dict, notes: list[str]) -> list[dict]:
    entries = with_commands(load_jsonl(path, notes))
    for e in entries:
        k = kind(e)
        e["unknown"] = unknown(e)
        e["synthetic"] = str(message_of(e).get("model")).startswith("<")  # not from the API
        e["skill"] = is_skill_invocation(e)  # needs the original text
        if e.get("subtype") == "compact_boundary":
            k = "compact"
        elif e.get("type") == "attachment" and k == "prompt":
            e.update(message={"content": e["attachment"]["prompt"]}, queued=True)
        elif k in ("command", "shell", "output"):
            text = user_text(text_of(e)) if k == "command" else plain_output(text_of(e))
            e["message"] = {"content": text}
        e["kind"] = k
    return entries


def with_commands(entries: list[dict]) -> list[dict]:
    """Newer versions record local commands and their output as system entries. Give these the shape of the user's
    messages, and add the command where only its output names it."""
    out, command = [], ""
    for e in entries:
        if record_type(e) == "system/local_command" and not unknown(e):
            e["message"] = {"content": e.get("content")}
            run = e.get("commandRun")
            name = str(run.get("command") or "").strip().lstrip("/") if isinstance(run, dict) else ""
            if name and name != command and kind(e) == "output":
                text = f"<command-name>/{name}</command-name><command-args>{run.get('args') or ''}</command-args>"
                out.append({**e, "uuid": f"{e.get('uuid')}-command", "message": {"content": text}})
        if k := kind(e):
            command = command_name(e) if k == "command" else ""
        out.append(e)
    return out


COMMAND_NAME_RE = re.compile(r"<command-name>(.*?)</command-name>", re.S)
COMMAND_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
OUTPUT_TAGS = ("<local-command-stdout>", "<local-command-stderr>", "<bash-stdout>", "<bash-stderr>")
NOT_TYPED = ("<local-command-caveat>", "<task-notification>")
TAGS = frozenset((*(tag.strip("<>") for tag in OUTPUT_TAGS + NOT_TYPED),
                  "command-name", "command-message", "command-args", "bash-input", "system-reminder"))


def kind(e: dict) -> str:
    """What a transcript entry is: prompt, command (/x), shell (!x), output (of
    those two), interrupt, tool_result, assistant, or "" for everything else."""
    t = e.get("type")
    if e.get("isSidechain") or e.get("isMeta") or e.get("isCompactSummary"):
        return ""
    if t == "assistant":
        return t
    if t == "attachment":  # typed while Claude was working, delivered mid-turn
        a = e.get("attachment") or {}
        typed = a.get("type") == "queued_command" and a.get("commandMode", "prompt") == "prompt" \
            and not a.get("isMeta") and (a.get("origin") or {}).get("kind", "human") == "human"
        return "prompt" if typed and a.get("prompt") else ""
    if t != "user" and record_type(e) != "system/local_command":
        return ""
    content = blocks(content_of(e))
    if any(b.get("type") == "tool_result" for b in content):
        return "tool_result"
    text = text_of(e).lstrip()
    if text.startswith(OUTPUT_TAGS):
        return "output"
    if text.startswith(NOT_TYPED) or (e.get("origin") or {}).get("kind", "human") != "human":
        return ""
    if text.startswith("[Request interrupted by user"):
        return "interrupt"
    if text.startswith("<bash-input>"):
        return "shell"
    if text.startswith("<command-") and COMMAND_NAME_RE.search(text):
        return "command"
    return "prompt" if text or any(b.get("type") == "image" for b in content) else ""


def is_skill_invocation(e: dict) -> bool:
    return kind(e) == "command" and command_name(e) == SKILL_NAME


def command_name(e: dict) -> str:
    return COMMAND_NAME_RE.search(text_of(e)).group(1).strip().lstrip("/")


def usage(entries: list[dict]) -> dict[str, dict]:
    """One API response is split over several JSONL lines that repeat its
    usage; deduplicate by message id and keep the maximum per field."""
    per_msg: dict[str, dict] = {}
    for e in entries:
        if e.get("type") != "assistant":
            continue
        msg = message_of(e)
        counts, model = msg.get("usage"), msg.get("model")
        if not counts or not model or model.startswith("<"):
            continue  # "<synthetic>" = locally generated, no API call
        key = msg.get("id") or e.get("requestId") or e.get("uuid")
        cur = per_msg.setdefault(key, {"model": model, "cache_write_1h": 0, **{k: 0 for k in TOKEN_FIELDS}})
        for k, field in TOKEN_FIELDS.items():
            cur[k] = max(cur[k], int(counts.get(field) or 0))
        one_hour = (counts.get("cache_creation") or {}).get("ephemeral_1h_input_tokens")
        cur["cache_write_1h"] = max(cur["cache_write_1h"], int(one_hour or 0))
        cur["fast"] = counts.get("speed") == "fast"
        cur["us_only"] = counts.get("inference_geo") == "us"
    return per_msg


def price(m: dict, pricing: dict) -> dict[str, float] | None:
    rate = pricing["models"].get(re.sub(r"(-\d{8})?(\[\w+\])?$", "", m["model"]))
    if not rate:
        return None
    factor = rate.get("fast_multiplier", 1) if m["fast"] else 1
    long_prompt = rate.get("long_prompt")
    if long_prompt and m["input"] + m["cache_write"] + m["cache_read"] > long_prompt["over_tokens"]:
        factor *= long_prompt["multiplier"]
    if m["us_only"]:
        factor *= 1.1
    one_hour = min(m["cache_write_1h"], m["cache_write"])
    writes = one_hour * rate["cache_write_1h"] + (m["cache_write"] - one_hour) * rate["cache_write_5m"]
    return {"cache_write": writes * factor, **{k: m[k] * rate[k] * factor for k in ("input", "output", "cache_read")}}


def subagents(s: dict, children: dict, ignored: set[str], notes: list[str]) -> list[dict]:
    """Subagent activity inside the slice's time window: sidechain lines in the
    main file (older versions) and <session>/subagents/*.jsonl (newer)."""
    found = [e for e in s["entries"] if e.get("isSidechain")]
    sub_dir = s["path"].with_suffix("") / "subagents"
    if sub_dir.is_dir():
        for p in sorted(sub_dir.glob("*.jsonl")):
            found.extend(load_jsonl(p))
    return [e for e in found if (ts := parse_ts(e.get("timestamp"))) and s["t0"] <= ts <= s["t1"]]


def edit_tracker(entries: list[dict], root: Path):
    """Replays the successful Write and Edit calls."""
    results = {b.get("tool_use_id"): (b, e.get("toolUseResult")) for e in entries if e.get("type") == "user"
               for b in blocks(content_of(e)) if b.get("type") == "tool_result"}
    done = set()

    def apply(e: dict, files: dict) -> None:
        if e.get("type") != "assistant":
            return
        for b in blocks(content_of(e)):
            if b.get("type") != "tool_use" or b.get("name") not in ("Write", "Edit") or b.get("id") in done:
                continue
            result, detail = results.get(b["id"], (None, None))
            if result is None or result.get("is_error"):
                continue  # rejected, failed or never ran
            done.add(b["id"])
            inp, detail = b.get("input") or {}, detail if isinstance(detail, dict) else {}
            try:
                rel = Path(os.path.realpath(inp["file_path"])).relative_to(root).as_posix()
            except (KeyError, ValueError):
                continue  # outside the repository
            apply_edit(files.setdefault(rel, {"content": None, "between": 0}), b["name"], inp, detail)

    return apply


def apply_edit(f: dict, name: str, inp: dict, detail: dict) -> None:
    before = detail.get("originalFile")
    before = before if isinstance(before, str) else None
    if f["content"] is not None and before is not None:
        f["between"] += changed_lines(f["content"], before)
    if name == "Write":
        f["content"] = str(inp.get("content", ""))
        return
    base = before if before is not None else f["content"]
    # What Claude proposed: the result differs if the user changed it before accepting.
    old, new = inp.get("old_string") or "", inp.get("new_string") or ""
    if base is not None and old not in base:
        old = detail.get("oldString") or old  # e.g. normalized quotes
    if base is None or old not in base:
        f["content"] = None
    elif old:
        f["content"] = base.replace(old, new) if inp.get("replace_all") else base.replace(old, new, 1)
    else:
        f["content"] = new


def user_text(text: str) -> str:
    name = COMMAND_NAME_RE.search(text) if text.lstrip().startswith("<command-") else None
    if not name:
        return text.strip()
    args = COMMAND_ARGS_RE.search(text)
    return f"`{(name.group(1).strip() + ' ' + (args.group(1).strip() if args else '')).strip()}`"


def plain_output(text: str) -> str:
    return re.sub(r"</?(?:local-command|bash)-(?:stdout|stderr|input)>", "", text).strip()


REJECTED_RE = re.compile(r"^(?:The user doesn't want to (?:proceed|take)|Permission for this tool use was denied"
                         r"(?=.*[Tt]he user said:)|The agent proposed a plan that was rejected)", re.S)


def spoken(block: dict, result: dict, detail) -> str:
    """What a tool call told the user: a plan, or questions without a recorded answer (the others are decisions)."""
    name, inp = block.get("name"), block.get("input") or {}
    if "<tool_use_error>" in str(result.get("content")):
        return ""  # an invalid call, never shown to the user
    if name == "ExitPlanMode":
        # The input can be empty, because the plan is in a file. An approval still repeats it in the result.
        plan = inp.get("plan") or (detail.get("plan") if isinstance(detail, dict) else "")
        return "**📋 Proposed plan**\n\n" + (str(plan).strip() if plan else "*(Its text is not recorded in the transcript.)*")
    if name == "AskUserQuestion" and (not result or result.get("is_error")):
        return answers_text([{"question": q.get("question", ""), "options": [o.get("label", "") for o in blocks(q.get("options"))]}
                             for q in blocks(inp.get("questions"))])
    return ""


def decision(name: str, inp: dict, text: str, result: dict, detail, summary: str) -> tuple[str, str, str]:
    """A tool call the user decided on -> (type, heading, visible Markdown).
    The type is "" if the user had no say in it."""
    rejected = bool(result.get("is_error") and REJECTED_RE.match(text))
    said = re.search(r"[Tt]he user said:\s*(.*)", text, re.S) if rejected else None
    feedback = said.group(1).strip() if said else ""
    if name == "AskUserQuestion" and not result.get("is_error"):
        detail = detail if isinstance(detail, dict) else {}
        answers, notes, out = detail.get("answers"), detail.get("annotations") or {}, []
        if not isinstance(answers, dict):
            return "answers", "answered Claude's question", text
        for q in inp.get("questions") or []:
            question = q.get("question", "")
            out.append({"question": question, "answer": answers.get(question),
                        "options": [o.get("label", "") for o in q.get("options") or []],
                        "note": (notes.get(question) or {}).get("notes")})
        return "answers", "answered Claude's question", answers_text(out)
    if name == "ExitPlanMode":
        if rejected:
            return "plans_rejected", "rejected the plan", feedback
        if not result.get("is_error"):
            return "plans_approved", "approved the plan", ""
    if rejected and "stopped while running" not in text:
        return "tool_calls_rejected", f"rejected `{name}` {summary}".rstrip(), feedback
    return "", "", ""
