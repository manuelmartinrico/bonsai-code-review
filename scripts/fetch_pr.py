"""Paso 3: baja el repo a la rama del PR. Hermes le pasa el aviso de GitHub por stdin.

Devuelve el aviso con `workdir` (código del PR), `diff_file` (cambios contra la base) y `notes_dir`
(notas de Obsidian de este repo).
"""
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("REPOS_DIR", "/opt/data/repos"))
NOTES = Path(os.environ.get("NOTES_DIR", "/opt/data/notas"))


def git(*args, cwd=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    if token := os.environ.get("REPO_READ_AUTH"):
        # Por entorno, para que el token no quede en .git/config ni en la lista de procesos.
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env |= {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True).stdout


def fetch(pr):
    repo, number = pr["repository"]["full_name"], int(pr["number"])
    base, base_sha = pr["pull_request"]["base"]["ref"], pr["pull_request"]["base"]["sha"]
    if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", repo):
        raise ValueError(f"repo inválido: {repo!r}")
    if not re.fullmatch(r"[0-9a-f]{40,64}", base_sha):
        raise ValueError(f"commit base inválido: {base_sha!r}")
    home = ROOT / repo.replace("/", "__")
    bare, work, diff = home / "git", home / f"pr-{number}", home / f"pr-{number}.diff"
    if not (bare / "HEAD").exists():
        git("init", "--bare", "-q", str(bare))
        # Un symlink en el PR podría apuntar a archivos fuera del repo.
        git("config", "core.symlinks", "false", cwd=bare)
    git("fetch", "-q", f"https://github.com/{repo}.git",
        f"+refs/heads/{base}:refs/base/{base}", f"+refs/pull/{number}/head:refs/pr/{number}", cwd=bare)
    # shortcut: dos pushes casi simultáneos al mismo PR comparten carpeta; agregar un lock si pasa.
    if work.exists():
        git("checkout", "-q", "--force", "--detach", f"refs/pr/{number}", cwd=work)
        git("clean", "-qfdx", cwd=work)
    else:
        git("worktree", "prune", cwd=bare)
        git("worktree", "add", "-q", "--detach", str(work), f"refs/pr/{number}", cwd=bare)
    # Contra el commit base y no la rama: después del merge la rama ya incluye el PR.
    diff.write_bytes(git("diff", f"{base_sha}...refs/pr/{number}", cwd=bare))
    return {**pr, "workdir": str(work), "diff_file": str(diff), "notes_dir": str(NOTES / home.name)}


if __name__ == "__main__":
    try:
        from claude_code import finish
        finish(fetch(json.load(sys.stdin)), "pr-review")
    except subprocess.CalledProcessError as e:
        sys.exit(f"git falló: {e.stderr.decode(errors='replace')[-180:]}")
