#!/usr/bin/env python3
"""Export the Claude Code conversation since the last commit to doc/ai-log/
and prepare the commit message. Never commits.

What it does:
  1. Finds this repository's Claude Code sessions (~/.claude/projects/*/<session>.jsonl):
     the current one plus, unless --current-only is given, every other session
     with conversation that is not part of a committed log yet.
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

Only the Python standard library is used (Python 3.9+).
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import html
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SKILL_NAME = "ai-commit"
LOG_DIR = "doc/ai-log"
HOOKS_DIR = ".githooks"
HUMAN_EDITS = ("none", "minor", "major")
MAX_OUTPUT_LINES = 60
MAX_OUTPUT_CHARS = 4000
MAX_SUMMARY_CHARS = 90
STATE_KEEP = 500  # how many exported end markers to remember
MINOR_LINES, MINOR_SHARE = 20, 0.10  # up to the larger of the two counts as "minor"

SUBJECT_PLACEHOLDER = "<Subject: what changed and why. Replace this line.>"


# --------------------------------------------------------------------------- git

def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        sys.exit(f"error: git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


def git_path(name: str) -> Path:
    return Path.cwd() / git("rev-parse", "--git-path", name)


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
    return {"exported": [], "deferred": [], "settled_at": None, "pending": None, **state}


def save_state(state: dict) -> None:
    f = git_path("ai-log/state.json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(state, indent=2), encoding="utf-8")


def settle(state: dict) -> None:
    """The pending log is committed: its conversation will not be exported again."""
    pending = state["pending"]
    state["exported"] = (state["exported"] + list(pending["markers"].values()))[-STATE_KEEP:]
    state["deferred"] = pending["deferred"]
    state["settled_at"] = pending["exported_at"]
    state["pending"] = None


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ transcripts

def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def load_jsonl(path: Path) -> list[dict]:
    entries = []
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue  # blank, or a line still being written
            if isinstance(e, dict):
                entries.append(e)
    return entries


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


def repo_transcripts(repo_root: Path) -> list[Path]:
    prefix = re.sub(r"[^A-Za-z0-9]", "-", str(repo_root))
    files = (claude_home() / "projects").glob(prefix + "*/*.jsonl")
    return sorted(p for p in files if started_in(p, repo_root))


def find_transcript(session: str, candidates: list[Path]) -> Path:
    projects = claude_home() / "projects"
    if session:
        hits = sorted(projects.glob(f"*/{session}.jsonl"))
        if hits:
            return hits[0]
        sys.exit(f"error: no transcript for session {session} under {projects}")
    if not candidates:
        sys.exit(f"error: no transcripts found for this repository under {projects}")
    return max(candidates, key=lambda p: p.stat().st_mtime)


# --------------------------------------------------------------- classification

def content_of(e: dict):
    return (e.get("message") or {}).get("content")


def blocks(content) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in (content or []) if isinstance(b, dict)]


def text_of(e: dict) -> str:
    return "".join(b.get("text", "") for b in blocks(content_of(e)) if b.get("type") == "text")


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


def starts_turn(e: dict) -> bool:
    return kind(e) in ("prompt", "command", "shell")


def count_prompts(entries: list[dict]) -> int:
    """Prompts, plus slash commands Claude replied to (skills). Commands handled
    locally (/model), shell commands and interruptions are not prompts."""
    n, command_open = 0, False
    for e in entries:
        k = kind(e)
        if k == "prompt":
            n, command_open = n + 1, False
        elif k == "command":
            command_open = True
        elif k in ("output", "shell"):
            command_open = False
        elif k == "assistant" and command_open:
            n, command_open = n + 1, False
    return n


def is_skill_invocation(e: dict) -> bool:
    if kind(e) != "command":
        return False
    return COMMAND_NAME_RE.search(text_of(e)).group(1).strip().lstrip("/") == SKILL_NAME


# --------------------------------------------------------------------- slicing

def select_slice(main: list[dict], exported: set[str], cutoff: datetime | None) -> list[dict]:
    """Entries that no committed log contains, starting at something the user
    typed, without the turns that invoked this skill. The cutoff only applies
    to sessions without an exported marker."""
    start = next((i + 1 for i in range(len(main) - 1, -1, -1) if main[i]["uuid"] in exported), None)
    if start is None:
        start = 0
        while cutoff and start < len(main) and (parse_ts(main[start].get("timestamp")) or cutoff) <= cutoff:
            start += 1
    while start < len(main) and not starts_turn(main[start]):
        start += 1

    out: list[dict] = []
    skipping = False
    for e in main[start:]:
        if starts_turn(e):
            skipping = is_skill_invocation(e)
        if not skipping:
            out.append(e)
    return out


def collect_sessions(current: Path, others: list[Path], state: dict, ignored: set[str],
                     cutoff: datetime | None) -> list[dict]:
    """Every session with unexported prompts, oldest first."""
    exported, seen, found = set(state["exported"]), set(), []
    for path in [current, *(p for p in others if p != current)]:
        if path.stem in ignored and path != current:
            continue
        entries = load_jsonl(path)
        # Forked sessions repeat the entries of the session they came from.
        main = [e for e in entries if e.get("uuid") and not e.get("isSidechain") and e["uuid"] not in seen]
        piece = select_slice(main, exported, None if path.stem in state["deferred"] else cutoff)
        if not count_prompts(piece):
            continue
        seen.update(e["uuid"] for e in main)
        stamps = [t for t in (parse_ts(e.get("timestamp")) for e in piece) if t]
        s = {"id": path.stem, "piece": piece, "end": main[-1]["uuid"], "t0": min(stamps), "t1": max(stamps)}
        s["sub"] = subagent_entries(path, entries, s["t0"], s["t1"])
        found.append(s)
    return sorted(found, key=lambda s: s["t0"])


# --------------------------------------------------------------- tokens and cost

TOKEN_FIELDS = {
    "input": "input_tokens",
    "output": "output_tokens",
    "cache_write": "cache_creation_input_tokens",
    "cache_read": "cache_read_input_tokens",
}
TOKEN_LABELS = {"output": "Output", "input": "Input (uncached)", "cache_write": "Cache writes", "cache_read": "Cache reads"}


def usage_by_message(entries: list[dict]) -> dict[str, dict]:
    """One API response is split over several JSONL lines that repeat its
    usage; deduplicate by message id and keep the maximum per field."""
    per_msg: dict[str, dict] = {}
    for e in entries:
        if e.get("type") != "assistant":
            continue
        msg = e.get("message") or {}
        usage, model = msg.get("usage"), msg.get("model")
        if not usage or not model or model.startswith("<"):
            continue  # "<synthetic>" = locally generated, no API call
        key = msg.get("id") or e.get("requestId") or e.get("uuid")
        cur = per_msg.setdefault(key, {"model": model, "cache_write_1h": 0, **{k: 0 for k in TOKEN_FIELDS}})
        for k, field in TOKEN_FIELDS.items():
            cur[k] = max(cur[k], int(usage.get(field) or 0))
        one_hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens")
        cur["cache_write_1h"] = max(cur["cache_write_1h"], int(one_hour or 0))
        cur["fast"] = usage.get("speed") == "fast"
        cur["us_only"] = usage.get("inference_geo") == "us"
    return per_msg


def sum_tokens(per_msg: dict[str, dict]) -> dict[str, int]:
    return {k: sum(m[k] for m in per_msg.values()) for k in TOKEN_FIELDS}


def load_pricing() -> dict:
    return json.loads((Path(__file__).parent / "pricing.json").read_text(encoding="utf-8"))


def estimate_cost(per_msg: dict[str, dict], pricing: dict) -> tuple[dict[str, float], list[str]]:
    """USD per token category at API list prices, and the models without a price."""
    cost, unknown = {k: 0.0 for k in TOKEN_FIELDS}, set()
    for m in per_msg.values():
        price = pricing["models"].get(re.sub(r"(-\d{8})?(\[\w+\])?$", "", m["model"]))
        if not price:
            unknown.add(m["model"])
            continue
        factor = price.get("fast_multiplier", 1) if m["fast"] else 1
        long_prompt = price.get("long_prompt")
        if long_prompt and m["input"] + m["cache_write"] + m["cache_read"] > long_prompt["over_tokens"]:
            factor *= long_prompt["multiplier"]
        if m["us_only"]:
            factor *= 1.1
        one_hour = min(m["cache_write_1h"], m["cache_write"])
        usd = {
            "input": m["input"] * price["input"],
            "output": m["output"] * price["output"],
            "cache_write": one_hour * price["cache_write_1h"] + (m["cache_write"] - one_hour) * price["cache_write_5m"],
            "cache_read": m["cache_read"] * price["cache_read"],
        }
        for k, v in usd.items():
            cost[k] += v * factor / 1_000_000
    return cost, sorted(unknown)


def parse_ts(s: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
    except ValueError:
        return None


def subagent_entries(transcript: Path, all_entries: list[dict], t0: datetime, t1: datetime) -> list[dict]:
    """Subagent activity inside the slice's time window: sidechain lines in the
    main file (older versions) and <session>/subagents/*.jsonl (newer)."""
    found = [e for e in all_entries if e.get("isSidechain")]
    sub_dir = transcript.with_suffix("") / "subagents"
    if sub_dir.is_dir():
        for p in sorted(sub_dir.glob("*.jsonl")):
            found.extend(load_jsonl(p))
    return [e for e in found if (ts := parse_ts(e.get("timestamp"))) and t0 <= ts <= t1]


# ----------------------------------------------------------------- human edits

def plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def changed_lines(a: str, b: str) -> int:
    ops = difflib.SequenceMatcher(None, a.splitlines(), b.splitlines(), autojunk=False).get_opcodes()
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag != "equal")


def claude_files(entries: list[dict], repo_root: Path) -> dict[str, dict]:
    """Per file Claude wrote with Write/Edit: its last version (None if it can't
    be reconstructed) and the lines someone else changed between Claude's edits."""
    entries = sorted(entries, key=lambda e: e.get("timestamp") or "")
    results = {b.get("tool_use_id"): (b, e.get("toolUseResult")) for e in entries if e.get("type") == "user"
               for b in blocks(content_of(e)) if b.get("type") == "tool_result"}
    files: dict[str, dict] = {}
    done: set[str] = set()
    for e in entries:
        if e.get("type") != "assistant":
            continue
        for b in blocks(content_of(e)):
            if b.get("type") != "tool_use" or b.get("name") not in ("Write", "Edit") or b.get("id") in done:
                continue
            result, detail = results.get(b["id"], (None, None))
            if result is None or result.get("is_error"):
                continue  # rejected, failed or never ran
            done.add(b["id"])
            inp, detail = b.get("input") or {}, detail if isinstance(detail, dict) else {}
            try:
                rel = Path(os.path.realpath(inp["file_path"])).relative_to(repo_root).as_posix()
            except (KeyError, ValueError):
                continue  # outside the repository
            f = files.setdefault(rel, {"content": None, "between": 0})
            before = detail.get("originalFile")
            before = before if isinstance(before, str) else None
            if f["content"] is not None and before is not None:
                f["between"] += changed_lines(f["content"], before)
            if b["name"] == "Write":
                f["content"] = str(inp.get("content", ""))
                continue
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
    return files


def measure_human_edits(files: dict[str, dict], log_file: str) -> tuple[str, str]:
    """Compare the staged files with Claude's last versions -> (level, detail)."""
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
        return "unspecified", "no staged file to compare with Claude's edits"
    level = "none" if not lines else "minor" if lines <= max(MINOR_LINES, MINOR_SHARE * total) else "major"
    detail = f"{plural(lines, 'line')} changed in {edited} of {plural(compared, 'file')} Claude edited"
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


def tool_summary(inp: dict) -> str:
    for key in ("command", "file_path", "notebook_path", "pattern", "query", "url",
                "description", "skill", "subject", "prompt"):
        val = inp.get(key)
        if isinstance(val, str) and val.strip():
            s = val.strip().splitlines()[0]
            return s if len(s) <= MAX_SUMMARY_CHARS else s[:MAX_SUMMARY_CHARS] + "…"
    return ""


def render_tool_input(name: str, inp: dict) -> str:
    if name == "Bash" and "command" in inp:
        return fence(inp["command"], "bash")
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


def model_display_name(model_id: str) -> str:
    """claude-opus-5-5 -> Claude Opus 5.5 (date suffixes are dropped)."""
    parts = [p for p in model_id.split("-") if p and not re.fullmatch(r"\d{8}", p)]
    if parts and parts[0] == "claude":
        parts = parts[1:]
    words = [p.capitalize() for p in parts if not p.isdigit()]
    nums = [p for p in parts if p.isdigit()]
    return " ".join(["Claude", *words, ".".join(nums)]).strip()


def user_text(text: str) -> str:
    name = COMMAND_NAME_RE.search(text) if text.lstrip().startswith("<command-") else None
    if not name:
        return text.strip()
    args = COMMAND_ARGS_RE.search(text)
    return f"`{(name.group(1).strip() + ' ' + (args.group(1).strip() if args else '')).strip()}`"


def plain_output(text: str) -> str:
    return re.sub(r"</?(?:local-command|bash)-(?:stdout|stderr|input)>", "", text).strip()


def local_time(ts: str | None) -> str:
    t = parse_ts(ts)
    return t.astimezone().strftime("%H:%M") if t else ""


def user_parts(e: dict) -> list[str]:
    content = (e.get("attachment") or {}).get("prompt") if e.get("type") == "attachment" else content_of(e)
    parts = [user_text(b.get("text", "")) if b.get("type") == "text" else "*[image]*"
             for b in blocks(content) if b.get("type") in ("text", "image")]
    return [p for p in parts if p]


REJECTED_RE = re.compile(r"^(?:The user doesn't want to (?:proceed|take)|Permission for this tool use was denied"
                         r"(?=.*[Tt]he user said:)|The agent proposed a plan that was rejected)", re.S)


def render_decision(name: str, inp: dict, text: str, result: dict, detail) -> tuple[str, str, str]:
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
            options = " · ".join(str(o.get("label", "")) for o in q.get("options") or [])
            answer = answers.get(question)
            answer = ", ".join(map(str, answer)) if isinstance(answer, list) else answer
            out.append(f"**{question}**\n\n- Options: {options}\n- Answer: **{answer or '(no answer)'}**")
            note = (notes.get(question) or {}).get("notes")
            if note:
                out[-1] += f"\n- Note: {note}"
        return "answers", "answered Claude's question", "\n\n".join(out)
    if name == "ExitPlanMode":
        if rejected:
            return "plans_rejected", "rejected the plan", feedback
        if not result.get("is_error"):
            return "plans_approved", "approved the plan", ""
    if rejected and "stopped while running" not in text:
        return "tool_calls_rejected", f"rejected `{name}` {tool_summary(inp)}".rstrip(), feedback
    return "", "", ""


def render_conversation(entries: list[dict]) -> tuple[str, Counter]:
    """-> (Markdown, number of decisions by type)"""
    results = {b.get("tool_use_id"): (b, e.get("toolUseResult")) for e in entries if kind(e) == "tool_result"
               for b in blocks(content_of(e)) if b.get("type") == "tool_result"}
    out: list[str] = []
    decisions: Counter = Counter()
    speaker = None
    for e in entries:
        k, time = kind(e), local_time(e.get("timestamp"))
        if e.get("type") == "system" and e.get("subtype") == "compact_boundary":
            out.append("> *Context was compacted here.*")
        elif k == "prompt":
            queued = " · sent while Claude was working" if e.get("type") == "attachment" else ""
            out.append(f"### 🧑 User · {time}{queued}\n\n" + "\n\n".join(user_parts(e)))
        elif k == "command":
            out.append(f"### 🧑 User · {time}\n\n" + "\n\n".join(user_parts(e)))
        elif k == "shell":
            out.append(f"### 🧑 User · {time} · shell command\n\n" + fence(plain_output(text_of(e)), "bash"))
        elif k == "output":
            text = plain_output(text_of(e))
            if text:
                out.append("<details><summary>Output</summary>\n\n" + fence(truncate(text)) + "\n\n</details>")
        elif k == "interrupt":
            decisions["interruptions"] += 1
            out.append(f"### 🧑 User · {time} · ⏹️ interrupted Claude")
        if k != "assistant":
            speaker = speaker if k in ("", "tool_result") else "user"
            continue
        for b in blocks(content_of(e)):
            bt = b.get("type")
            text = (b.get(bt) or "").strip() if bt in ("text", "thinking") else ""
            if not text and bt != "tool_use":
                continue
            if speaker != "claude":
                out.append(f"### 🤖 Claude · {time}")
                speaker = "claude"
            if bt == "text":
                out.append(text)
            elif bt == "thinking":
                out.append("<details><summary>💭 Thinking</summary>\n\n" + text + "\n\n</details>")
            else:
                name, inp = b.get("name", "tool"), b.get("input") or {}
                res, detail = results.get(b.get("id"), ({}, None))
                res_text = tool_result_text(res).strip()
                summary = tool_summary(inp)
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
                decision, heading, visible = render_decision(name, inp, res_text, res, detail)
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
    # ENV_STYLE_SECRET=value, quoted or not
    (re.compile(r"\b([A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY)[A-Z0-9_]*=\\?[\"']?)[^\s'\"\\$]{6,}"),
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
        if isinstance(v, dict):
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


def last_log_commit_time() -> datetime | None:
    """Fallback for a fresh clone, where the local state does not exist yet."""
    ts = git("log", "-1", "--format=%ct", "--diff-filter=A", "--", f":(glob){LOG_DIR}/[0-9]*.md", check=False)
    return datetime.fromtimestamp(int(ts), timezone.utc) if ts else None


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
    ap.add_argument("--current-only", action="store_true", help="leave other sessions for a later commit")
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
    transcripts = repo_transcripts(repo_root)
    current = find_transcript(args.session.strip(), transcripts)
    cutoff = parse_ts(state["settled_at"]) or last_log_commit_time()
    sessions = collect_sessions(current, transcripts, state, set(shared_config_lines("ignore-sessions.txt")), cutoff)
    deferred = [s["id"] for s in sessions if s["id"] != current.stem] if args.current_only else []
    sessions = [s for s in sessions if s["id"] not in deferred]
    if not sessions:
        print("Nothing to export: no new prompts since the last committed log.")
        return
    if state["pending"] and not args.dry_run:
        notes.append(remove_uncommitted_log(state["pending"]))
        state["pending"] = None

    # ---- metadata ------------------------------------------------------------------
    pieces = [e for s in sessions for e in s["piece"]]
    sub_entries = [e for s in sessions for e in s["sub"]]
    t0, t1 = min(s["t0"] for s in sessions), max(s["t1"] for s in sessions)
    main_usage, sub_usage = usage_by_message(pieces), usage_by_message(sub_entries)
    usage = {**sub_usage, **main_usage}
    tokens, sub_tokens = sum_tokens(usage), sum_tokens(sub_usage)
    pricing = load_pricing()
    cost, unpriced = estimate_cost(usage, pricing)
    total_cost = sum(cost.values())
    models = sorted({m["model"] for m in usage.values()})
    versions = sorted({e["version"] for e in pieces if e.get("version")})
    efforts = list(dict.fromkeys(e["effort"] for e in pieces if e.get("type") == "assistant" and e.get("effort")))
    prompts = sum(count_prompts(s["piece"]) for s in sessions)
    tool_calls = Counter(b.get("name") for e in pieces if e.get("type") == "assistant"
                         for b in blocks(content_of(e)) if b.get("type") == "tool_use")

    # ---- conversation --------------------------------------------------------------
    decisions: Counter = Counter()
    parts = []
    for i, s in enumerate(sessions, 1):
        markdown, d = render_conversation([cleaner.entry(e) for e in s["piece"]])
        decisions += d
        if len(sessions) > 1:
            parts.append(f"## Session {i} of {len(sessions)} · {s['t0'].astimezone():%Y-%m-%d %H:%M}\n\n`{s['id']}`\n")
        parts.append(markdown)

    slug = re.sub(r"[^a-z0-9]+", "-", (args.slug or "session").lower()).strip("-")[:60] or "session"
    title = slug.replace("-", " ").capitalize()
    local_end = t1.astimezone()
    stem = f"{LOG_DIR}/{local_end:%Y-%m-%d-%H%M}-{slug}"
    rel, n = f"{stem}.md", 2
    while Path(rel).exists() or ever_committed(rel):
        rel, n = f"{stem}-{n}.md", n + 1

    cost_note = f" (without {', '.join(unpriced)}: no price known)" if unpriced else ""
    meta = {
        "title": title,
        "date": local_end.isoformat(timespec="seconds"),
        "started": t0.astimezone().isoformat(timespec="seconds"),
        "sessions": [s["id"] for s in sessions],
        "models": models,
        "claude_code_version": ", ".join(versions),
        "effort": ", ".join(efforts) or "unknown",
        "human_edits": args.human_edits or "unspecified",
        "human_edits_measured": "",
        "prompts": prompts,
        "decisions": {k: decisions[k] for k in
                      ("answers", "plans_approved", "plans_rejected", "tool_calls_rejected", "interruptions")},
        "api_calls": len(main_usage),
        "subagent_api_calls": len(usage) - len(main_usage),
        "tool_calls": sum(tool_calls.values()),
        "tokens": tokens,
        "tokens_subagents": sub_tokens,
        "cost_usd_estimate": round(total_cost, 4),
        "cost_unpriced_models": unpriced,
        "pricing_as_of": pricing["as_of"],
    }
    decision_line = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in decisions.items()) or "none recorded"
    summary = "\n".join([
        f"# {title}",
        "",
        "| | |",
        "|---|---|",
        f"| Session(s) | {', '.join('`' + s['id'] + '`' for s in sessions)} |",
        f"| Time | {t0.astimezone():%Y-%m-%d %H:%M} – {local_end:%Y-%m-%d %H:%M} |",
        f"| Model(s) | {', '.join(models) or 'unknown'} |",
        f"| Claude Code | {', '.join(versions) or 'unknown'} |",
        f"| Effort | {meta['effort']} |",
        f"| Prompts | {prompts} |",
        f"| Other user decisions | {decision_line} |",
        f"| Human edits | {human_edits_text(args.human_edits)} |",
        f"| API calls | {len(main_usage)} (+ {meta['subagent_api_calls']} by subagents) |",
        f"| Tool calls | {', '.join(f'{k} × {v}' for k, v in tool_calls.most_common()) or 'none'} |",
        f"| **Estimated cost** | **${total_cost:.2f}**{cost_note} |",
        "",
        "| Tokens | Count | Estimated cost |",
        "|---|---:|---:|",
        *(f"| {label} | {tokens[k]:,} | ${cost[k]:.2f} |" for k, label in TOKEN_LABELS.items()),
        "",
        f"<sub>Subagents included. API list prices as of {pricing['as_of']}; a subscription is billed differently.</sub>",
        "",
        "## Conversation",
        "",
        "",
    ])
    document = front_matter(meta) + "\n\n" + cleaner.text(summary + "\n".join(parts))

    if args.dry_run:
        print(document)
        return

    Path(rel).parent.mkdir(parents=True, exist_ok=True)
    Path(rel).write_text(document, encoding="utf-8")
    git("add", "--", rel)

    # ---- hand over to the Git hooks --------------------------------------------------
    trailers = [f"AI-Transcript: {rel}"]
    trailers += [f"AI-Session: {s['id']}" for s in sessions]
    trailers += [
        f"AI-Model: {', '.join(models) or 'unknown'}",
        f"AI-Effort: {meta['effort']}",
        f"AI-Prompts: {prompts}",
        "AI-Tokens: output {output}, input {input}, cache-write {cache_write}, cache-read {cache_read}".format(**tokens),
        f"AI-Cost-Estimate: {total_cost:.2f} USD{cost_note}",
    ]
    state["pending"] = {
        "log_file": rel,
        "sha256": file_hash(Path(rel)),
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "markers": {s["id"]: s["end"] for s in sessions},
        "deferred": deferred,
        "message": proposal,
        "trailers": trailers,
        "co_authors": [f"Co-Authored-By: {model_display_name(m)} <noreply@anthropic.com>" for m in models],
        "declared_human_edits": args.human_edits,
        "human_edits": human_edits_text(args.human_edits),
        "claude_files": claude_files(pieces + sub_entries, repo_root),
    }
    save_state(state)

    # ---- report ----------------------------------------------------------------------
    print(f"Wrote and staged {rel}")
    print(f"  {plural(prompts, 'prompt')}, {plural(document.count('[REDACTED'), 'redaction')}, estimated cost ${total_cost:.2f}{cost_note}")
    print("  tokens: " + ", ".join(f"{tokens[k]:,} {label.lower()}" for k, label in TOKEN_LABELS.items()))
    print(f"  sessions in this log: {len(sessions)}")
    for s in sessions:
        first = next((" ".join(user_parts(cleaner.entry(e))) for e in s["piece"] if kind(e) == "prompt"), "(commands only)")
        first = " ".join(first.split())
        print(f"    {s['id']}{' (current)' if s['id'] == current.stem else ''}: {first[:70]}{'…' if len(first) > 70 else ''}")
    if deferred:
        print(f"  left for a later commit: {', '.join(deferred)}")
    for note in notes:
        print("  " + note)
    print(f"  commit message: {'proposal' if proposal else 'placeholder'} + trailers")
    if git("config", "--get", "core.hooksPath", check=False).rstrip("/") == HOOKS_DIR:
        print("Commit with: git commit")
    else:
        print(f"WARNING: the Git hooks are not active, so git commit will not insert the message.\n"
              f"Run once per clone: git config core.hooksPath {HOOKS_DIR}")


if __name__ == "__main__":
    main()
