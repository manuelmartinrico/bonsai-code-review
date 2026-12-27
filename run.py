#!/usr/bin/env python3
"""Starts (or restarts) the webhook receiver in the background, reachable only from this computer.

  reviews PRs:    http://127.0.0.1:8644/webhooks/pr
  updates notes:  http://127.0.0.1:8644/webhooks/notes

The notes are plain files: open the `obsidian` folder with the Obsidian app.
"""
import os
import secrets
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
# (key in .env, model). The first key found does the reviews; MODEL in .env overrides the model.
ENGINES = [("CLAUDE_CODE_OAUTH_TOKEN", "opus"), ("OPENROUTER_API_KEY", "anthropic/claude-opus-5.6")]


def read_env():
    ENV_FILE.touch(mode=0o600)
    ENV_FILE.chmod(0o600)
    lines = ENV_FILE.read_text().splitlines()
    env = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    if len(env.get("WEBHOOK_SECRET", "")) < 32:  # without it, anyone could send fake PRs
        env["WEBHOOK_SECRET"] = secrets.token_hex(32)
        ENV_FILE.write_text("\n".join([*lines, f"WEBHOOK_SECRET={env['WEBHOOK_SECRET']}"]) + "\n")
    return env


def podman(*args, check=True, **kwargs):
    return subprocess.run(["podman", *args], cwd=HERE, check=check, **kwargs)


def main():
    env = read_env()
    if not env.get("GH_TOKEN"):
        print("Warning: GH_TOKEN is missing from .env; Hermes will not be able to comment")
    key, model = next((e for e in ENGINES if env.get(e[0])), ("", ""))
    # Only these go into the container: nothing else in .env is its business, and the key of one engine only.
    passed = {"WEBHOOK_SECRET": env["WEBHOOK_SECRET"], "GH_TOKEN": env.get("GH_TOKEN", ""),
              "MODEL": env.get("MODEL") or model, **({key: env[key]} if key else {})}
    print(f"Reviews by: {key} ({passed['MODEL']})" if key else
          f"Nobody will review: add one of {', '.join(e[0] for e in ENGINES)} to .env")
    for folder in ("obsidian/notes", "obsidian.git"):
        (HERE / folder).mkdir(parents=True, exist_ok=True)
    if podman("network", "exists", "hermes", check=False).returncode:
        podman("network", "create", "hermes")
    podman("build", "-q", "--build-arg", f"PATCH_WEEK={time.strftime('%G-%V')}", "-t", "hermes-review", ".")
    # U: the folder with the fetched PRs belongs to the user that runs inside.
    mounts = ["hermes-repos:/opt/data/repos:U", "./scripts:/opt/data/scripts:ro,z",
              "./skills/pr-review:/opt/data/skills/pr-review:ro,z", "./skills/pr-notes:/opt/data/skills/pr-notes:ro,z",
              "./obsidian/notes:/opt/data/notes:z", "./obsidian.git:/opt/data/obsidian.git:z"]
    # init: reaps the review jobs, which outlive the script that starts them.
    podman("run", "-d", "--replace", "--restart", "always", "--name", "hermes", "--network", "hermes", "--init",
           "--security-opt", "no-new-privileges", "--memory", "3g",
           "--userns=keep-id",  # the notes and their history stay owned by you
           *(arg for name in passed for arg in ("-e", name)),  # name only: the value stays out of `ps`
           "-e", "HOME=/tmp", "-p", "127.0.0.1:8644:8644", *(arg for m in mounts for arg in ("-v", m)),
           "hermes-review", "python3", "/opt/data/scripts/receiver.py", env={**os.environ, **passed})


if __name__ == "__main__":
    main()
