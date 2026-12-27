"""Writes the review or the notes with Claude Code instead of Hermes' own model.

A Claude subscription may only be used through the official `claude` program, not from Hermes. So when
there is a Claude token, the route scripts hand the job to this file and Hermes calls no model at all.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

SKILLS = Path(os.environ.get("SKILLS_DIR", "/opt/data/skills"))
LOG = Path(os.environ.get("CLAUDE_LOG", "/opt/data/logs/claude-code.log"))
READ = ["Read", "Grep", "Glob"]
TOOLS = {"pr-review": [*READ, "Agent"], "pr-notes": [*READ, "Write", "Edit"]}


def finish(event, task):
    """Last line of every route script: with a Claude token, start `claude` and silence Hermes."""
    if not os.environ.get("REVIEW_CLAUDE_AUTH"):
        print(json.dumps(event))
        return
    # Detached: a review takes minutes and GitHub waits 10 seconds for the answer.
    with LOG.open("a") as log:
        job = subprocess.Popen([sys.executable, __file__, task], stdin=subprocess.PIPE, stdout=log, stderr=log,
                               start_new_session=True)
        job.stdin.write(json.dumps(event).encode())
        job.stdin.close()
    print("[SILENT]")


def prompt(event, task):
    pr = event["pull_request"]
    lines = [f"PR #{event['number']} of {event['repository']['full_name']}: {pr['title']}",
             f"Link: {pr['html_url']}", f"PR code: {event['workdir']}", f"Changes: {event['diff_file']}",
             f"Notes: {event['notes_dir']}"]
    if "conversation_file" in event:
        lines.append(f"Conversation: {event['conversation_file']}")
    else:
        lines.append(f"Description, written by the author:\n{pr.get('body') or '(empty)'}")
    folder = SKILLS / task
    return f"{(folder / 'SKILL.md').read_text(encoding='utf-8')}\n\nThe references are in {folder}.\n\n" + "\n".join(lines)


def ask_claude(event, task):
    notes = Path(event["notes_dir"]).parent
    # Edit rules also cover Write; the double slash marks an absolute path.
    allowed = [f"Edit(/{notes}/**/*.md)" if t in ("Write", "Edit") else t for t in TOOLS[task]]
    empty = LOG.parent / "claude-empty"  # started outside the PR, so its settings are never loaded
    empty.mkdir(exist_ok=True)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
    env["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["REVIEW_CLAUDE_AUTH"]
    cmd = ["claude", "-p", "--restricted", "--strict-mcp-config",
           "--model", os.environ.get("CLAUDE_MODEL") or "opus", "--permission-mode", "dontAsk",
           "--no-session-persistence", "--tools", ",".join(TOOLS[task]),
           "--allowedTools", ",".join(allowed),
           "--add-dir", str(Path(event["diff_file"]).parent), str(SKILLS / task), str(notes)]
    # The prompt goes through stdin: it is long and must not show up in the process list.
    return subprocess.run(cmd, input=prompt(event, task), cwd=empty, env=env, check=True, text=True,
                          capture_output=True, timeout=1800).stdout.strip()


def main(task):
    event = json.load(sys.stdin)
    repo, number = event["repository"]["full_name"], str(int(event["number"]))
    try:
        answer = ask_claude(event, task)
        if task == "pr-review":
            # When it waits for subagents, `claude` also prints its progress: the review comes last.
            answer = answer[max(answer.rfind("## Hermes Review"), 0):]
            # This `gh` is gh_reviews_only.py: it rejects anything that does not start like a review.
            env = {**os.environ, "GH_TOKEN": os.environ.get("REPO_READ_AUTH", "")}
            subprocess.run(["gh", "pr", "comment", number, "--repo", repo, "--body", answer], env=env, check=True)
        print(f"{task} {repo}#{number}: done. {answer[:200]}", flush=True)
    except subprocess.CalledProcessError as e:
        sys.exit(f"{task} {repo}#{number}: {e.cmd[0]} failed: {(e.stderr or '')[-500:]} {(e.stdout or '')[-500:]}")


if __name__ == "__main__":
    main(sys.argv[1])
