#!/usr/bin/env python3
"""Arranca (o reinicia) Hermes en segundo plano, solo accesible desde esta computadora.

  revisa PRs:       http://127.0.0.1:8644/webhooks/pr
  actualiza notas:  http://127.0.0.1:8644/webhooks/notas

Las notas son archivos: abre la carpeta `obsidian` con la app de Obsidian.
"""
import os
import secrets
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
# (llave en .env, proveedor de Hermes, modelo). Gana la primera que haya; MODEL en .env cambia el modelo.
ENGINES = [("CLAUDE_CODE_OAUTH_TOKEN", "", "opus"),
           ("OPENCODE_ZEN_API_KEY", "opencode-zen", "claude-opus-5-6"),
           ("OPENCODE_GO_API_KEY", "opencode-go", "glm-5.4"),
           ("OPENROUTER_API_KEY", "openrouter", "anthropic/claude-opus-5.6")]


def read_env():
    ENV_FILE.touch(mode=0o600)
    ENV_FILE.chmod(0o600)
    lines = ENV_FILE.read_text().splitlines()
    env = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    if len(env.get("WEBHOOK_SECRET", "")) < 32:  # sin él, cualquiera podría mandar PRs falsos
        env["WEBHOOK_SECRET"] = secrets.token_hex(32)
        ENV_FILE.write_text("\n".join([*lines, f"WEBHOOK_SECRET={env['WEBHOOK_SECRET']}"]) + "\n")
    return env


def settings(env):
    """Variables del contenedor que dependen de con quién se hace el review."""
    key, provider, model = next((e for e in ENGINES if env.get(e[0])), ("", "", ""))
    model = env.get("MODEL") or model
    print(f"Reviews con: {key} ({model})" if key else
          f"Nadie hará reviews: agrega a .env una de {', '.join(e[0] for e in ENGINES)}")
    claude = key == "CLAUDE_CODE_OAUTH_TOKEN"
    return {"MODEL_PROVIDER": provider or "openrouter", "MODEL_NAME": "" if claude else model,
            "CLAUDE_MODEL": model if claude else "",
            # Hermes no debe usar la cuenta de Claude: solo la recibe `claude`, con otro nombre.
            "CLAUDE_CODE_OAUTH_TOKEN": "", "REVIEW_CLAUDE_AUTH": env.get("CLAUDE_CODE_OAUTH_TOKEN", ""),
            # Hermes nunca pasa GH_TOKEN a los scripts; ellos lo reciben con otro nombre.
            "REPO_READ_AUTH": env.get("GH_TOKEN", ""),
            # Las herramientas de archivos de Hermes no pueden escribir nada: ver plugins/notas.
            "HERMES_WRITE_SAFE_ROOT": "/opt/data/solo-lectura"}


def podman(*args, check=True, **kwargs):
    return subprocess.run(["podman", *args], cwd=HERE, check=check, **kwargs)


def main():
    env = read_env()
    if not env.get("GH_TOKEN"):
        print("Aviso: falta GH_TOKEN en .env; Hermes no podrá comentar")
    extra = settings(env)
    for folder in ("obsidian/notas", "obsidian.git"):
        (HERE / folder).mkdir(parents=True, exist_ok=True)
    if podman("network", "exists", "hermes", check=False).returncode:
        podman("network", "create", "hermes")
    podman("build", "-q", "-t", "hermes-review", ".")
    mounts = ["hermes-datos:/opt/data", "./config.yaml:/opt/data/config.yaml:ro,z",
              "./scripts:/opt/data/scripts:ro,z", "./plugins/notas:/opt/data/plugins/notas:ro,z",
              "./skills/pr-review:/opt/data/skills/pr-review:ro,z", "./skills/pr-notas:/opt/data/skills/pr-notas:ro,z",
              "./obsidian/notas:/opt/data/notas:z", "./obsidian.git:/opt/data/obsidian.git:z"]
    podman("run", "-d", "--replace", "--restart", "always", "--name", "hermes", "--network", "hermes",
           "--security-opt", "no-new-privileges", "--memory", "3g",
           # keep-id: las notas y su historial quedan a tu nombre.
           "--userns=keep-id:uid=10000,gid=10000", "--user", "root", "--env-file", ".env",
           *(arg for name in extra for arg in ("-e", name)),  # solo el nombre: el valor no se ve en `ps`
           "-p", "127.0.0.1:8644:8644", *(arg for m in mounts for arg in ("-v", m)),
           "hermes-review", "gateway", "run", env={**os.environ, **extra})


if __name__ == "__main__":
    main()
