#!/usr/bin/env python3
"""Simulates GitHub events and checks which ones the receiver accepts. Posts nothing. Run ./run.py first."""
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from pathlib import Path

from run import CONTAINERS, HERE, read_env

sys.path.insert(0, str(HERE / "scripts"))
import engine  # noqa: E402
import fetch_merged  # noqa: E402,F401  it imports the other scripts: a typo in any of them stops the checks here
from engine import claude, opencode, review_only  # noqa: E402
from fetch_pr import git  # noqa: E402
from receiver import PORT, script_for  # noqa: E402

ENV = read_env()
REPO = ENV.get("REPOS", "").split(",")[0].strip() or sys.exit("Add REPOS=owner/repo to .env and run ./run.py again")
SECRET = ENV["WEBHOOK_SECRET"]
PR = int(time.time())  # a PR that does not exist: it passes the filters, but there is nothing to fetch or comment on


def event(action, repo=REPO, merged=False, fork=False):
    return {"action": action, "number": PR, "repository": {"full_name": repo}, "pull_request": {
        "title": "Test PR", "merged": merged, "user": {"login": "x"}, "head": {"sha": "0" * 40, "repo": {"fork": fork}},
        "base": {"ref": "main", "sha": "0" * 40}, "html_url": f"https://github.com/{repo}/pull/{PR}"}}


def send(action, secret=SECRET, **details):
    """Returns the HTTP status and why the receiver did not start the job."""
    body = json.dumps(event(action, **details)).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/webhook", body, {
        "Content-Type": "application/json", "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": f"test-{secrets.token_hex(8)}",
        "X-Hub-Signature-256": "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.status, json.load(r).get("reason")
    except urllib.error.HTTPError as e:
        return e.code, json.load(e).get("reason")


def comment(body):
    """What our `gh` answers to a comment it must not post."""
    return subprocess.run([sys.executable, HERE / "scripts/gh_reviews_only.py", body], capture_output=True, text=True,
                          env={**os.environ, "GH_TOKEN": "fake-key"}).stderr.strip()


def shared_note():
    """A person and Hermes change the same line of a note: what the shared notes repo ends up with."""
    with tempfile.TemporaryDirectory() as tmp:
        notes, remote, person = Path(tmp, "notes"), f"{tmp}/remote.git", Path(tmp, "person")
        engine.NOTES, engine.HISTORY, os.environ["NOTES_REMOTE"] = notes, f"{tmp}/history.git", remote
        notes.mkdir()
        git("init", "-q", "--bare", "-b", "main", remote)
        (notes / "a.md").write_text("1\n2\n3\n")
        engine.save_notes("before")
        git("clone", "-q", remote, str(person))
        (person / "a.md").write_text("1\n2 person\n3\n")
        git("-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qam", "a person edits", cwd=person)
        git("push", "-q", cwd=person)
        (notes / "a.md").write_text("1\n2 Hermes\n3\n4 Hermes\n")
        engine.save_notes("after")
        return git("show", "main:a.md", cwd=remote).decode()


JOB = {"diff_file": "/repos/o__r/pr-1.diff", "notes_dir": "/notes/o__r"}
PASSED, FILTERED = (500, "script"), (200, "filter")  # "script": passed the filters, then failed to fetch the fake PR
CHECKS = [
    ("opened PR passes the filters", send("opened"), PASSED),
    ("PR closed without merge is ignored", send("closed"), FILTERED),
    ("unknown repo is ignored", send("opened", repo="other/repo"), FILTERED),
    ("PR from a fork is ignored", send("opened", fork=True), FILTERED),
    # 404 to an invalid signature, so it does not reveal that the route exists.
    ("fake signature is rejected", send("opened", secret="fake"), (404, None)),
    # Any broken script answers like PASSED. This git message proves the container fetched from GitHub.
    ("the container reaches the repo: only the fake PR is missing", f"couldn't find remote ref refs/pull/{PR}/head"
     in subprocess.run([CONTAINERS, "logs", "--tail", "20", "hermes"], capture_output=True, text=True).stderr, True),
    ("merged PR passes the filters", send("closed", merged=True), PASSED),
    ("opened PR starts a review", script_for("pull_request", event("opened"), {REPO}), "fetch_pr.py"),
    ("merged PR starts the notes", script_for("pull_request", event("closed", merged=True), {REPO}), "fetch_merged.py"),
    ("an internal notice is not posted", comment("Error"), "not a review, not posted: Error"),
    ("a key is not posted", comment("## Hermes Review\nfake-key"),
     "the comment contains GH_TOKEN, not posted"),
    ("a quoted header does not cut the review", review_only('progress\n## Hermes Review\nsee `"## Hermes Review"`'),
     '## Hermes Review\nsee `"## Hermes Review"`'),
    ("Claude Code writes only the notes of the PR's repo", [a for a in claude(JOB, "pr-notes")[0] if "Edit" in a],
     ["Read,Grep,Glob,Write,Edit", "Read,Grep,Glob,Edit(//notes/o__r/**/*.md),Edit(//notes/o__r/**/*.md)"]),
    ("OpenCode writes only the notes of the PR's repo",
     [r["resource"] for r in json.loads(opencode(JOB, "pr-notes")[1]["OPENCODE_CONFIG_CONTENT"])["permissions"]
      if r["action"] == "edit"], ["/notes/o__r/*.md"]),
    ("shared notes: a person's line wins, the rest of Hermes's change stays", shared_note(),
     "1\n2 person\n3\n4 Hermes\n"),
    ("the ping GitHub sends on setup is ignored", script_for("ping", {"zen": "x"}, {REPO}), None),
    ("PR from a deleted fork is ignored", script_for("pull_request", {
        "action": "opened", "repository": {"full_name": REPO}, "pull_request": {"head": {"repo": None}}}, {REPO}),
     None),
]
for name, got, expected in CHECKS:
    print("ok   " if got == expected else "FAIL ", name, "" if got == expected else f"{got} != {expected}")
sys.exit(any(got != expected for _, got, expected in CHECKS))
