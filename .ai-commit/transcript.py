"""Shared transcript helpers. Entries retain their complete content until redaction."""
from __future__ import annotations

import difflib
import json
from datetime import datetime, timezone
from pathlib import Path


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


def content_of(e: dict):
    return (e.get("message") or {}).get("content")


def blocks(content) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in (content or []) if isinstance(b, dict)]


def text_of(e: dict) -> str:
    return "".join(b.get("text", "") for b in blocks(content_of(e)) if b.get("type") == "text")


def answers_text(items: list[dict]) -> str:
    """Questions of the assistant with the user's answers, as Markdown."""
    out = []
    for q in items:
        options = " · ".join(map(str, q.get("options") or []))
        answer = q.get("answer")
        answer = ", ".join(map(str, answer)) if isinstance(answer, list) else answer
        out.append(f"**{q.get('question', '')}**\n\n" + (f"- Options: {options}\n" if options else "")
                   + f"- Answer: **{answer or '(no answer)'}**" + (f"\n- Note: {q['note']}" if q.get("note") else ""))
    return "\n\n".join(out)


TOKEN_FIELDS = {
    "input": "input_tokens",
    "output": "output_tokens",
    "cache_write": "cache_creation_input_tokens",
    "cache_read": "cache_read_input_tokens",
}


def parse_ts(s: str | None) -> datetime | None:
    try:
        if not isinstance(s, str):
            return None
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def changed_lines(a: str, b: str) -> int:
    ops = difflib.SequenceMatcher(None, a.splitlines(), b.splitlines(), autojunk=False).get_opcodes()
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag != "equal")
