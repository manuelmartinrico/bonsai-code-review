"""Writes the review or the notes, with Claude Code or with OpenCode and an OpenRouter model.

The receiver gets the GitHub event, the route scripts fetch the code and hand the job to this file.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(os.environ.get("SKILLS_DIR", "/opt/data/skills"))


def finish(event, task):
    """Last line of every route script: start the job and return."""
    # Detached: a review takes minutes and GitHub waits 10 seconds for the answer.
    job = subprocess.Popen([sys.executable, __file__, task], stdin=subprocess.PIPE, start_new_session=True)
    job.stdin.write(json.dumps(event).encode())
    job.stdin.close()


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


def readable(event, task):
    """What the model may read: the PR, the skill and the notes of every repo. It writes only this repo's notes."""
    return [Path(event["diff_file"]).parent, SKILLS / task, Path(event["notes_dir"]).parent]


def claude(event, task):
    """The official `claude` program: the only one allowed to use a Claude subscription."""
    tools = ["Read", "Grep", "Glob", *(["Write", "Edit"] if task == "pr-notes" else ["Agent"])]
    # Edit rules also cover Write; the double slash marks an absolute path.
    allowed = [f"Edit(/{event['notes_dir']}/**/*.md)" if t in ("Write", "Edit") else t for t in tools]
    # restricted: no commands, no web, no settings from disk, and files only inside the folders of --add-dir.
    return (["claude", "-p", "--restricted", "--strict-mcp-config", "--model", os.environ.get("MODEL", ""),
             "--permission-mode", "dontAsk", "--no-session-persistence", "--tools", ",".join(tools),
             "--allowedTools", ",".join(allowed), "--add-dir", *map(str, readable(event, task))],
            {"CLAUDE_CODE_OAUTH_TOKEN": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")})


def opencode(event, task):
    """OpenCode with an OpenRouter model. Everything is denied except what `readable` and the task allow."""
    rules = [("*", "*", "deny"), ("glob", "*", "allow"), ("grep", "*", "allow")]  # the last match wins
    rules += [(action, f"{folder}/*", "allow") for folder in readable(event, task)
              for action in ("external_directory", "read")]
    rules += ([("edit", f"{event['notes_dir']}/*.md", "allow")] if task == "pr-notes"
              else [("subagent", "goldfish", "allow")])

    def permissions(rules):
        return [{"action": a, "resource": r, "effect": e} for a, r, e in rules]
    config = {"update": "disable", "share": "disabled",
              # Without this, OpenCode silently sends the code to a free model when OpenRouter fails.
              "policies": [{"action": "provider.use", "resource": "*", "effect": "deny"},
                           {"action": "provider.use", "resource": "openrouter", "effect": "allow"}],
              "permissions": permissions(rules),
              "agents": {"goldfish": {"mode": "subagent", "description": "Tries to refute one finding, without context",
                                      "permissions": permissions([("subagent", "*", "deny")])}}}
    model = f"openrouter/{os.environ.get('MODEL', '')}"
    return (["opencode", "run", "--standalone", "--title", task, "--model", model],
            {"OPENROUTER_API_KEY": os.environ.get("OPENROUTER_API_KEY", ""),
             "OPENCODE_CONFIG_CONTENT": json.dumps(config), "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
             "OPENCODE_DISABLE_CLAUDE_CODE": "1"})


def ask(event, task):
    # run.py passes the key of one engine only.
    command, keys = (claude if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") else opencode)(event, task)
    # A throwaway home, outside the PR: its settings are never loaded and no session is kept. The model
    # starts in another empty folder, because it can read the one it starts in and the home holds account ids.
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as empty:
        # The prompt goes through stdin: it is long and must not show up in the process list.
        return subprocess.run(command, input=prompt(event, task), cwd=empty, check=True, text=True, capture_output=True,
                              env={"PATH": os.environ["PATH"], "HOME": home, **keys}, timeout=1800).stdout.strip()


def review_only(answer):
    """While they wait for subagents, both programs also print their progress: the review comes last."""
    # Only a line that is exactly the header counts: a finding may quote it.
    starts = [m.start() for m in re.finditer(r"^## Hermes Review[ \t]*$", answer, re.M)]
    return answer[starts[-1] if starts else 0:]


def main(task):
    event = json.load(sys.stdin)
    repo, number = event["repository"]["full_name"], str(int(event["number"]))
    # This `gh` is gh_reviews_only.py: it rejects anything that does not start like a review.
    post = ["gh", "pr", "comment", number, "--repo", repo, "--body"]
    # One job at a time: two merges in a row would overwrite each other's notes, and a burst of pushes
    # would start that many reviews at once.
    lock = (Path(tempfile.gettempdir()) / "job.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        answer = ask(event, task)
        if task == "pr-review":
            answer = review_only(answer)
            subprocess.run([*post, answer], check=True)
        print(f"{task} {repo}#{number}: done. {answer[:200]}", flush=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        if task == "pr-review":  # the PR must show that no review is coming; the reason stays in the log
            subprocess.run([*post, "## Hermes Review\n\nNo se pudo completar la revisión."])
        sys.exit(f"{task} {repo}#{number}: {e.cmd[0]} {type(e).__name__}: "
                 f"{(e.stderr or '')[-500:]} {(e.stdout or '')[-500:]}")


if __name__ == "__main__":
    main(sys.argv[1])
