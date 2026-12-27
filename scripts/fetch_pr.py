"""Checks out the PR's last commit. The receiver passes the GitHub event through stdin.

Returns the event plus `workdir` (PR code), `diff_file` (changes against the base) and `notes_dir`
(Obsidian notes of this repo).
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("REPOS_DIR", "/opt/data/repos"))
NOTES = Path(os.environ.get("NOTES_DIR", "/opt/data/notes"))


def git(*args, cwd=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    if token := os.environ.get("GH_TOKEN"):
        # Through the environment, so the token stays out of .git/config and the process list.
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env |= {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True).stdout


def fetch(pr):
    repo, number = pr["repository"]["full_name"], int(pr["number"])
    base, base_sha = pr["pull_request"]["base"]["ref"], pr["pull_request"]["base"]["sha"]
    head_sha = pr["pull_request"]["head"]["sha"]
    if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", repo):
        raise ValueError(f"invalid repo: {repo!r}")
    for sha in (base_sha, head_sha):
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            raise ValueError(f"invalid commit: {sha!r}")
    home = ROOT / repo.replace("/", "__")
    # One folder per commit: a push during a review must not change the code under review.
    name = f"pr-{number}-{head_sha[:12]}"
    bare, work, diff = home / "git", home / name, home / f"{name}.diff"
    for old in home.glob("pr-*"):  # a month later no review needs them, and nothing else deletes them
        try:
            if old.stat().st_mtime < time.time() - 30 * 86400:
                shutil.rmtree(old) if old.is_dir() else old.unlink()
        except OSError:  # another event is deleting it at the same time
            pass
    if not (bare / "HEAD").exists():
        git("init", "--bare", "-q", str(bare))
        # A symlink in the PR could point to files outside the repo.
        git("config", "core.symlinks", "false", cwd=bare)
    git("fetch", "-q", f"https://github.com/{repo}.git",
        f"+refs/heads/{base}:refs/base/{base}", f"+refs/pull/{number}/head:refs/pr/{number}", cwd=bare)
    if not work.exists():
        git("worktree", "prune", cwd=bare)
        git("worktree", "add", "-q", "--detach", str(work), head_sha, cwd=bare)
    # Against the base commit, not the branch: after the merge the branch already includes the PR.
    diff.write_bytes(git("diff", f"{base_sha}...{head_sha}", cwd=bare))
    return {**pr, "workdir": str(work), "diff_file": str(diff), "notes_dir": str(NOTES / home.name)}


if __name__ == "__main__":
    try:
        from engine import finish
        finish(fetch(json.load(sys.stdin)), "pr-review")
    except subprocess.CalledProcessError as e:
        sys.exit(f"git failed: {e.stderr.decode(errors='replace')[-180:]}")
