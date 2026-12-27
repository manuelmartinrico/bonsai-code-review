#!/usr/bin/env python3
"""Simulates GitHub events and checks which ones Hermes accepts. Posts nothing. Run ./run.py first."""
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

from run import HERE, read_env

REPO = "manuelmartinrico/hermes-prueba"
SECRET = read_env()["WEBHOOK_SECRET"]
PR = int(time.time())  # a PR that does not exist: it passes the filters, but there is nothing to fetch or comment on


def send(action, route="pr", repo=REPO, secret=SECRET, merged=False, fork=False):
    """Returns the HTTP status and why Hermes ignored the event."""
    body = json.dumps({"action": action, "number": PR, "repository": {"full_name": repo}, "pull_request": {
        "title": "Test PR", "merged": merged, "user": {"login": "x"}, "head": {"repo": {"fork": fork}},
        "base": {"ref": "main", "sha": "0" * 40}, "html_url": f"https://github.com/{repo}/pull/{PR}"}}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:8644/webhooks/{route}", body, {
        "Content-Type": "application/json", "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": f"test-{secrets.token_hex(8)}",
        "X-Hub-Signature-256": "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.status, json.load(r).get("reason")
    except urllib.error.HTTPError as e:
        return e.code, None


def comment(body):
    """What our `gh` answers to a comment it must not post."""
    return subprocess.run([sys.executable, HERE / "scripts/gh_reviews_only.py", body], capture_output=True, text=True,
                          env={**os.environ, "GH_TOKEN": "fake-key"}).stderr.strip()


PASSED, FILTERED = (200, "script"), (200, "filter")  # "script": passed the filters, then failed to fetch the fake PR
CHECKS = [
    ("opened PR passes the filters", send("opened"), PASSED),
    ("closed PR is ignored", send("closed"), FILTERED),
    ("unknown repo is ignored", send("opened", repo="other/repo"), FILTERED),
    ("PR from a fork is ignored", send("opened", fork=True), FILTERED),
    # Hermes answers 404 to an invalid signature, so it does not reveal that the route exists.
    ("fake signature is rejected", send("opened", secret="fake"), (404, None)),
    ("notes: merged PR passes the filters", send("closed", "notes", merged=True), PASSED),
    ("notes: PR closed without merge is ignored", send("closed", "notes"), FILTERED),
    ("notes: opened PR is ignored", send("opened", "notes"), FILTERED),
    ("an internal notice is not posted", comment("Error"), "not a review, not posted: Error"),
    ("a key is not posted", comment("## Hermes Review\nfake-key"),
     "the comment contains GH_TOKEN, not posted"),
]
for name, got, expected in CHECKS:
    print("ok   " if got == expected else "FAIL ", name, "" if got == expected else f"{got} != {expected}")
sys.exit(any(got != expected for _, got, expected in CHECKS))
