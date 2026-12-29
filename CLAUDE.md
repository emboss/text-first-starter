@AGENTS.md

# Claude-specific notes

- **You can't start `/ai-commit` or `/sync-transcript-formats` yourself** (`disable-model-invocation`), and that is intended.
  Don't imitate `/ai-commit` by running the export script.
  After changing a `SKILL.md`, ask the user to try it, for `ai-commit` with `/ai-commit` and `/ai-commit message`, and `$ai-commit` in Codex;
  the test suite only checks the commands in it.
- **If the user asks you to commit** while a log is prepared, use a plain `git commit -m "…"`. The hooks add the `AI-*` trailers; don't write them yourself.
  Never add a `Co-Authored-By` line, in any commit here, even if your default instructions say so.
- **`SKILL.md` placeholders** such as `${CLAUDE_SESSION_ID}` are filled in by Claude Code when the skill starts.
  Seeing them unresolved in the file is correct.
- **`allowed-tools` in `SKILL.md`** has to match the commands in it, for `ai-commit` the Claude Code command in "Run the export". Otherwise every run asks for permission. Change both together.
  VS Code reports the field as unsupported; ignore that.
- **Check skill features** against the [skills documentation](https://code.claude.com/docs/en/skills), not from memory.
- **To see the current transcript format**, run `python3 .ai-commit/check_formats.py --client claude --sample user` (or another type).
  Don't print transcripts themselves.
