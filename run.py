#!/usr/bin/env python3
"""Starts (or restarts) Hermes in the background, reachable only from this computer.

  reviews PRs:    http://127.0.0.1:8644/webhooks/pr
  updates notes:  http://127.0.0.1:8644/webhooks/notes

The notes are plain files: open the `obsidian` folder with the Obsidian app.
"""
import os
import secrets
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
MODEL = "anthropic/claude-opus-5.6"  # any OpenRouter model; MODEL in .env overrides it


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
    for key, purpose in (("GH_TOKEN", "comment on PRs"), ("OPENROUTER_API_KEY", "review PRs")):
        if not env.get(key):
            print(f"Warning: {key} is missing from .env; Hermes will not be able to {purpose}")
    # Hermes hides known key names from scripts, so they get them under other names.
    extra = {"REPO_READ_AUTH": env.get("GH_TOKEN", ""), "REVIEW_OPENROUTER_AUTH": env.get("OPENROUTER_API_KEY", ""),
             "REVIEW_MODEL": env.get("MODEL") or MODEL}
    print(f"Reviews by: OpenCode with OpenRouter ({extra['REVIEW_MODEL']})")
    for folder in ("obsidian/notes", "obsidian.git"):
        (HERE / folder).mkdir(parents=True, exist_ok=True)
    if podman("network", "exists", "hermes", check=False).returncode:
        podman("network", "create", "hermes")
    podman("build", "-q", "-t", "hermes-review", ".")
    mounts = ["hermes-state:/opt/data", "./config.yaml:/opt/data/config.yaml:ro,z",
              "./scripts:/opt/data/scripts:ro,z",
              "./skills/pr-review:/opt/data/skills/pr-review:ro,z", "./skills/pr-notes:/opt/data/skills/pr-notes:ro,z",
              "./obsidian/notes:/opt/data/notes:z", "./obsidian.git:/opt/data/obsidian.git:z"]
    podman("run", "-d", "--replace", "--restart", "always", "--name", "hermes", "--network", "hermes",
           "--security-opt", "no-new-privileges", "--memory", "3g",
           # keep-id: the notes and their history stay owned by you.
           "--userns=keep-id:uid=10000,gid=10000", "--user", "root", "--env-file", ".env",
           *(arg for name in extra for arg in ("-e", name)),  # name only: the value stays out of `ps`
           "-p", "127.0.0.1:8644:8644", *(arg for m in mounts for arg in ("-v", m)),
           "hermes-review", "gateway", "run", env={**os.environ, **extra})


if __name__ == "__main__":
    main()
