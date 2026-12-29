"""Does what the readers returned make sense? Notices when a client changes its transcript format.

The notes contain only names, counts and versions, because they end up in the log."""
from __future__ import annotations

from collections import Counter

from transcript import blocks, content_of

FEW = 5  # below this many tool calls or results, a missing partner says nothing


class FormatNote(str):
    """A note that may mean that the format changed. Details: check_formats.py."""


def count(n: int, noun: str) -> str:
    return f"{n} {noun[:-1] + 'ies' if noun.endswith('y') and n != 1 else noun + 's' * (n != 1)}"


def unknown_entries(client: str, entries: list[dict]) -> list[FormatNote]:
    """Entries and content blocks the reader has no rule for. It never skips them silently."""
    names = Counter(name for e in entries for name in e.get("unknown") or [])
    if not names:
        return []
    versions = sorted({str(e["version"]) for e in entries if e.get("unknown") and e.get("version")})
    listed = ", ".join(f"`{name}` ({n}×)" for name, n in sorted(names.items()))
    return [FormatNote(f"Unknown {client} entries were left out: {listed}"
                       + (f", version {', '.join(versions)}." if versions else "."))]


def replies(entries: list[dict]) -> int:
    return sum(e.get("kind") == "assistant" and not e.get("synthetic") for e in entries)


def no_prompts(client: str, entries: list[dict]) -> list[FormatNote]:
    """For a session in which no user input was recognized."""
    n = replies(entries)
    return [FormatNote(f"A {client} session with {count(n, 'reply')} but no recognizable prompt was left out.")] if n else []


def implausible(client: str, entries: list[dict], usage: dict[str, dict]) -> list[FormatNote]:
    """The parts of a conversation that should go together."""
    notes = []
    n = replies(entries)
    if n and not any(m["output"] for m in usage.values()):
        notes.append(f"No token usage found for {count(n, f'{client} reply')} in a session.")
    parts = [b for e in entries for b in blocks(content_of(e))]
    calls = {b.get("id") for b in parts if b.get("type") == "tool_use" and not b.get("no_result")}
    results = {b.get("tool_use_id") for b in parts if b.get("type") == "tool_result"}
    for have, partner, what in ((calls, results, "tool calls have no recorded result"),
                                (results, {b.get("id") for b in parts if b.get("type") == "tool_use"},
                                 "tool results belong to no recorded call")):
        missing = len(have - partner)
        if len(have) >= FEW and missing * 2 > len(have):
            notes.append(f"{missing} of {len(have)} {client} {what}.")
    return [FormatNote(note) for note in notes]
