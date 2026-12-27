"""Writes the review or the notes with OpenCode, using an OpenRouter model.

Hermes receives the GitHub event and fetches the code; the route scripts hand the job to this file.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(os.environ.get("SKILLS_DIR", "/opt/data/skills"))
LOG = Path(os.environ.get("OPENCODE_LOG", "/opt/data/logs/opencode.log"))


def finish(event, task):
    """Last line of every route script: start the job and silence Hermes."""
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


def config(event, task):
    """Everything is denied except reading the PR, the skill and the notes, and what each task needs."""
    notes = Path(event["notes_dir"]).parent
    readable = [Path(event["diff_file"]).parent, SKILLS / task, notes]
    rules = [("*", "*", "deny"), ("glob", "*", "allow"), ("grep", "*", "allow")]  # the last match wins
    rules += [(action, f"{folder}/*", "allow") for folder in readable for action in ("external_directory", "read")]
    rules += [("edit", f"{notes}/*.md", "allow")] if task == "pr-notes" else [("subagent", "goldfish", "allow")]

    def permissions(rules):
        return [{"action": a, "resource": r, "effect": e} for a, r, e in rules]
    return {"update": "disable", "share": "disabled",
            # Without this, OpenCode silently sends the code to a free model when OpenRouter fails.
            "policies": [{"action": "provider.use", "resource": "*", "effect": "deny"},
                         {"action": "provider.use", "resource": "openrouter", "effect": "allow"}],
            "permissions": permissions(rules),
            "agents": {"goldfish": {"mode": "subagent", "description": "Tries to refute one finding, without context",
                                    "permissions": permissions([("subagent", "*", "deny")])}}}


def ask_opencode(event, task):
    # A throwaway home, outside the PR: its settings are never loaded and no session is kept.
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": os.environ["PATH"], "HOME": home, "OPENROUTER_API_KEY": os.environ["REVIEW_OPENROUTER_AUTH"],
               "OPENCODE_CONFIG_CONTENT": json.dumps(config(event, task)), "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
               "OPENCODE_DISABLE_CLAUDE_CODE": "1"}
        # The prompt goes through stdin: it is long and must not show up in the process list.
        return subprocess.run(["opencode", "run", "--standalone", "--title", task,
                               "--model", f"openrouter/{os.environ['REVIEW_MODEL']}"], input=prompt(event, task),
                              cwd=home, env=env, check=True, text=True, capture_output=True,
                              timeout=1800).stdout.strip()


def main(task):
    event = json.load(sys.stdin)
    repo, number = event["repository"]["full_name"], str(int(event["number"]))
    try:
        answer = ask_opencode(event, task)
        if task == "pr-review":
            # OpenCode also prints its progress: the review comes last.
            answer = answer[max(answer.rfind("## Hermes Review"), 0):]
            # This `gh` is gh_reviews_only.py: it rejects anything that does not start like a review.
            env = {**os.environ, "GH_TOKEN": os.environ.get("REPO_READ_AUTH", "")}
            subprocess.run(["gh", "pr", "comment", number, "--repo", repo, "--body", answer], env=env, check=True)
        print(f"{task} {repo}#{number}: done. {answer[:200]}", flush=True)
    except subprocess.CalledProcessError as e:
        sys.exit(f"{task} {repo}#{number}: {e.cmd[0]} failed: {(e.stderr or '')[-500:]} {(e.stdout or '')[-500:]}")


if __name__ == "__main__":
    main(sys.argv[1])
