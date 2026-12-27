#!/usr/bin/env python3
"""Simulates GitHub events and checks which ones the receiver accepts. Posts nothing. Run ./run.py first."""
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

from run import CONTAINERS, HERE, read_env

sys.path.insert(0, str(HERE / "scripts"))
import fetch_merged  # noqa: E402,F401  it imports the other scripts: a typo in any of them stops the checks here
from engine import claude, opencode, review_only  # noqa: E402
from receiver import PORT, REPOS, script_for  # noqa: E402

REPO = min(REPOS)
SECRET = read_env()["WEBHOOK_SECRET"]
PR = int(time.time())  # a PR that does not exist: it passes the filters, but there is nothing to fetch or comment on


def send(action, route="pr", repo=REPO, secret=SECRET, merged=False, fork=False):
    """Returns the HTTP status and why the receiver did not start the job."""
    body = json.dumps({"action": action, "number": PR, "repository": {"full_name": repo}, "pull_request": {
        "title": "Test PR", "merged": merged, "user": {"login": "x"}, "head": {"sha": "0" * 40, "repo": {"fork": fork}},
        "base": {"ref": "main", "sha": "0" * 40}, "html_url": f"https://github.com/{repo}/pull/{PR}"}}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/webhooks/{route}", body, {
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


JOB = {"diff_file": "/repos/o__r/pr-1.diff", "notes_dir": "/notes/o__r"}
PASSED, FILTERED = (500, "script"), (200, "filter")  # "script": passed the filters, then failed to fetch the fake PR
CHECKS = [
    ("opened PR passes the filters", send("opened"), PASSED),
    ("closed PR is ignored", send("closed"), FILTERED),
    ("unknown repo is ignored", send("opened", repo="other/repo"), FILTERED),
    ("PR from a fork is ignored", send("opened", fork=True), FILTERED),
    # 404 to an invalid signature, so it does not reveal that the route exists.
    ("fake signature is rejected", send("opened", secret="fake"), (404, None)),
    # Any broken script answers like PASSED. This git message proves the container fetched from GitHub.
    ("the container reaches the repo: only the fake PR is missing", f"couldn't find remote ref refs/pull/{PR}/head"
     in subprocess.run([CONTAINERS, "logs", "--tail", "20", "hermes"], capture_output=True, text=True).stderr, True),
    ("notes: merged PR passes the filters", send("closed", "notes", merged=True), PASSED),
    ("notes: PR closed without merge is ignored", send("closed", "notes"), FILTERED),
    ("notes: opened PR is ignored", send("opened", "notes"), FILTERED),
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
    ("the ping GitHub sends on setup is ignored", script_for("pr", "ping", {"zen": "x"}), None),
    ("PR from a deleted fork is ignored", script_for("pr", "pull_request", {
        "action": "opened", "repository": {"full_name": REPO}, "pull_request": {"head": {"repo": None}}}), None),
]
for name, got, expected in CHECKS:
    print("ok   " if got == expected else "FAIL ", name, "" if got == expected else f"{got} != {expected}")
sys.exit(any(got != expected for _, got, expected in CHECKS))
