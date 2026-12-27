#!/usr/bin/env python3
"""Starts (or restarts) the webhook receiver in the background: http://127.0.0.1:8644/webhook

It is reachable only from this computer, unless .env says BIND=0.0.0.0 (a server behind a firewall).

The notes are plain files: open the `obsidian` folder with the Obsidian app.
"""
import os
import secrets
import shutil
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


CONTAINERS = "docker" if shutil.which("docker") else "podman"


def container(*args, check=True, **kwargs):
    return subprocess.run([CONTAINERS, *args], cwd=HERE, check=check, **kwargs)


def as_you():
    """The option that makes the notes and their history, written inside, belong to you outside."""
    if CONTAINERS == "podman":
        return ["--userns=keep-id"]
    if "rootless" in container("info", "-f", "{{.SecurityOptions}}", capture_output=True, text=True).stdout:
        return []  # in rootless Docker, root inside the container already is you outside
    return ["--user", f"{os.getuid()}:{os.getgid()}"]


def main():
    env = read_env()
    if not env.get("GH_TOKEN"):
        print("Warning: GH_TOKEN is missing from .env; Hermes will not be able to comment")
    if not env.get("REPOS"):
        print("Warning: REPOS is missing from .env; no repo will be reviewed. Example: REPOS=owner/repo,owner/other")
    key, model = next((e for e in ENGINES if env.get(e[0])), ("", ""))
    # Only these go into the container: nothing else in .env is its business, and the key of one engine only.
    passed = {"WEBHOOK_SECRET": env["WEBHOOK_SECRET"], "GH_TOKEN": env.get("GH_TOKEN", ""),
              "REPOS": env.get("REPOS", ""), "NOTES_REMOTE": env.get("NOTES_REMOTE", ""),
              "MODEL": env.get("MODEL") or model, **({key: env[key]} if key else {})}
    print(f"Reviews by: {key} ({passed['MODEL']})" if key else
          f"Nobody will review: add one of {', '.join(e[0] for e in ENGINES)} to .env")
    for folder in ("obsidian/notes", "obsidian.git"):
        (HERE / folder).mkdir(parents=True, exist_ok=True)
    if container("network", "inspect", "hermes", check=False, capture_output=True).returncode:
        container("network", "create", "hermes")
    container("build", "-q", "--build-arg", f"PATCH_WEEK={time.strftime('%G-%V')}", "-t", "hermes-review", ".")
    mounts = ["hermes-repos:/opt/data/repos", f"{HERE}/scripts:/opt/data/scripts:ro,z",
              f"{HERE}/skills/pr-review:/opt/data/skills/pr-review:ro,z",
              f"{HERE}/skills/pr-notes:/opt/data/skills/pr-notes:ro,z",
              f"{HERE}/obsidian/notes:/opt/data/notes:z", f"{HERE}/obsidian.git:/opt/data/obsidian.git:z"]
    container("rm", "-f", "hermes", check=False, capture_output=True)  # the one from the last run, if any
    # init: reaps the review jobs, which outlive the script that starts them.
    container("run", "-d", "--restart", "always", "--name", "hermes", "--network", "hermes", "--init",
              "--security-opt", "no-new-privileges", "--memory", "3g", *as_you(),
              *(arg for name in passed for arg in ("-e", name)),  # name only: the value stays out of `ps`
              "-e", "HOME=/tmp", "-p", f"{env.get('BIND') or '127.0.0.1'}:8644:8644",
              *(arg for m in mounts for arg in ("-v", m)),
              "hermes-review", "python3", "/opt/data/scripts/receiver.py", env={**os.environ, **passed})


if __name__ == "__main__":
    main()
