"""The supported AI clients, one module each. The exporter knows them only through this interface:

  NAME, ASSISTANT       "Claude Code" (the program) and "Claude" (who speaks in the log)
  PROVIDER              key in pricing.json
  PRICE_NOTE            what the cost is, for the log's footnote; {date} is the provider's as_of
  CREDITS               optional (front matter key, label, trailer) for usage with a credits field.
                        A missing charge is None, a free request is 0.
  VERSION_FIELD         front matter field for the client version; also identifies the client's logs
  USED, IGNORED         the record types the reader handles, and those it skips on purpose
  INSIDE                nested objects whose fields matter, for check_formats.py
  TAGS                  names of the tags the client itself writes into texts, e.g. "command-name". They stay readable
                        in the samples of check_formats.py. Any other tag could be content and is masked.

  transcripts()                             -> every local transcript, for check_formats.py
  record_type(record), record_version(record) -> names from an unprocessed record; the version may be ""
  unknown(record)                           -> names of everything in it that the reader has no rule for

  discover(root, session, notes)            -> ({session id: path}, {parent id: [child path]})
      Sessions started in this repository, plus `session` wherever it was started.
  read(path, paths, notes)                  -> entries (see below)
  subagents(s, children, ignored, notes)    -> entries of subagents active during session s
  usage(entries)                            -> {response id: token counts and model}
  price(usage, pricing)                     -> {category: USD per million tokens x tokens}, None if unknown.
      `pricing` is the provider's entry in pricing.json. Use the "unitemized" category
      when only the total is known.
  edit_tracker(entries, root)               -> function(entry, files) that updates the AI's last file versions
  spoken(block, result, detail)             -> Markdown: a public message, a plan or an unanswered question from a tool
      call, otherwise "". Tool calls are not part of the log, so anything else in them is lost.
  decision(name, inp, text, result, detail, summary)
                                            -> (type, heading, visible Markdown) of a tool call the user decided on

An entry has a uuid, a timestamp, a type ("user" or "assistant"), message.content in blocks, and optionally
effort, model and version. Its kind is one of: prompt, command, shell, output (of those two), answer,
interrupt, declined (with the block of the rejected call), compact, tool_result, assistant, usage, edit, or "" for anything else.
`skill` marks turns that run this skill, `synthetic` replies that did not come from the model, and `unknown`
lists the names from unknown(). Never skip something unknown without listing it there. Entries hold complete content: nothing may be cut off
before Cleaner.entry() has masked the secrets. Whatever a reader leaves out goes into `notes`.

A new client needs a module here, an entry in CLIENTS and in pricing.json, and its command in SKILL.md.
"""
from . import claude, codex, copilot

CLIENTS = {"claude": claude, "codex": codex, "copilot": copilot}
