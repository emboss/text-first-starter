"""A throwaway Git repository and fake Claude Code sessions for the tests.

Nothing here touches your own Git configuration, home directory or Claude Code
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

PROJECT = Path(__file__).resolve().parent.parent
SCRIPTS = PROJECT / ".claude/skills/ai-commit/scripts"
EXPORT = ".claude/skills/ai-commit/scripts/export_transcript.py"

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

REJECTED = ("The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, "
            "the new_string was NOT written to the file). To tell you how to proceed, the user said:\n")


class Session:
    """Builds a transcript in the format Claude Code writes to ~/.claude/projects/."""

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

    def queued(self, text: str, mode: str = "prompt") -> Session:
        return self.add("attachment", attachment={"type": "queued_command", "prompt": text, "commandMode": mode})

    def ai_commit(self) -> Session:
        """The turn that runs the skill."""
        return self.command("ai-commit").claude("SKILL TURN")


class Repo:
    """A Git repository with the skill and the hooks installed."""

    def __init__(self, base: Path, hooks: bool = True, initial_commit: bool = True):
        self.path, self.config, home = base / "app", base / "claude", base / "home"
        home.mkdir()
        self.path.mkdir()
        self.config.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE"))}
        self.env.update(HOME=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                        CLAUDE_CONFIG_DIR=str(self.config), LC_ALL="C.UTF-8", TZ="UTC", PYTHONDONTWRITEBYTECODE="1")
        # Stands in for the editor: replaces the first line of the message.
        self.editor = base / "editor.py"
        self.editor.write_text("import os, sys\n"
                               "lines = open(sys.argv[1], encoding='utf-8').read().split('\\n')\n"
                               "lines[0] = os.environ['TEST_SUBJECT']\n"
                               "open(sys.argv[1], 'w', encoding='utf-8').write('\\n'.join(lines))\n", encoding="utf-8")
        no_cache = shutil.ignore_patterns("__pycache__")
        shutil.copytree(PROJECT / ".claude/skills/ai-commit", self.path / ".claude/skills/ai-commit", ignore=no_cache)
        shutil.copytree(PROJECT / ".githooks", self.path / ".githooks")
        (self.path / "doc/ai-log").mkdir(parents=True)
        shutil.copy(PROJECT / "doc/ai-log/README.md", self.path / "doc/ai-log")
        shutil.copy(PROJECT / ".gitattributes", self.path)

        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        if hooks:
            self.activate_hooks()
        if initial_commit:
            self.git("add", "-A")
            self.git("commit", "-qm", "Initial commit")

    def activate_hooks(self) -> None:
        self.git("config", "core.hooksPath", ".githooks")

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

    def export(self, session: Session | None = None, *args: str, **kw) -> str:
        """Run the script the way the skill does -> its output."""
        current = ["--session", session.name] if session else []
        return self.run(sys.executable, EXPORT, *current, "--slug", "test-work", *args, **kw).stdout

    def session(self, name: str, cwd: Path | None = None, start: str = "2030-01-01T10:00:00") -> Session:
        return Session(self, name, cwd or self.path, start)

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

    def make_repo(self, **options) -> Repo:
        base = Path(os.path.realpath(tempfile.mkdtemp(prefix="ai-commit-test-")))
        if os.environ.get("AI_COMMIT_KEEP"):
            print(f"\n{self.id()}: {base / 'app'}", file=sys.stderr)
        else:
            self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        return Repo(base, **options)

    def setUp(self) -> None:
        self.repo = self.make_repo()
