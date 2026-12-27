"""Permission to write notes, kept apart from permission to read files.

Hermes' `file` toolset both reads and writes, so it is left with nowhere to write
(HERMES_WRITE_SAFE_ROOT in run.py) and only the `notes` route gets this tool.
Unused with a Claude account: scripts/claude_code.py enforces the limit there.
"""
import json
import os
from pathlib import Path

NOTES = Path(os.environ.get("NOTES_DIR", "/opt/data/notes")).resolve()


def write_note(args, **_):
    path = (NOTES / args["path"]).resolve()
    if path.suffix != ".md" or not path.is_relative_to(NOTES):
        return json.dumps({"error": f"only .md files inside {NOTES} can be written"})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(args["text"], encoding="utf-8")
    return json.dumps({"written": str(path)})


def register(ctx):
    text = {"type": "string"}
    # Without default_platforms, Hermes gives the tool to every route, even those that don't list it.
    ctx.register_tool(name="write_note", toolset="notes", handler=write_note, default_platforms=("cli",), schema={
        "name": "write_note",
        "description": "Creates or fully replaces a .md note. `path`: full path of the note.",
        "parameters": {"type": "object", "properties": {"path": text, "text": text}, "required": ["path", "text"]}})
