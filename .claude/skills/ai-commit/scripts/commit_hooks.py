#!/usr/bin/env python3
"""The Git side of the ai-commit skill; called by the hooks in .githooks/.

Everything here only acts on a commit that adds the log prepared by
export_transcript.py. Other commits pass through untouched.

  pre-commit          measures the human edits and writes them into the log
  prepare-commit-msg  inserts the prepared message and the trailers
  commit-msg          refuses a commit without a real subject line
  post-commit         marks the conversation as committed
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the repository

from export_transcript import (SUBJECT_PLACEHOLDER, file_hash, git, human_edits_text, load_state,  # noqa: E402
                               measure_human_edits, save_state, settle, update_log_human_edits)


def log_is_being_added(pending: dict) -> bool:
    return bool(git("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=A", "--", pending["log_file"]))


def pre_commit(state: dict, pending: dict) -> None:
    log = Path(pending["log_file"])
    if not log.exists() or not log_is_being_added(pending):
        return
    declared = pending["declared_human_edits"]
    level, detail = measure_human_edits(pending["claude_files"], pending["log_file"])
    untouched = file_hash(log) == pending["sha256"]
    log.write_text(update_log_human_edits(log.read_text(encoding="utf-8"), declared, level, detail), encoding="utf-8")
    git("add", "--", str(log))  # also picks up manual corrections to the log
    if untouched:
        pending["sha256"] = file_hash(log)
    pending["human_edits"] = human_edits_text(declared, level, detail)
    save_state(state)


def prepare_commit_msg(pending: dict, msg_file: str, source: str = "", *_) -> None:
    if source in ("merge", "squash") or not log_is_being_added(pending):
        return
    path = Path(msg_file)
    trailers = [*pending["trailers"], f"Human-Edits: {pending['human_edits']}"]
    if not source:  # plain `git commit`: the editor opens with our message
        if pending["message"]:
            trailers.append("AI-Message-Draft: yes")
        text = (pending["message"] or SUBJECT_PLACEHOLDER) + "\n\n" + "\n".join(trailers + pending["co_authors"]) + "\n"
        path.write_text(text + path.read_text(encoding="utf-8"), encoding="utf-8")
        return
    # -m, -F, --amend, commit.template: keep that message, only add the trailers.
    # An amended commit may already reference another log, which has to stay.
    single = "addIfDifferent" if source == "commit" else "replace"
    sessions = [t for t in trailers if t.startswith("AI-Session:")]
    for if_exists, group in ((single, [t for t in trailers if t not in sessions]),
                             ("addIfDifferent", sessions + pending["co_authors"])):
        cmd = ["git", "interpret-trailers", "--in-place", "--where", "end", "--if-exists", if_exists]
        subprocess.run([*cmd, *(a for t in group for a in ("--trailer", t)), msg_file], check=True)


def commit_msg(pending: dict, msg_file: str) -> str:
    """-> the reason to refuse the commit, or an empty string"""
    if not log_is_being_added(pending):
        return ""
    lines = Path(msg_file).read_text(encoding="utf-8").splitlines()
    subject = next((l for l in lines if l.strip() and not l.startswith("#")), "")
    if SUBJECT_PLACEHOLDER not in lines and not subject.startswith("AI-Transcript:"):
        return ""
    return ("Commit aborted: the subject line is still missing.\n"
            "Run git commit again, or continue with the text you just entered:\n"
            '  git commit -e -F "$(git rev-parse --git-path COMMIT_EDITMSG)"')


def post_commit(state: dict, pending: dict) -> None:
    if git("ls-tree", "--name-only", "HEAD", "--", pending["log_file"]):
        settle(state)
        save_state(state)


def main() -> int:
    hook, *args = sys.argv[1:]
    try:
        state = load_state()
        pending = state["pending"]
        if not pending:
            return 0
        if hook == "pre-commit":
            pre_commit(state, pending)
        elif hook == "prepare-commit-msg":
            prepare_commit_msg(pending, *args)
        elif hook == "commit-msg":
            reason = commit_msg(pending, *args)
            if reason:
                print(reason, file=sys.stderr)
                return 1
        elif hook == "post-commit":
            post_commit(state, pending)
    except (Exception, SystemExit) as e:  # a bug in here must never block a commit
        print(f"ai-commit: {hook} hook skipped: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
