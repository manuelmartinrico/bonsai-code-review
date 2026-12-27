"""Receives the GitHub webhooks and runs the script of each route.

  /webhooks/pr     opened or updated PR -> fetch_pr.py, which starts the review
  /webhooks/notes  merged PR            -> fetch_merged.py, which starts the notes
"""
import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPOS = {"manuelmartinrico/hermes-prueba"}  # reviewed repos
PORT = 8644
# The body is read before the signature can be checked, so its size is what a stranger can make us hold.
BIGGEST_EVENT = 1024 * 1024  # a PR event is tens of KB
ONE_FETCH = threading.Lock()  # two fetches at once would write to the same repo folder


def script_for(route, kind, event):
    """The script that handles this event, or None when the event is not for us."""
    try:
        pr = event["pull_request"]
        if kind != "pull_request" or event["repository"]["full_name"] not in REPOS:
            return None
        if route == "pr" and event["action"] in ("opened", "reopened", "synchronize"):
            # Forks come from people without repo access: they must not spend tokens or send code.
            # A deleted fork arrives as `null`, so only an explicit `false` passes.
            return "fetch_pr.py" if pr["head"]["repo"]["fork"] is False else None
        if route == "notes" and event["action"] == "closed" and pr["merged"] is True:
            return "fetch_merged.py"
    except (KeyError, TypeError):  # another kind of event, such as the `ping` GitHub sends on setup
        pass
    return None


class Webhook(BaseHTTPRequestHandler):
    timeout = 10  # a client that connects and sends nothing must not keep a thread forever

    def reply(self, status, reason=None):
        body = json.dumps({"reason": reason}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        route = self.path.removeprefix("/webhooks/")
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > BIGGEST_EVENT:
            self.close_connection = True  # the body stays unread
            return self.reply(404)
        body = self.rfile.read(int(length))
        signature = "sha256=" + hmac.new(os.environ["WEBHOOK_SECRET"].encode(), body, hashlib.sha256).hexdigest()
        # 404 and not 401: an invalid signature must not reveal that the route exists.
        if route not in ("pr", "notes") or not hmac.compare_digest(
                signature.encode(), self.headers.get("X-Hub-Signature-256", "").encode()):
            return self.reply(404)
        try:
            script = script_for(route, self.headers.get("X-GitHub-Event"), json.loads(body))
        except ValueError:  # GitHub can also send forms; the webhook must be set to application/json
            return self.reply(400, "not json")
        if not script:
            return self.reply(200, "filter")
        try:
            with ONE_FETCH:
                # Not captured: what the script and the job it starts print goes to the container log.
                subprocess.run([sys.executable, Path(__file__).with_name(script)], input=body, check=True, timeout=300)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return self.reply(500, "script")  # GitHub shows it as a failed delivery, which can be sent again
        self.reply(202)


if __name__ == "__main__":
    if len(os.environ.get("WEBHOOK_SECRET", "")) < 32:  # without it, anyone could send fake PRs
        sys.exit("WEBHOOK_SECRET is missing or too short")
    ThreadingHTTPServer(("0.0.0.0", PORT), Webhook).serve_forever()
