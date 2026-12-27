"""After the merge, gathers the PR code and conversation to update the notes."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from engine import finish
from fetch_pr import NOTES, fetch, git

HISTORY = os.environ.get("NOTES_HISTORY", "/opt/data/obsidian.git")
REVIEW_HEADER = "## Hermes Review"  # same as in skills/pr-review/SKILL.md


def api(path):
    # shortcut: reads up to 100 comments per type; paginate if a PR goes past that.
    req = urllib.request.Request(f"https://api.github.com/{path}?per_page=100",
                                 headers={"Accept": "application/vnd.github+json"})
    if token := os.environ.get("GH_TOKEN"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def conversation(pr, comments):
    """Hermes comments from a person's account: only the header tells its comments apart."""
    parts = [f"# Description, by {pr['pull_request']['user']['login']}\n\n{pr['pull_request'].get('body') or '(empty)'}"]
    # A review has `submitted_at` instead of `created_at`, and often no text of its own.
    for c in sorted(comments, key=lambda c: c.get("created_at") or c.get("submitted_at") or ""):
        if body := c["body"]:
            who = "Hermes" if body.startswith(REVIEW_HEADER) else c["user"]["login"]
            parts.append(f"# Comment by {who}\n\n{body}")
    return "\n\n".join(parts)


def snapshot():
    """Saves the notes as they are, so whatever Hermes writes next can be undone."""
    repo = [f"--git-dir={HISTORY}", f"--work-tree={NOTES}"]
    if not (Path(HISTORY) / "HEAD").exists():
        git("init", "--bare", "-q", HISTORY)
    git(*repo, "add", "-A")
    git(*repo, "-c", "user.name=Hermes", "-c", "user.email=hermes@localhost",
        "commit", "-q", "--allow-empty", "-m", "Notes before Hermes updates them")


if __name__ == "__main__":
    try:
        event = json.load(sys.stdin)
        repo, number = event["repository"]["full_name"], int(event["number"])
        event = fetch(event)
        # Conversation comments, comments on a line, and the summary text of each review.
        comments = [c for kind in ("issues/{}/comments", "pulls/{}/comments", "pulls/{}/reviews")
                    for c in api(f"repos/{repo}/{kind.format(number)}")]
        talk = Path(event["diff_file"]).with_suffix(".conversation.md")
        talk.write_text(conversation(event, comments), encoding="utf-8")
        snapshot()
        finish({**event, "conversation_file": str(talk)}, "pr-notes")
    except subprocess.CalledProcessError as e:
        sys.exit(f"git failed: {e.stderr.decode(errors='replace')[-180:]}")
