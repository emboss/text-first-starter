"""A throwaway Git repository and fake sessions for the tests.

Nothing here touches your own Git configuration, home directory or client
sessions: every test gets its own temporary directory with all three.

Set AI_COMMIT_KEEP=1 to keep these directories and print where they are.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
TEMPLATE = PROJECT / "template"
SCRIPTS = TEMPLATE / ".ai-commit"
EXPORT = ".ai-commit/export_transcript.py"

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

REJECTED = ("The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, "
            "the new_string was NOT written to the file). To tell you how to proceed, the user said:\n")


class ClaudeSession:
    """Builds a transcript in the format Claude Code writes to ~/.claude/projects/."""
    client = "claude"

    def __init__(self, repo: Repo, name: str, cwd: Path, start: str):
        self.repo, self.name, self.cwd = repo, name, cwd
        self.time = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
        self.entries: list[dict] = []

    def add(self, type_: str, **fields) -> Session:
        self.time += timedelta(seconds=1)
        self.entries.append({
            "type": type_, "uuid": f"{self.name}-{len(self.entries)}", "sessionId": self.name,
            "timestamp": self.time.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "version": "2.1.358", "cwd": str(self.cwd), **fields})
        folder = self.repo.config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.cwd))
        folder.mkdir(parents=True, exist_ok=True)
        lines = "".join(json.dumps(e) + "\n" for e in self.entries)
        (folder / f"{self.name}.jsonl").write_text(lines, encoding="utf-8")
        return self

    def user(self, content, **fields) -> Session:
        return self.add("user", message={"role": "user", "content": content}, **fields)

    def claude(self, content, model: str = "claude-opus-5-6", **usage) -> Session:
        content = [{"type": "text", "text": content}] if isinstance(content, str) else content
        usage = {"input_tokens": 1000, "output_tokens": 1000, "cache_creation_input_tokens": 1000,
                 "cache_read_input_tokens": 100_000, "speed": "standard",
                 "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 1000}, **usage}
        return self.add("assistant", effort="high", message={
            "role": "assistant", "id": f"msg-{self.name}-{len(self.entries)}", "model": model, "content": content, "usage": usage})

    assistant = claude

    def tool(self, name: str, inp: dict, result: str = "ok", detail=None, error: bool = False) -> Session:
        """A tool call and its result."""
        id_ = f"tool-{self.name}-{len(self.entries)}"
        self.claude([{"type": "tool_use", "id": id_, "name": name, "input": inp}])
        return self.user([{"type": "tool_result", "tool_use_id": id_, "content": result, "is_error": error}],
                         toolUseResult=detail)

    def write(self, file: str, content: str, before: str | None = None) -> Session:
        return self.tool("Write", {"file_path": str(self.repo.path / file), "content": content},
                         detail={"originalFile": before, "content": content})

    def edit(self, file: str, old: str, new: str, before: str | None, accepted: str | None = None) -> Session:
        """`accepted` is the text after the user changed Claude's edit in the IDE."""
        return self.tool("Edit", {"file_path": str(self.repo.path / file), "old_string": old, "new_string": new},
                         detail={"originalFile": before, "oldString": old, "newString": accepted or new,
                                 "userModified": accepted is not None})

    def command(self, name: str, output: str = "") -> Session:
        self.user(f"<command-name>/{name}</command-name>\n<command-args></command-args>")
        return self.user(f"<local-command-stdout>{output}</local-command-stdout>") if output else self

    def system_command(self, name: str, args: str = "", output: str = "") -> Session:
        """A local command the way newer versions record it."""
        self.add("system", subtype="local_command", isMeta=False,
                 content=f"<command-name>/{name}</command-name>\n<command-args>{args}</command-args>")
        return self.system_output(name, output, args) if output else self

    def system_output(self, name: str, output: str, args: str = "") -> Session:
        return self.add("system", subtype="local_command", isMeta=False, commandRun={"command": name, "args": args},
                        content=f"<local-command-stdout>{output}</local-command-stdout>")

    def queued(self, text: str, mode: str = "prompt") -> Session:
        return self.add("attachment", attachment={"type": "queued_command", "prompt": text, "commandMode": mode})

    def ai_commit(self) -> Session:
        """The turn that runs the skill."""
        return self.command("ai-commit").claude("SKILL TURN")


Session = ClaudeSession  # existing Claude fixtures


class CodexSession:
    """Synthetic rollout. Write both legacy views, as Codex does."""
    client = "codex"

    def __init__(self, repo, name, cwd, start, **meta):
        self.repo, self.name, self.cwd = repo, name, cwd
        self.time = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
        self.entries = []
        self.path = repo.codex / "sessions" / self.time.strftime("%Y/%m/%d") / f"rollout-{start}-{name}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.add("session_meta", id=name, cwd=str(cwd), cli_version="0.180.0", **meta)
        self.context()

    def add(self, record, **payload):
        self.time += timedelta(seconds=1)
        entry = {"timestamp": self.time.isoformat(), "type": record, "payload": payload}
        self.entries.append(entry)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return self

    def context(self, model="gpt-5.3-codex", effort="high"):
        return self.add("turn_context", model=model, effort=effort, cwd=str(self.cwd))

    def event(self, kind, **fields):
        return self.add("event_msg", type=kind, **fields)

    def item(self, kind, **fields):
        return self.event("item_completed", item={"type": kind, **fields})

    def response(self, kind, **fields):
        return self.add("response_item", type=kind, **fields)

    def user(self, text):
        self.response("message", role="user", content=[{"type": "input_text", "text": text}])
        return self.event("user_message", message=text)

    def assistant(self, text):
        self.response("message", role="assistant", content=[{"type": "output_text", "text": text}])
        self.event("agent_message", message=text)
        return self.usage()

    def usage(self, **fields):
        usage = {"input_tokens": 2000, "cached_input_tokens": 1000, "output_tokens": 1000,
                 "reasoning_output_tokens": 100, **fields}
        return self.add("token_usage_record", response_id=f"r-{self.name}-{len(self.entries)}", usage=usage)

    def tool(self, name, inp, result="ok"):
        call = f"tool-{len(self.entries)}"
        self.response("function_call", call_id=call, name=name, arguments=json.dumps(inp))
        return self.response("function_call_output", call_id=call, output=result)

    def patch(self, file, status="completed", **change):
        return self.event("patch_apply_end", call_id=f"patch-{len(self.entries)}", status=status,
                          success=status == "completed", changes={file: change})

    def write(self, file, content):
        return self.patch(file, type="add", content=content)

    def exec(self, script, result="Script completed", **fields):
        """Newer versions run most tools from a script."""
        call = f"exec-{len(self.entries)}"
        self.response("custom_tool_call", call_id=call, name="exec", input=script)
        return self.response("custom_tool_call_output", call_id=call, output=[{"type": "input_text", "text": result}], **fields)

    def ask(self, question, *options):
        return self.tool("request_user_input_async", {"questions": [{"title": question, "options": options}]}, '{"accepted": true}')

    def reply(self, question, answer):
        rows = json.dumps([{"id": "x", "question": question, "answer": answer}])
        return self.user(f"<send_user_message_question_reply>\n{rows}\n</send_user_message_question_reply>")

    def ai_commit(self):
        return self.user("$ai-commit message").assistant("SKILL TURN")


class CopilotSession:
    """Builds an event log in the format Copilot writes to ~/.copilot/session-state/."""
    client = "copilot"
    # Billionths of an AI credit per million tokens
    RATES = {"input": 400e9, "cache_write": 500e9, "cache_read": 20e9, "output": 2000e9}

    def __init__(self, repo, name, cwd, start):
        self.repo, self.name, self.cwd = repo, name, cwd
        self.time = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
        self.entries = []
        self.path = repo.copilot / "session-state" / name / "events.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.add("session.start", sessionId=name, copilotVersion="1.0.0", selectedModel="claude-opus-5-6",
                 reasoningEffort="high", context={"cwd": str(cwd)})

    def add(self, type_, agent="", **data):
        self.time += timedelta(seconds=1)
        entry = {"type": type_, "id": f"{self.name}-{len(self.entries)}", "parentId": None,
                 "timestamp": self.time.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "data": data}
        if agent:
            entry["agentId"] = agent
        self.entries.append(entry)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return self

    def user(self, content, **data):
        return self.add("user.message", content=content, **data)

    def message(self, content="", requests=(), agent=""):
        return self.add("assistant.message", agent, content=content, model="claude-opus-5-6",
                        toolRequests=list(requests))

    def assistant(self, text, agent=""):
        return self.message(text, agent=agent).usage(agent=agent)

    def usage(self, agent="", **fields):
        rows = [("input", 1000), ("cache_write", 1000), ("cache_read", 10_000), ("output", 1000)]
        details = [{"tokenType": kind, "tokenCount": n, "costPerBatch": self.RATES[kind], "batchSize": 1_000_000}
                   for kind, n in rows]
        usage = {"model": "claude-opus-5-6", "inputTokens": 12_000, "outputTokens": 1000, "cacheReadTokens": 10_000,
                 "cacheWriteTokens": 1000, "aiCreditsStatus": "complete", "reasoningEffort": "high",
                 "accounting": {"usageId": f"u-{self.name}-{len(self.entries)}"},
                 "copilotUsage": {"totalNanoAiu": 3_100_000_000, "tokenDetails": details}, **fields}
        return self.add("session.usage_record", agent, usage=usage)

    def call(self, name, inp, agent=""):
        """A tool call without its result -> its ID."""
        id_ = f"tool-{self.name}-{len(self.entries)}"
        self.message(requests=[{"toolCallId": id_, "name": name, "arguments": inp}], agent=agent)
        self.add("tool.execution_start", agent, toolCallId=id_, toolName=name, arguments=inp)
        return id_

    def done(self, id_, result="ok", error=False, agent=""):
        return self.add("tool.execution_complete", agent, toolCallId=id_, success=not error,
                        result={"content": result})

    def tool(self, name, inp, result="ok", error=False, agent=""):
        return self.done(self.call(name, inp, agent), result, error, agent)

    def respond(self, name, inp, response, actor="human_response", result="ok"):
        """A question or plan review with the recorded response."""
        id_ = self.call(name, inp)
        self.add("human_response.recorded", toolCallId=id_, actor=actor, response=response)
        return self.done(id_, result)

    def write(self, file, content):
        return self.tool("create", {"path": str(self.repo.path / file), "file_text": content})

    def edit(self, file, old, new):
        return self.tool("edit", {"path": str(self.repo.path / file), "old_str": old, "new_str": new})

    def patch(self, patch):
        return self.tool("apply_patch", patch)

    def ai_commit(self):
        return self.user("/ai-commit message").assistant("SKILL TURN")


class Repo:
    """A Git repository with the skill and the hooks installed."""

    def __init__(self, base: Path, hooks: bool = True, initial_commit: bool = True, client="claude"):
        self.client, self.codex, self.copilot = client, base / "codex", base / "copilot"
        self.path, self.config, home = base / "app", base / "claude", base / "home"
        home.mkdir()
        self.path.mkdir()
        self.config.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE", "CODEX", "COPILOT"))}
        self.env.update(HOME=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                        CODEX_HOME=str(self.codex), COPILOT_HOME=str(self.copilot), CLAUDE_CONFIG_DIR=str(self.config),
                        LC_ALL="C.UTF-8", TZ="UTC", PYTHONDONTWRITEBYTECODE="1")
        # Stands in for the editor: replaces the first line of the message.
        self.editor = base / "editor.py"
        self.editor.write_text("import os, sys\n"
                               "lines = open(sys.argv[1], encoding='utf-8').read().split('\\n')\n"
                               "lines[0] = os.environ['TEST_SUBJECT']\n"
                               "open(sys.argv[1], 'w', encoding='utf-8').write('\\n'.join(lines))\n", encoding="utf-8")
        for path in (".ai-commit", ".agents/skills/ai-commit", ".claude/skills/ai-commit", ".githooks",
                     "doc/ai-log/README.md", ".gitattributes"):
            source, target = TEMPLATE / path, self.path / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir() and not source.is_symlink():
                shutil.copytree(source, target, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(source, target, follow_symlinks=False)

        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        if initial_commit:  # before the hooks are active: they start Python four times per commit, in almost every test
            self.git("add", "-A")
            self.git("commit", "-qm", "Initial commit")
        if hooks:
            self.activate_hooks()

    def activate_hooks(self) -> None:
        self.git("config", "core.hooksPath", ".githooks")

    def own_hook(self, name: str, folder: str = ".git/hooks", call: str = "") -> None:
        """A hook of the user that prints its name, and calls ours as described in doc/ai-log/README.md."""
        line = f'[ ! -x .githooks/{call} ] || .githooks/{call} "$@" || exit 1\n' if call else ""
        file = self.path / folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"#!/bin/sh\n# .githooks/{name} in a comment is no call\n{line}echo own {name} >&2\n", encoding="utf-8")
        file.chmod(0o755)

    def run(self, *cmd: str, check: bool = True, stdin: str = "", cwd: Path | None = None, **env):
        r = subprocess.run(cmd, cwd=cwd or self.path, env={**self.env, **env}, input=stdin,
                           capture_output=True, text=True, encoding="utf-8")
        if check and r.returncode:
            raise AssertionError(f"{' '.join(cmd)} failed ({r.returncode}):\n{r.stdout}{r.stderr}")
        return r

    def git(self, *args: str, **kw) -> str:
        return self.run("git", *args, **kw).stdout.strip()

    def commit(self, *args: str, subject: str | None = None, **kw):
        """`git commit`; without a subject the editor is closed without a change."""
        editor = f'"{sys.executable}" "{self.editor}"' if subject else "true"
        return self.run("git", "commit", "-q", *args, GIT_EDITOR=editor, TEST_SUBJECT=subject or "", **kw)

    def export(self, session: ClaudeSession | CodexSession | CopilotSession | None = None, *args: str, **kw) -> str:
        """Run the script the way the skill does -> its output."""
        current = ["--session", session.name] if session else []
        client = session.client if session else self.client
        return self.run(sys.executable, EXPORT, "--client", client, *current, "--slug", "test-work", *args, **kw).stdout

    def session(self, name: str, cwd: Path | None = None, start: str = "2030-01-01T10:00:00",
                client=None, **meta):
        builders = {"claude": ClaudeSession, "codex": CodexSession, "copilot": CopilotSession}
        return builders[client or self.client](self, name, cwd or self.path, start, **meta)

    def write(self, file: str, content: str) -> None:
        (self.path / file).write_text(content, encoding="utf-8")

    def log_files(self) -> list[Path]:
        """Oldest first."""
        return sorted((self.path / "doc/ai-log").glob("[0-9]*.md"), key=lambda f: f.stat().st_mtime_ns)

    def log(self) -> str:
        """The content of the only log."""
        (file,) = self.log_files()
        return file.read_text(encoding="utf-8")

    def message(self) -> str:
        return self.git("log", "-1", "--format=%B")

    def trailer(self, key: str) -> list[str]:
        """Trailer values of the last commit, as Git itself parses them."""
        return self.git("log", "-1", f"--format=%(trailers:key={key},valueonly)").splitlines()

    def state(self) -> dict:
        return json.loads((self.path / ".git/ai-log/state.json").read_text(encoding="utf-8"))


class RepoTestCase(unittest.TestCase):
    maxDiff = None
    client = "claude"

    def make_repo(self, **options) -> Repo:
        base = Path(os.path.realpath(tempfile.mkdtemp(prefix="ai-commit-test-")))
        if os.environ.get("AI_COMMIT_KEEP"):
            print(f"\n{self.id()}: {base / 'app'}", file=sys.stderr)
        else:
            self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        return Repo(base, client=self.client, **options)

    def setUp(self) -> None:
        self.repo = self.make_repo()
