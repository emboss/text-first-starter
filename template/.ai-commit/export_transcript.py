#!/usr/bin/env python3
"""Export the AI conversation since the last commit to doc/ai-log/
and prepare the commit message. Never commits.

What it does:
  1. Finds unexported sessions for the requested client in this repository.
  2. Drops the turns that invoked this skill itself.
  3. Masks secrets, then renders Markdown: prompts, replies and the user's
     decisions in full, tool calls collapsed; adds metadata, tokens and cost.
  4. Writes doc/ai-log/<date>-<slug>.md and stages it (git add).
  5. Stores the commit message (placeholder or proposal, plus trailers) for the
     Git hooks in .githooks/, which insert it on the next `git commit`.

Local files, never committed:
  $GIT_DIR/ai-log/state.json                 what is exported, what is pending
  $GIT_DIR/ai-log/replaced/                  hand-edited logs that a re-run replaced
  $GIT_COMMON_DIR/ai-log/redact.txt          optional: literal strings to mask, one per line
  $GIT_COMMON_DIR/ai-log/ignore-sessions.txt optional: session ids never to export, one per line

The clients (Claude Code, Codex) are described in clients/__init__.py.

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # importing the modules must not write into the repository

import checks  # noqa: E402
from clients import CLIENTS  # noqa: E402
from transcript import TOKEN_FIELDS, answers_text, blocks, changed_lines, content_of, parse_ts, text_of  # noqa: E402

LOG_DIR = "doc/ai-log"
HOOKS_DIR = ".githooks"
HOOKS = ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit")
HUMAN_EDITS = ("none", "minor", "major")
MAX_OUTPUT_LINES = 60
MAX_OUTPUT_CHARS = 4000
MAX_SUMMARY_CHARS = 90
STATE_KEEP = 500  # how many exported end markers to remember
MINOR_LINES, MINOR_SHARE = 20, 0.10  # up to the larger of the two counts as "minor"

FORMAT_HINT = "If the client was updated, its transcript format may have changed: python3 .ai-commit/check_formats.py"
SUBJECT_PLACEHOLDER = "<Subject: what changed and why. Replace this line.>"


# --------------------------------------------------------------------------- git

def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        sys.exit(f"error: git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


def git_path(name: str) -> Path:
    return Path.cwd() / git("rev-parse", "--git-path", name)


def inactive_hooks() -> list[str]:
    """Our hooks that Git doesn't run, neither directly nor through a hook of the user that calls them."""
    folder = git_path("hooks")  # respects core.hooksPath

    def is_active(name: str) -> bool:
        def calls_ours(text: str) -> bool:
            code = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
            return any(f"{HOOKS_DIR}/{name}" in line or "commit_hooks.py" in line for line in code)

        if os.access(folder / name, os.X_OK):
            files = [folder / name]
            if folder.name == "_":  # Husky: generated files that run the ones in the folder above
                files.append(folder.parent / name)
            if any(calls_ours(f.read_text(encoding="utf-8", errors="replace")) for f in files if f.is_file()):
                return True
        # Hooks in the Git config. Before Git 2.54 there are none, and the command fails.
        configured = git("hook", "list", name, check=False).splitlines()
        return any(calls_ours(git("config", "--get", f"hook.{hook}.command", check=False)) for hook in configured)

    return [name for name in HOOKS if not is_active(name)]


def shared_config_lines(name: str) -> list[str]:
    """Lines of a local config file that all worktrees share."""
    f = Path.cwd() / git("rev-parse", "--git-common-dir") / "ai-log" / name
    if not f.exists():
        return []
    return [l.strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


def ever_committed(rel_path: str) -> bool:
    return bool(git("rev-list", "-1", "--all", "--", rel_path, check=False))


# ------------------------------------------------------------------------- state

def load_state() -> dict:
    f = git_path("ai-log/state.json")
    state = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    if "progress" not in state:
        old = {k: state.pop(k) for k in ("exported", "deferred", "settled_at") if k in state}
        state["progress"] = {"claude": old}
    state.setdefault("pending", None)
    return state


def save_state(state: dict) -> None:
    f = git_path("ai-log/state.json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(state, indent=2), encoding="utf-8")


def settle(state: dict) -> None:
    """The pending log is committed: its conversation will not be exported again."""
    pending = state["pending"]
    updates = pending.get("updates")
    if updates is None:  # an export prepared by the Claude-only version
        updates = {"claude": {"markers": pending["markers"], "deferred": pending["deferred"]}}
    for client, update in updates.items():
        progress = state["progress"].setdefault(client, {})
        progress["exported"] = (progress.get("exported", []) + list(update["markers"].values()))[-STATE_KEEP:]
        progress["deferred"] = update["deferred"]
        progress["settled_at"] = pending["exported_at"]
    state["pending"] = None


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ transcripts

def starts_turn(e: dict) -> bool:
    return e.get("kind") in ("prompt", "command", "shell", "answer")


def count_prompts(entries: list[dict]) -> int:
    """Prompts, plus slash commands the assistant replied to (skills). Commands handled
    locally (/model), shell commands and interruptions are not prompts."""
    n, command_open = 0, False
    for e in entries:
        k = e.get("kind")
        if k == "prompt":
            n, command_open = n + 1, False
        elif k == "command":
            command_open = True
        elif k in ("output", "shell"):
            command_open = False
        elif k == "assistant" and command_open:
            n, command_open = n + 1, False
    return n


# --------------------------------------------------------------------- slicing

def first_new(main: list[dict], exported: set[str], cutoff: datetime | None) -> int:
    """Index of the first entry that no committed log contains. The cutoff
    only applies to sessions without an exported marker."""
    start = next((i + 1 for i in range(len(main) - 1, -1, -1) if main[i]["uuid"] in exported), None)
    if start is None:
        start = 0
        while cutoff and start < len(main) and (parse_ts(main[start].get("timestamp")) or cutoff) <= cutoff:
            start += 1
    return start


def select_slice(new: list[dict]) -> list[dict]:
    """The conversation, starting at something the user typed, without the
    turns that invoked this skill."""
    start = next((i for i, e in enumerate(new) if starts_turn(e)), len(new))
    out: list[dict] = []
    skipping = False
    for e in new[start:]:
        if starts_turn(e):
            skipping = e.get("skill", False)
        if not skipping:
            out.append(e)
    return out


def has_user_input(entries: list[dict]) -> bool:
    return bool(count_prompts(entries)) or any(e.get("kind") == "answer" for e in entries)


def collect_sessions(client: str, root: Path, session_id: str, state: dict, ignored: set[str], notes: list[str],
                     required: bool = True) -> list[dict]:
    """Select uncommitted conversation separately for each client's history."""
    module = CLIENTS[client]
    paths, children = module.discover(root, session_id, notes)
    if not paths and not required:
        return []
    if session_id and session_id not in paths:
        sys.exit(f"error: no readable {module.NAME} session with that ID")
    if not paths:
        sys.exit(f"error: no {module.NAME} transcripts found for this repository")
    current = session_id or max(paths, key=lambda sid: paths[sid].stat().st_mtime)
    progress = state["progress"].get(client, {})
    cutoff = parse_ts(progress.get("settled_at")) or last_log_commit_time(module.VERSION_FIELD)
    exported = set(progress.get("exported", []))
    found, seen = [], set()
    for sid in [current, *(name for name in paths if name != current)]:
        if sid in ignored or f"{client}:{sid}" in ignored:
            if required and current == sid:
                sys.exit("error: current session is in ignore-sessions.txt")
            continue
        own: list[str] = []  # only reported if the session matters for this log
        try:
            entries = module.read(paths[sid], paths, own)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as err:
            if required and sid == current:
                sys.exit(f"error: unreadable current {module.NAME} transcript ({type(err).__name__})\n{FORMAT_HINT}")
            notes.append(checks.FormatNote(f"Skipped an unreadable {module.NAME} transcript."))
            continue
        if required and sid == current and not any(starts_turn(e) for e in entries):
            sys.exit("\n".join([f"error: no readable user turns in the current {module.NAME} session",
                                *checks.unknown_entries(module.NAME, entries), FORMAT_HINT]))
        main = [e for e in entries if e.get("uuid") and not e.get("isSidechain") and e["uuid"] not in seen]
        first = first_new(main, exported, None if sid in progress.get("deferred", []) else cutoff)
        piece = select_slice(main[first:])
        # Unknown entries may lack what `main` requires, so look at everything from there on.
        begin = next((i for i, e in enumerate(entries) if first < len(main) and e is main[first]), len(entries))
        own += checks.unknown_entries(module.NAME, entries[begin:])
        if not has_user_input(piece):
            if not first and not has_user_input(main):
                notes += checks.no_prompts(module.NAME, main)
            if required and sid == current:
                notes += own
            continue
        own += checks.implausible(module.NAME, piece, module.usage(piece))
        notes += own
        seen.update(e["uuid"] for e in main)
        stamps = [t for t in (parse_ts(e.get("timestamp")) for e in piece) if t]
        if not stamps:
            sys.exit(f"error: missing timestamps in {module.NAME} transcript")
        s = dict(client=client, id=sid, path=paths[sid], entries=entries, piece=piece, end=main[-1]["uuid"],
                 t0=min(stamps), t1=max(stamps), current=required and sid == current)
        s["sub"] = module.subagents(s, children, ignored, notes)
        found.append(s)
    return found


def session_usage(sessions: list[dict], key: str) -> dict[tuple, dict]:
    return {(s["client"], id_): dict(counts, client=s["client"])
            for s in sessions for id_, counts in CLIENTS[s["client"]].usage(s[key]).items()}


def file_versions(sessions: list[dict], root: Path) -> dict[str, dict]:
    """Merge edits chronologically, so a later unknown version supersedes an earlier known one."""
    entries = [(s["client"], e) for s in sessions for e in s["piece"] + s["sub"]]
    entries.sort(key=lambda pair: parse_ts(pair[1].get("timestamp")) or datetime.min.replace(tzinfo=timezone.utc))
    trackers = {c: CLIENTS[c].edit_tracker([e for client, e in entries if client == c], root)
                for c in {client for client, _ in entries}}
    files: dict[str, dict] = {}
    for client, e in entries:
        trackers[client](e, files)
    return files


# --------------------------------------------------------------- tokens and cost

TOKEN_LABELS = {"output": "Output", "input": "Input (uncached)", "cache_write": "Cache writes", "cache_read": "Cache reads"}


def sum_tokens(per_msg: dict[str, dict]) -> dict[str, int]:
    return {k: sum(m[k] for m in per_msg.values()) for k in TOKEN_FIELDS}


def load_pricing() -> dict:
    return json.loads((Path(__file__).parent / "pricing.json").read_text(encoding="utf-8"))


def estimate_cost(usage: dict, pricing: dict) -> tuple[dict[str, float], list[str]]:
    """USD per token category at API list prices, and the models without a price."""
    cost, unknown = {k: 0.0 for k in TOKEN_FIELDS}, set()
    for m in usage.values():
        client = CLIENTS[m["client"]]
        usd = client.price(m, pricing[client.PROVIDER]["models"])
        if usd is None:
            unknown.add(m["model"])
            continue
        for k, v in usd.items():
            cost[k] += v / 1_000_000
    return cost, sorted(unknown)


# ----------------------------------------------------------------- human edits

def plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def measure_human_edits(files: dict[str, dict], log_file: str) -> tuple[str, str]:
    """Compare the staged files with the AI's last versions -> (level, detail)."""
    names = git("-c", "core.quotePath=false", "diff", "--cached", "--name-only", "--no-renames",
                "--diff-filter=d", "-z").split("\0")
    staged = [n for n in names if n and n != log_file]
    compared = edited = lines = total = other = 0
    for name in staged:
        f = files.get(name)
        if not f or f["content"] is None:
            other += 1
            continue
        r = subprocess.run(["git", "show", f":{name}"], capture_output=True)
        n = changed_lines(f["content"], r.stdout.decode("utf-8", "replace")) + f["between"]
        compared, lines, edited = compared + 1, lines + n, edited + bool(n)
        total += len(f["content"].splitlines())
    if not compared:
        return "unspecified", "no staged file to compare with AI edits"
    level = "none" if not lines else "minor" if lines <= max(MINOR_LINES, MINOR_SHARE * total) else "major"
    detail = f"{plural(lines, 'line')} changed in {edited} of {plural(compared, 'file')} AI edited"
    if other:
        detail += f"; {plural(other, 'other file')} not compared"
    return level, detail


def human_edits_text(declared: str, level: str = "unspecified", detail: str = "") -> str:
    if declared:
        return f"{declared} (declared" + (f"; measured: {detail})" if detail else ")")
    return f"{level} (measured: {detail})" if detail else level


def update_log_human_edits(text: str, declared: str, level: str, detail: str) -> str:
    """Fill the measurement into the log's front matter and summary table."""
    head, sep, rest = text.partition("\n## Conversation\n")
    for pattern, value in ((r"^human_edits: .*$", f"human_edits: {yaml_str(declared or level)}"),
                           (r"^human_edits_measured: .*$", f"human_edits_measured: {yaml_str(detail)}"),
                           (r"^\| Human edits \|.*$", f"| Human edits | {human_edits_text(declared, level, detail)} |")):
        head = re.sub(pattern, lambda _: value, head, count=1, flags=re.M)
    return head + sep + rest


# ------------------------------------------------------------------ rendering

def fence(text: str, lang: str = "") -> str:
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    f = "`" * max(3, longest + 1)
    return f"{f}{lang}\n{text.rstrip()}\n{f}"


def truncate(text: str) -> str:
    lines = text.splitlines()
    cut = False
    if len(lines) > MAX_OUTPUT_LINES:
        lines, cut = lines[:MAX_OUTPUT_LINES], True
    out = "\n".join(lines)
    if len(out) > MAX_OUTPUT_CHARS:
        out, cut = out[:MAX_OUTPUT_CHARS], True
    if cut:
        out += f"\n… [truncated: {len(text.splitlines())} lines / {len(text)} chars in total]"
    return out


LANG_BY_EXT = {
    ".py": "python", ".kt": "kotlin", ".kts": "kotlin", ".java": "java", ".js": "javascript",
    ".ts": "typescript", ".tsx": "tsx", ".rb": "ruby", ".go": "go", ".rs": "rust", ".sh": "bash",
    ".md": "markdown", ".json": "json", ".yml": "yaml", ".yaml": "yaml", ".toml": "toml",
    ".html": "html", ".css": "css", ".sql": "sql", ".xml": "xml", ".gradle": "groovy",
}


def lang_for(path: str) -> str:
    return LANG_BY_EXT.get(Path(path).suffix.lower(), "")


def tool_summary(inp: dict, summary: str = "") -> str:
    """One line. `summary` is what the client's reader suggests."""
    for val in (summary, *(inp.get(key) for key in (
            "command", "cmd", "file_path", "notebook_path", "pattern", "query", "url",
            "description", "skill", "subject", "prompt"))):
        if isinstance(val, str) and val.strip():
            s = val.strip().splitlines()[0]
            return s if len(s) <= MAX_SUMMARY_CHARS else s[:MAX_SUMMARY_CHARS] + "…"
    return ""


def changes_diff(changes: dict) -> str:
    """The file changes of one apply_patch call as a single diff."""
    out = []
    for path, change in changes.items():
        change = change if isinstance(change, dict) else {}
        body = str(change.get("unified_diff") or change.get("content") or "")
        mark = {"add": "+", "delete": "-"}.get(change.get("type"), "")
        out += [f"--- {'/dev/null' if mark == '+' else path}",
                f"+++ {'/dev/null' if mark == '-' else change.get('move_path') or path}"]
        out += [mark + line for line in body.splitlines()]
    return "\n".join(out)


def render_tool_input(name: str, inp: dict) -> str:
    if name in ("Bash", "exec_command") and isinstance(inp.get("cmd", inp.get("command")), str):
        return fence(truncate(inp.get("cmd", inp.get("command"))), "bash")
    if name == "apply_patch" and isinstance(inp.get("changes"), dict):
        return fence(truncate(changes_diff(inp["changes"])), "diff")
    if isinstance(inp.get("input"), str) and len(inp) == 1:  # free text instead of JSON arguments
        return fence(truncate(inp["input"]), {"apply_patch": "diff", "exec": "javascript"}.get(name, ""))
    if name == "Edit" and "old_string" in inp:
        path = inp.get("file_path", "")
        diff = [f"--- {path}", f"+++ {path}"]
        diff += ["-" + l for l in str(inp["old_string"]).splitlines()]
        diff += ["+" + l for l in str(inp.get("new_string", "")).splitlines()]
        return fence(truncate("\n".join(diff)), "diff")
    if name == "Write" and "content" in inp:
        path = inp.get("file_path", "")
        return f"`{path}`\n\n" + fence(truncate(str(inp["content"])), lang_for(path))
    return fence(truncate(json.dumps(inp, indent=2, ensure_ascii=False)), "json")


def tool_result_text(block: dict) -> str:
    c = block.get("content")
    if isinstance(c, str):
        return c
    parts = []
    for b in c or []:
        if isinstance(b, dict):
            if b.get("type") == "text":
                parts.append(b.get("text", ""))
            elif b.get("type") == "image":
                parts.append("[image]")
    return "\n".join(parts)


def local_time(ts: str | None) -> str:
    t = parse_ts(ts)
    return t.astimezone().strftime("%H:%M") if t else ""


def user_parts(e: dict) -> list[str]:
    parts = [b.get("text", "").strip() if b.get("type") == "text" else "*[image]*"
             for b in blocks(content_of(e)) if b.get("type") in ("text", "image")]
    return [p for p in parts if p]


def render_conversation(entries: list[dict], client: str) -> tuple[str, Counter]:
    """-> (Markdown, number of decisions by type)"""
    module = CLIENTS[client]
    assistant = module.ASSISTANT
    results = {b.get("tool_use_id"): (b, e.get("toolUseResult")) for e in entries if e.get("kind") == "tool_result"
               for b in blocks(content_of(e)) if b.get("type") == "tool_result"}
    out: list[str] = []
    decisions: Counter = Counter()
    speaker = None
    for e in entries:
        k, time = e.get("kind"), local_time(e.get("timestamp"))
        if k == "compact":
            out.append("> *Context was compacted here.*")
        elif k == "prompt":
            queued = f" · sent while {assistant} was working" if e.get("queued") else ""
            out.append(f"### 🧑 User · {time}{queued}\n\n" + "\n\n".join(user_parts(e)))
        elif k == "command":
            out.append(f"### 🧑 User · {time}\n\n" + "\n\n".join(user_parts(e)))
        elif k == "shell":
            out.append(f"### 🧑 User · {time} · shell command\n\n" + fence(text_of(e), "bash"))
        elif k == "output":
            if text_of(e):
                out.append("<details><summary>Output</summary>\n\n" + fence(truncate(text_of(e))) + "\n\n</details>")
        elif k == "answer":
            decisions["answers"] += 1
            answers = [a for b in blocks(content_of(e)) for a in b.get("answers") or []]
            out.append(f"### 🧑 User · {time} · answered {assistant}'s question\n\n" + answers_text(answers))
        elif k == "interrupt":
            decisions["interruptions"] += 1
            out.append(f"### 🧑 User · {time} · ⏹️ interrupted {assistant}")
        elif k == "declined":
            decisions["tool_calls_rejected"] += 1
            out.append(f"### 🧑 User · {time} · rejected a tool call")
        if k != "assistant":
            speaker = speaker if k in ("", "tool_result", "usage", "edit", "compact", "unknown") else "user"
            continue
        for b in blocks(content_of(e)):
            bt = b.get("type")
            text = (b.get(bt) or "").strip() if bt in ("text", "thinking") else ""
            if not text and bt != "tool_use":
                continue
            if speaker != "assistant":
                out.append(f"### 🤖 {assistant} · {time}")
                speaker = "assistant"
            if bt == "text":
                out.append(text)
            elif bt == "thinking":
                out.append("<details><summary>💭 Thinking</summary>\n\n" + text + "\n\n</details>")
            else:
                name, inp = b.get("name", "tool"), b.get("input") or {}
                res, detail = results.get(b.get("id"), ({}, None))
                res_text = tool_result_text(res).strip()
                summary = tool_summary(inp, b.get("summary", ""))
                head = f"🔧 <b>{html.escape(name)}</b>" + \
                       (f" <code>{html.escape(summary)}</code>" if summary else "") + \
                       (" ⚠️" if res.get("is_error") else "")
                body = [render_tool_input(name, inp)]
                if res:
                    body.append("**Result:**\n\n" + (fence(truncate(res_text)) if res_text else "*(empty)*"))
                out.append(f"<details><summary>{head}</summary>\n\n" + "\n\n".join(body) + "\n\n</details>")
                if not res:
                    continue
                if name == "ExitPlanMode" and inp.get("plan"):
                    out.append("**📋 Proposed plan**\n\n" + str(inp["plan"]).strip())
                decision, heading, visible = module.decision(name, inp, res_text, res, detail, summary)
                if decision:
                    decisions[decision] += 1
                    out.append(f"### 🧑 User · {heading}" + (f"\n\n{visible}" if visible else ""))
                    speaker = "user"
    return "\n\n".join(out) + "\n", decisions


# ------------------------------------------------------------------ redaction

SECRET_WORD = r"(?:password|passwd|passphrase|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)"
SECRET_KEY_RE = re.compile(rf"(?i)(?:^|[_\-.]|[a-z](?=[A-Z])){SECRET_WORD}$")
SECRET_PATTERNS: list[tuple[re.Pattern, str]] = [
    # Also without its end: the output may already be cut off in the transcript.
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)", re.S),
     "[REDACTED PRIVATE KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"), "[REDACTED]"),
    (re.compile(r"\b[sr]k_live_[A-Za-z0-9]{10,}"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"), "[REDACTED]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}"), "[REDACTED]"),
    (re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}"), "[REDACTED]"),
    (re.compile(r"\bnpm_[A-Za-z0-9]{36}"), "[REDACTED]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{30,}"), "[REDACTED]"),
    (re.compile(r"\bAIza[A-Za-z0-9_\-]{35}"), "[REDACTED]"),
    (re.compile(r"\bA[KS]IA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"\bxox[abeprs]-[A-Za-z0-9\-]{10,}"), "[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"), "[REDACTED JWT]"),
    # Authorization: Basic …  /  Bearer …
    (re.compile(r"(?i)\b(authorization\\?[\"']?\s*[:=]\s*\\?[\"']?(?:basic|bearer|token)\s+|bearer\s+)[A-Za-z0-9._~+/=\-]{16,}"),
     r"\1[REDACTED]"),
    # scheme://user:password@host
    (re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.\-]*://[^\s:/@\"'<>]*:)[^\s/@\"'<>]+@"), r"\1[REDACTED]@"),
    # A template literal can span lines and contain escaped backticks.
    (re.compile(rf"""(?i)({SECRET_WORD}["']?\s*[:=]\s*`)(?:[^`\\]|\\[\s\S]){{6,}}"""), r"\1[REDACTED]"),
    # ENV_STYLE_SECRET=value, quoted or not
    (re.compile(r"\b([A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY)[A-Z0-9_]*=\\?[\"']?)[^\s'\"`\\$]{6,}"),
     r"\1[REDACTED]"),
    # "password": "value"  /  apiKey = 'value'  /  \"password\": \"value\" (JSON inside a string);
    # the closing quote is optional because the text may be cut off
    (re.compile(rf"""(?i)({SECRET_WORD}\\*["']?\s*[:=]\s*\\*)(["'])[^"'\\\n]{{6,}}"""), r"\1\2[REDACTED]"),
    # A line of YAML or .properties, also in a diff or with line numbers: password: value
    (re.compile(rf"(?im)^([ \t\d+\-→]*[\w.\-]*{SECRET_WORD}(?::[ \t]+|=))[^\s\"'()\[\]{{}}<>$,;]{{6,}}(?=[ \t]*(?:#.*)?$)"),
     r"\1[REDACTED]"),
    # Anywhere else, only if the value looks random (letters and digits): the password is: abc12345
    (re.compile(rf"(?i)({SECRET_WORD}(?: is)?\s*[:=]\s*)(?=[^\s]*\d)(?=[^\s]*[a-z])[^\s\"'()\[\]{{}}<>$,;`|]{{8,}}"),
     r"\1[REDACTED]"),
]
CONTROL_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f-\x9f]")


class Cleaner:
    """Masks secrets and shortens local paths."""

    def __init__(self, repo_root: Path, literals: list[str]):
        self.literals = sorted(literals, key=len, reverse=True)
        self.paths = [(str(repo_root), ".")]
        if str(Path.home()) not in ("/", ""):
            self.paths.append((str(Path.home()), "~"))

    def text(self, text: str) -> str:
        # Terminal codes and other control characters would make the log a binary file for Git.
        text = CONTROL_RE.sub("", text).encode("utf-8", "replace").decode("utf-8")
        for literal in self.literals:
            text = text.replace(literal, "[REDACTED]")
        for pattern, replacement in SECRET_PATTERNS:
            text = pattern.sub(replacement, text)
        for path, short in self.paths:
            text = re.sub(re.escape(path) + r"(?![\w.-])", short, text)
        return text

    def deep(self, value, key: str = ""):
        """Clean every string in a transcript entry. This has to happen before
        rendering: truncation could cut a secret so that no pattern matches."""
        if isinstance(value, str):
            return "[REDACTED]" if len(value) >= 6 and SECRET_KEY_RE.search(key) else self.text(value)
        if isinstance(value, list):
            return [self.deep(v, key) for v in value]
        if isinstance(value, dict):
            return {k: self.deep(v, k) for k, v in value.items()}
        return value

    def entry(self, e: dict) -> dict:
        return {**e, **{k: self.deep(e[k]) for k in ("message", "attachment", "toolUseResult") if k in e}}


# ---------------------------------------------------------------------- output

def yaml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)  # a JSON string is a valid YAML scalar


def front_matter(meta: dict) -> str:
    lines = ["---"]
    for k, v in meta.items():
        if v is None:
            lines.append(f"{k}: null")
        elif isinstance(v, dict):
            lines.append(f"{k}:")
            lines += [f"  {kk}: {vv}" for kk, vv in v.items()]
        elif isinstance(v, list):
            lines.append(f"{k}: [{', '.join(yaml_str(str(x)) for x in v)}]")
        elif isinstance(v, (int, float)):
            lines.append(f"{k}: {v}")
        else:
            lines.append(f"{k}: {yaml_str(str(v))}")
    lines.append("---")
    return "\n".join(lines)


def last_log_commit_time(field: str) -> datetime | None:
    """Fallback for a fresh clone, where the local state does not exist yet:
    when the last log with this front matter field was committed."""
    commits = git("log", f"-G^{field}:", "--format=%x00%ct %H", "--name-only", "--diff-filter=A",
                  "--", f":(glob){LOG_DIR}/[0-9]*.md", check=False)
    for commit in commits.split("\0")[1:]:
        head, *names = commit.split("\n")
        ts, sha = head.split()
        for name in filter(None, names):
            # The conversation can contain such a line as well, e.g. if it quotes another log.
            meta = git("show", f"{sha}:{name}", check=False).partition("\n---\n")[0]
            if re.search(rf"^{field}:", meta, re.M):
                return datetime.fromtimestamp(int(ts), timezone.utc)
    return None


def require_writable_git() -> None:
    """Fail before anything has changed. Sandboxes such as Codex's keep .git read-only."""
    try:
        for path in (git_path("index").parent, git_path("objects"), git_path("ai-log")):
            path.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=path):
                pass
        # A writable directory does not guarantee we can update an existing file.
        path = git_path("ai-log/state.json")
        if path.exists():
            with path.open("r+b"):  # check actual access without truncating the pending state
                pass
    except OSError as err:
        sys.exit(f"error: cannot write to {path} ({err.strerror}). Nothing was changed.\n"
                 "In a sandbox, run the same command again with permission to write to the .git directory.")


def write_and_stage(rel: str, document: str) -> None:
    path = Path(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(document, encoding="utf-8")
    try:
        git("add", "--", rel)
    except SystemExit:  # e.g. another Git process holds the lock
        path.unlink()
        raise


def remove_uncommitted_log(pending: dict) -> str:
    """A re-run replaces the previous log if it was never committed."""
    log = Path(pending["log_file"])
    note = f"Replaced the uncommitted {log} from the previous run."
    git("rm", "--cached", "-q", "--ignore-unmatch", "--", str(log), check=False)
    if log.exists():
        if file_hash(log) != pending["sha256"]:
            backup = git_path(f"ai-log/replaced/{log.name}")
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(log.read_bytes())
            note += f" It had manual changes, which the new log does NOT contain; copy kept in {backup}"
        log.unlink()
    return note


def tidy_message(text: str) -> str:
    """Git drops lines starting with '#', so turn Markdown headings into text."""
    return re.sub(r"(?m)^#+[ \t]+", "", text).strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", default="", help="current session id (default: newest session of this repo)")
    ap.add_argument("--slug", default="", help="short kebab-case name for the log file")
    ap.add_argument("--human-edits", default="", choices=("", *HUMAN_EDITS),
                    help="your own assessment; without it only the measurement counts")
    ap.add_argument("--client", choices=CLIENTS, required=True, help="the client this is run from")
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--both", action="store_true", help="also export the other clients' sessions")
    scope.add_argument("--current-only", action="store_true", help="leave other sessions for a later commit")
    ap.add_argument("--message-stdin", action="store_true", help="read a proposed commit message from stdin")
    ap.add_argument("--dry-run", action="store_true", help="print the Markdown, change nothing")
    args = ap.parse_args()

    repo_root = Path(git("rev-parse", "--show-toplevel"))
    os.chdir(repo_root)
    cleaner = Cleaner(repo_root, shared_config_lines("redact.txt"))
    proposal = cleaner.text(tidy_message(sys.stdin.read())) if args.message_stdin else ""
    if args.message_stdin and not proposal:
        sys.exit("error: --message-stdin was given, but stdin is empty")

    # ---- settle the previous export --------------------------------------------
    state, notes = load_state(), []
    if state["pending"] and ever_committed(state["pending"]["log_file"]):
        settle(state)

    # ---- what to export ----------------------------------------------------------
    ignored = set(shared_config_lines("ignore-sessions.txt"))
    sessions = collect_sessions(args.client, repo_root, args.session.strip(), state, ignored, notes)
    for other in CLIENTS if args.both else ():
        if other != args.client:
            sessions.extend(collect_sessions(other, repo_root, "", state, ignored, notes, required=False))
    sessions.sort(key=lambda s: s["t0"])
    deferred = [s["id"] for s in sessions if not s["current"]] if args.current_only else []
    sessions = [s for s in sessions if s["id"] not in deferred]
    notes = list(dict.fromkeys(notes))
    suspicious = any(isinstance(note, checks.FormatNote) for note in notes)
    if not sessions:
        for note in notes:
            print("Note: " + note, file=sys.stderr)
        if suspicious:
            print(FORMAT_HINT, file=sys.stderr)
        print("Nothing to export: no new prompts since the last committed log.")
        return
    clients = sorted({s["client"] for s in sessions})
    for s in sessions:
        s["label"] = cleaner.text(f"{s['client']}:{s['id']}" if args.both else s["id"])

    # ---- metadata ------------------------------------------------------------------
    pieces = [e for s in sessions for e in s["piece"]]
    t0, t1 = min(s["t0"] for s in sessions), max(s["t1"] for s in sessions)
    main_usage, sub_usage = session_usage(sessions, "piece"), session_usage(sessions, "sub")
    usage = {**sub_usage, **main_usage}
    tokens, sub_tokens = sum_tokens(usage), sum_tokens(sub_usage)
    pricing = load_pricing()
    cost, unpriced = estimate_cost(usage, pricing)
    unpriced_names = [cleaner.text(name) for name in unpriced]
    dates = [pricing[CLIENTS[c].PROVIDER]["as_of"] for c in clients]
    pricing_date = ", ".join(dict.fromkeys(dates))
    total_cost = sum(cost.values())
    incomplete = any("usage" in note.lower() or "token" in note.lower() for note in notes
                     if not note.startswith("Unknown "))  # those contain arbitrary names
    priced = any(m["model"] not in unpriced for m in usage.values()) or bool(total_cost)
    cost_text = f"${total_cost:.2f}" if priced else "unavailable"
    token_text = ("output {output}, input {input}, cache-write {cache_write}, cache-read {cache_read}".format(**tokens)
                  if usage else "unavailable")
    if usage and incomplete:
        token_text += " (partial)"
    # The models the user talked to, and those plus the subagents' models.
    main_models = sorted({m["model"] for m in main_usage.values()} | {e["model"] for e in pieces if e.get("model")})
    models = sorted({*main_models, *(m["model"] for m in sub_usage.values())})
    versions = {c: ", ".join(sorted({e["version"] for s in sessions if s["client"] == c
                                     for e in s["piece"] if e.get("version")})) for c in clients}
    efforts = list(dict.fromkeys(e["effort"] for e in pieces if e.get("effort")))
    main_models, models, efforts, versions = map(cleaner.deep, (main_models, models, efforts, versions))
    prompts = sum(count_prompts(s["piece"]) for s in sessions)
    tool_calls = Counter(b.get("name") for e in pieces if e.get("type") == "assistant"
                         for b in blocks(content_of(e)) if b.get("type") == "tool_use")

    # ---- conversation --------------------------------------------------------------
    decisions: Counter = Counter()
    parts = []
    for i, s in enumerate(sessions, 1):
        markdown, d = render_conversation([cleaner.entry(e) for e in s["piece"]], s["client"])
        decisions += d
        if len(sessions) > 1:
            parts.append(f"## Session {i} of {len(sessions)} · {s['t0'].astimezone():%Y-%m-%d %H:%M}\n\n`{s['label']}`\n")
        parts.append(markdown)

    slug = re.sub(r"[^a-z0-9]+", "-", (args.slug or "session").lower()).strip("-")[:60] or "session"
    title = slug.replace("-", " ").capitalize()
    local_end = t1.astimezone()
    stem = f"{LOG_DIR}/{local_end:%Y-%m-%d-%H%M}-{slug}"
    rel, n = f"{stem}.md", 2
    while Path(rel).exists() or ever_committed(rel):
        rel, n = f"{stem}-{n}.md", n + 1

    cost_note = f" (unpriced usage: {', '.join(unpriced_names)})" if unpriced else ""
    if incomplete and priced:
        cost_note += " (partial)"
    api_calls = None if any(m.get("aggregate") for m in main_usage.values()) or not main_usage else len(main_usage)
    meta = {
        "title": title,
        "date": local_end.isoformat(timespec="seconds"),
        "started": t0.astimezone().isoformat(timespec="seconds"),
        "sessions": [s["label"] for s in sessions],
        "clients": clients,
        "notes": notes,
        "models": models,
        **{CLIENTS[c].VERSION_FIELD: v for c, v in versions.items()},
        "effort": ", ".join(efforts) or "unknown",
        "human_edits": args.human_edits or "unspecified",
        "human_edits_measured": "",
        "prompts": prompts,
        "decisions": {k: decisions[k] for k in
                      ("answers", "plans_approved", "plans_rejected", "tool_calls_rejected", "interruptions")},
        "api_calls": api_calls,
        "subagent_api_calls": len(usage) - len(main_usage),
        "tool_calls": sum(tool_calls.values()),
        "tokens": tokens if usage else None,
        "tokens_subagents": sub_tokens,
        "cost_usd_estimate": round(total_cost, 4) if priced else None,
        "cost_unpriced_models": unpriced_names,
        "pricing_as_of": pricing_date,
    }
    decision_line = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in decisions.items()) or "none recorded"
    summary = "\n".join([
        f"# {title}",
        "",
        "| | |",
        "|---|---|",
        f"| Session(s) | {', '.join('`' + s['label'] + '`' for s in sessions)} |",
        f"| Time | {t0.astimezone():%Y-%m-%d %H:%M} – {local_end:%Y-%m-%d %H:%M} |",
        f"| Model(s) | {', '.join(models) or 'unknown'} |",
        *(f"| {CLIENTS[c].NAME} | {v or 'unknown'} |" for c, v in versions.items()),
        f"| Effort | {meta['effort']} |",
        f"| Prompts | {prompts} |",
        f"| Other user decisions | {decision_line} |",
        f"| Human edits | {human_edits_text(args.human_edits)} |",
        f"| API calls | {api_calls or 'unknown'} (+ {meta['subagent_api_calls']} by subagents) |",
        f"| Tool calls | {', '.join(f'{k} × {v}' for k, v in tool_calls.most_common()) or 'none'} |",
        f"| **Estimated cost** | **{cost_text}**{cost_note} |",
        "",
        "| Tokens | Count | Estimated cost |",
        "|---|---:|---:|",
        *(f"| {label} | {format(tokens[k], ',') if usage else 'unknown'} | "
          f"{'$' + format(cost[k], '.2f') if priced else 'unknown'} |" for k, label in TOKEN_LABELS.items()),
        "",
        f"<sub>Known subagents included. API list prices as of {pricing_date}; a subscription is billed differently.</sub>",
        "",
        *(f"> {note}\n" for note in notes),
        "## Conversation",
        "",
        "",
    ])
    document = front_matter(meta) + "\n\n" + cleaner.text(summary + "\n".join(parts))

    if args.dry_run:
        print(document)
        return

    require_writable_git()
    files = file_versions(sessions, repo_root)
    write_and_stage(rel, document)
    if state["pending"] and state["pending"]["log_file"] != rel:
        notes.append(remove_uncommitted_log(state["pending"]))

    # ---- hand over to the Git hooks --------------------------------------------------
    trailers = [f"AI-Transcript: {rel}"]
    trailers += [f"AI-Session: {s['label']}" for s in sessions]
    trailers += [
        f"AI-Client: {', '.join(CLIENTS[c].NAME for c in clients)}",
        f"AI-Model: {', '.join(main_models) or 'unknown'}",
        f"AI-Effort: {meta['effort']}",
        f"AI-Prompts: {prompts}",
        f"AI-Tokens: {token_text}",
        "AI-Cost-Estimate: " + (f"{total_cost:.2f} USD" if priced else "unavailable") + cost_note,
    ]
    state["pending"] = {
        "log_file": rel,
        "sha256": file_hash(Path(rel)),
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "updates": {c: {"markers": {s["id"]: s["end"] for s in sessions if s["client"] == c},
                        "deferred": deferred} for c in clients},
        "message": proposal,
        "trailers": trailers,
        "declared_human_edits": args.human_edits,
        "human_edits": human_edits_text(args.human_edits),
        "files": files,
    }
    save_state(state)

    # ---- report ----------------------------------------------------------------------
    print(f"Wrote and staged {rel}")
    print(f"  {plural(prompts, 'prompt')}, {plural(document.count('[REDACTED'), 'redaction')}, estimated cost {cost_text}{cost_note}")
    print("  tokens: " + token_text)
    print(f"  sessions in this log: {len(sessions)}")
    for s in sessions:
        first = next((" ".join(user_parts(cleaner.entry(e))) for e in s["piece"] if e.get("kind") == "prompt"), "(commands only)")
        first = " ".join(first.split())
        print(f"    {s['label']}{' (current)' if s['current'] else ''}: {first[:70]}{'…' if len(first) > 70 else ''}")
    if deferred:
        print(f"  left for a later commit: {', '.join(deferred)}")
    for note in notes:
        print("  " + note)
    if suspicious:
        print("  " + FORMAT_HINT)
    print(f"  commit message: {'proposal' if proposal else 'placeholder'} + trailers")
    inactive = inactive_hooks()
    if inactive:
        print(f"WARNING: these Git hooks are not active: {', '.join(inactive)}. Without them, git commit will not complete the message and the log.\n"
              f"If you use no other Git hooks, run once per clone: git config core.hooksPath {HOOKS_DIR}\n"
              f'Otherwise see "If you already use Git hooks" in {LOG_DIR}/README.md')
    else:
        print("Commit with: git commit")


if __name__ == "__main__":
    main()
