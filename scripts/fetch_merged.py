"""Paso 6: después del merge, junta el código y la conversación del PR para actualizar las notas."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from claude_code import finish
from fetch_pr import NOTES, fetch, git

HISTORY = os.environ.get("NOTES_HISTORY", "/opt/data/obsidian.git")
REVIEW_HEADER = "## Review de Hermes"  # igual que en skills/pr-review/SKILL.md


def api(path):
    # shortcut: lee hasta 100 comentarios por tipo; paginar si un PR pasa de eso.
    req = urllib.request.Request(f"https://api.github.com/{path}?per_page=100",
                                 headers={"Accept": "application/vnd.github+json"})
    if token := os.environ.get("REPO_READ_AUTH"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def conversation(pr, comments):
    """Hermes comenta con la cuenta de una persona: solo el encabezado distingue sus comentarios."""
    parts = [f"# Descripción, de {pr['pull_request']['user']['login']}\n\n{pr['pull_request'].get('body') or '(vacía)'}"]
    for c in sorted(comments, key=lambda c: c["created_at"]):
        body = c["body"] or ""
        who = "Hermes" if body.startswith(REVIEW_HEADER) else c["user"]["login"]
        parts.append(f"# Comentario de {who}\n\n{body}")
    return "\n\n".join(parts)


def snapshot():
    """Guarda las notas como están, para poder deshacer lo que Hermes escriba ahora."""
    repo = [f"--git-dir={HISTORY}", f"--work-tree={NOTES}"]
    if not (Path(HISTORY) / "HEAD").exists():
        git("init", "--bare", "-q", HISTORY)
    git(*repo, "add", "-A")
    git(*repo, "-c", "user.name=Hermes", "-c", "user.email=hermes@localhost",
        "commit", "-q", "--allow-empty", "-m", "Notas antes de que Hermes las actualice")


if __name__ == "__main__":
    try:
        event = json.load(sys.stdin)
        repo, number = event["repository"]["full_name"], int(event["number"])
        event = fetch(event)
        comments = api(f"repos/{repo}/issues/{number}/comments") + api(f"repos/{repo}/pulls/{number}/comments")
        talk = Path(event["diff_file"]).with_suffix(".conversacion.md")
        talk.write_text(conversation(event, comments), encoding="utf-8")
        snapshot()
        finish({**event, "conversation_file": str(talk)}, "pr-notas")
    except subprocess.CalledProcessError as e:
        sys.exit(f"git falló: {e.stderr.decode(errors='replace')[-180:]}")
