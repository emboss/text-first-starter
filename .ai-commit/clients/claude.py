"""Claude Code project discovery and transcript interpretation."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from transcript import (TOKEN_FIELDS, answers_text, blocks, changed_lines, content_of, load_jsonl, parse_ts,
                        text_of)

NAME, ASSISTANT, PROVIDER = "Claude Code", "Claude", "anthropic"
VERSION_FIELD = "claude_code_version"
SKILL_NAME = "ai-commit"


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


def discover(root: Path, session: str, notes: list[str]) -> tuple[dict[str, Path], dict]:
    projects = claude_home() / "projects"
    prefix = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    paths = {p.stem: p for p in sorted(projects.glob(prefix + "*/*.jsonl")) if started_in(p, root)}
    if session and session not in paths:
        # The session the user is in, started in a parent folder or another worktree.
        paths.update({p.stem: p for p in projects.glob("*/*.jsonl") if p.stem == session})
    return paths, {}


def read(path: Path, paths: dict, notes: list[str]) -> list[dict]:
    entries = load_jsonl(path)
    for e in entries:
        k = kind(e)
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


COMMAND_NAME_RE = re.compile(r"<command-name>(.*?)</command-name>", re.S)
COMMAND_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
OUTPUT_TAGS = ("<local-command-stdout>", "<local-command-stderr>", "<bash-stdout>", "<bash-stderr>")
NOT_TYPED = ("<local-command-caveat>", "<task-notification>")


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
    if t != "user":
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
    if kind(e) != "command":
        return False
    return COMMAND_NAME_RE.search(text_of(e)).group(1).strip().lstrip("/") == SKILL_NAME


def usage(entries: list[dict]) -> dict[str, dict]:
    """One API response is split over several JSONL lines that repeat its
    usage; deduplicate by message id and keep the maximum per field."""
    per_msg: dict[str, dict] = {}
    for e in entries:
        if e.get("type") != "assistant":
            continue
        msg = e.get("message") or {}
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


def price(m: dict, rates: dict) -> dict[str, float] | None:
    rate = rates.get(re.sub(r"(-\d{8})?(\[\w+\])?$", "", m["model"]))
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
