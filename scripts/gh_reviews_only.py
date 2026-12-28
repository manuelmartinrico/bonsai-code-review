#!/usr/bin/env python3
"""Installed as `gh`. Everything meant for a PR goes through here.

Only text that starts like a review and contains none of our keys reaches the PR.
"""
import os
import sys

SECRETS = ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "OPENROUTER_API_KEY", "WEBHOOK_SECRET")

body = sys.argv[-1]
if not body.startswith("## Bonsai Review"):
    sys.exit(f"not a review, not posted: {body[:300]}")
for name in SECRETS:
    if os.environ.get(name) and os.environ[name] in body:
        sys.exit(f"the comment contains {name}, not posted")
os.execv("/usr/bin/gh", ["gh", *sys.argv[1:]])
