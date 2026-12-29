#!/usr/bin/env python3
"""Do the readers still understand the transcripts your AI clients write?

Reads all local transcripts of all clients, in every project, and compares them with
the readers' rules and with formats.json. Run it after a client update, or when an
export reports unknown entries. It changes nothing without --update, and prints only
names, counts and versions, never conversation.

  check_formats.py                       report; exit code 1 if something needs attention
  check_formats.py --sample TYPE         one record of that type with all text masked,
                                         as a starting point for a test
  check_formats.py --update              accept the current field names into formats.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True

import checks  # noqa: E402
from clients import CLIENTS  # noqa: E402
from export_transcript import Cleaner, has_user_input, render_conversation, select_slice  # noqa: E402
from transcript import load_jsonl, parse_ts  # noqa: E402

SNAPSHOT = Path(__file__).parent / "formats.json"
ENOUGH = 20  # a field that was in fewer records than this is not known to be always there
FIELD = re.compile(r"[A-Za-z_][\w-]{0,60}")
JSON_TYPES = {str: "str", bool: "bool", int: "number", float: "number", list: "list", dict: "dict", type(None): "null"}


def version_key(version: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", version)]


def records(module):
    """Every local record -> (record, client version, type, unknown parts)"""
    for path in module.transcripts():
        version = ""
        try:
            rows = load_jsonl(path)
        except OSError:
            continue
        for r in rows:
            try:
                version = module.record_version(r) or version
                yield r, version, module.record_type(r), module.unknown(r)
            except Exception:  # check_session() reports the place
                yield r, version, "?", ["unreadable record"]


# ---------------------------------------------------------------------- fields

def fields(value: dict, inside: set[str], prefix: str = ""):
    """(name, JSON type) of the fields, nested ones as "message.usage"."""
    for key, v in value.items():
        name = prefix + (key if FIELD.fullmatch(key) else "?")
        yield name, JSON_TYPES[type(v)]
        if name in inside and isinstance(v, dict):
            yield from fields(v, inside, name + ".")


def observe(module) -> dict:
    """What the local transcripts look like -> names, counts and versions."""
    seen: dict = {"types": Counter(), "unknown": defaultdict(Counter), "versions": set(),
                  "fields": defaultdict(lambda: defaultdict(Counter)), "records": defaultdict(Counter)}
    for r, version, name, unknown in records(module):
        seen["types"][name] += 1
        seen["versions"].add(version)
        for what in unknown:
            seen["unknown"][what][version] += 1
        if name in module.USED:
            found = dict(fields(r, module.INSIDE))
            for field, kind in found.items():
                seen["fields"][name][field][kind] += 1
            seen["records"][name][version, frozenset(found)] += 1
    return seen


def describe(counts: dict, total: int) -> dict[str, str]:
    """{field: "str|null"}, with a "?" at the end if the field is not always there."""
    return {field: "|".join(sorted(kinds)) + ("" if sum(kinds.values()) == total >= ENOUGH else "?")
            for field, kinds in sorted(counts.items())}


def merge(old: dict, new: dict) -> dict:
    out = {}
    for field in sorted({*old, *new}):
        a, b = old.get(field, "?" if old else ""), new.get(field, "?" if new else "")
        kinds = {k for k in (a.rstrip("?") + "|" + b.rstrip("?")).split("|") if k}
        out[field] = "|".join(sorted(kinds)) + ("?" if a.endswith("?") or b.endswith("?") else "")
    return out


def compare(seen: dict, known: dict) -> tuple[list[str], list[str]]:
    """-> (changes that need attention, new fields)"""
    changed, added = [], []
    for name, counts in sorted(seen["fields"].items()):
        before = known.get(name)
        if before is None:
            continue
        for field, kinds in before.items():
            if kinds.endswith("?"):
                continue
            missing: Counter = Counter()
            for (version, found), n in seen["records"][name].items():
                # A field inside a missing object is not worth a line of its own.
                if field not in found and ("." not in field or field.rpartition(".")[0] in found):
                    missing[version] += n
            if missing:
                changed.append(f"{name}: `{field}` is missing in {sum(missing.values())} of {seen['types'][name]} "
                               f"({versions(missing)})")
        for field, kinds in counts.items():
            if field not in before:
                added.append(f"{name}: `{field}` ({'|'.join(sorted(kinds))})")
            elif set(kinds) - set(before[field].rstrip("?").split("|")):
                changed.append(f"{name}: `{field}` is now {'|'.join(sorted(kinds))} instead of {before[field].rstrip('?')}")
    return changed, added


def versions(names) -> str:
    names = sorted(filter(None, names), key=version_key)
    if not names:
        return "unknown version"
    return f"version {names[0]}" + (f" to {names[-1]}" if len(names) > 1 else "")


# ---------------------------------------------------------------------- sessions

def check_session(client: str, path: Path) -> list[str]:
    """Read, mask and render a transcript the way the export does, in memory."""
    module, cleaner = CLIENTS[client], Cleaner(Path.cwd(), [])
    try:
        entries = module.read(path, {}, [])
        main = [e for e in entries if e.get("uuid") and not e.get("isSidechain")]
        piece = select_slice(main)
        problems = checks.implausible(module.NAME, piece, module.usage(piece))
        if "subagents" not in path.parts and not has_user_input(main):
            problems += checks.no_prompts(module.NAME, main)
        log = cleaner.text(render_conversation([cleaner.entry(e) for e in piece], client)[0])
    except Exception as err:  # only its type and place: the message could quote the transcript
        line = err.__traceback__
        while line.tb_next:
            line = line.tb_next
        return [f"{type(err).__name__} in {Path(line.tb_frame.f_code.co_filename).name}:{line.tb_lineno}"]
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", log):
        problems.append("control characters in the log")
    if re.search(re.escape(str(Path.home())) + r"(?![\w.-])", log):
        problems.append("home directory in the log")
    return problems


def summarize(jobs: list) -> list[str]:
    found = Counter(problem for job in jobs for problem in job.result())
    return [f"{what} ({n} sessions)" if n > 1 else what for what, n in sorted(found.items())]


# ---------------------------------------------------------------------- sample

PLAIN = {"type", "subtype", "role", "kind", "status", "phase", "operation", "reason", "commandMode"}


def mask(value, key: str = "", ids: dict | None = None):
    """Keep the structure and hide the content: letters and digits become x."""
    ids = {} if ids is None else ids
    if isinstance(value, dict):
        out: dict = {}
        for k, v in value.items():
            out[k if FIELD.fullmatch(k) else f"key-{len(out) + 1}"] = mask(v, k, ids)
        return out
    if isinstance(value, list):
        return [mask(v, key, ids) for v in value[:3]]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return 1
    if key in PLAIN and re.fullmatch(r"[A-Za-z][\w.-]{0,40}", value):
        return value
    if parse_ts(value) and re.match(r"\d{4}-\d\d-\d\dT", value):
        return "2030-01-01T10:00:00.000Z"
    if re.search(r"(?:id|Id|ID)$", key) and re.fullmatch(r"[\w-]{8,}", value):
        return ids.setdefault(value, f"id-{len(ids) + 1}")  # shows which ids belong together
    masked = re.sub(r"\w", "x", value)
    return masked if len(masked) <= 200 else masked[:200] + "…"


def sample(modules: dict, wanted: str) -> int:
    """The newest record of a type, or the newest one that contains an unknown part of that name."""
    best = None
    for module in modules.values():
        for r, version, name, unknown in records(module):
            if wanted == name or wanted in unknown:
                rank = version_key(version), len(json.dumps(r))
                if best is None or rank >= best[0]:
                    best = rank, r, version
    if best is None:
        print(f"No local record of type {wanted}.", file=sys.stderr)
        return 1
    print(json.dumps(mask(best[1]), indent=2, ensure_ascii=False))
    print(f"{versions([best[2]]).capitalize()}. Text is masked, but field names are kept. "
          "Read it before you share or commit it.", file=sys.stderr)
    return 0


# ---------------------------------------------------------------------- main

def section(title: str, lines: list[str]) -> None:
    if lines:
        print(f"  {title}")
        for line in lines:
            print(f"    {line}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", choices=CLIENTS, help="check only this client")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--sample", metavar="TYPE", help="print one masked record of this type")
    group.add_argument("--update", action="store_true", help="accept the current field names into formats.json")
    args = ap.parse_args()
    modules = {c: m for c, m in CLIENTS.items() if args.client in (None, c)}
    if args.sample:
        return sample(modules, args.sample)

    # Masking secrets takes most of the time: use several processes, longest transcript first.
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        paths = [(path.stat().st_size, c, path) for c, m in modules.items() for path in m.transcripts()]
        jobs: dict = {c: [] for c in modules}
        for _, c, path in sorted(paths, reverse=True):
            jobs[c].append(pool.submit(check_session, c, path))
        return report(modules, jobs, args.update)


def report(modules: dict, jobs: dict, update: bool) -> int:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.exists() else {}
    attention = False
    for client, module in modules.items():
        seen = observe(module)
        if not seen["types"]:
            print(f"{module.NAME}: no local transcripts")
            continue
        known = snapshot.get(client, {"version": "", "types": {}})
        print(f"{module.NAME}: {sum(seen['types'].values())} records, {versions(seen['versions'])}"
              + (f"; formats.json is from {known['version']}" if known["version"] else ""))
        if update:
            current = {name: describe(counts, seen["types"][name]) for name, counts in seen["fields"].items()}
            types = {name: merge(known["types"].get(name, {}), current.get(name, {}))
                     for name in sorted({*known["types"], *current})}
            newest = max([known["version"], *seen["versions"]], key=version_key)
            snapshot[client] = {"version": newest, "types": types}
        unknown = [f"{name} ({sum(v.values())}×, {versions(v)})" for name, v in sorted(seen["unknown"].items())]
        changed, added = ([], []) if update else compare(seen, known["types"])
        problems = summarize(jobs[client])
        section("Unknown to the reader, left out of the logs:", unknown)
        section("Changed fields:", changed)
        section("Sessions that don't add up:", problems)
        section("New fields, for information:", added)
        if unknown or changed or problems:
            attention = True
        else:
            print("  OK")
    if update:
        SNAPSHOT.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
        print(f"Updated {SNAPSHOT.name}")
    if attention:
        print("What to do: https://github.com/emboss/text-first-starter/blob/main/doc/skills/ai-commit/README.md#when-a-format-changes")
    return int(attention)


if __name__ == "__main__":
    sys.exit(main())
