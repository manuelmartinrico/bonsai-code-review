"""Hace el review o las notas con Claude Code en lugar del modelo de Hermes.

La suscripción de Claude solo se puede usar con el programa oficial `claude`, no desde Hermes. Así que
cuando hay token de Claude, los scripts de la ruta le pasan el trabajo a este archivo y Hermes ya no
llama a ningún modelo.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

SKILLS = Path(os.environ.get("SKILLS_DIR", "/opt/data/skills"))
LOG = Path(os.environ.get("CLAUDE_LOG", "/opt/data/logs/claude-code.log"))
READ = ["Read", "Grep", "Glob"]
TOOLS = {"pr-review": [*READ, "Agent"], "pr-notas": [*READ, "Write", "Edit"]}


def finish(event, task):
    """Última línea de cada script de ruta: con token de Claude, lanza `claude` y calla a Hermes."""
    if not os.environ.get("REVIEW_CLAUDE_AUTH"):
        print(json.dumps(event))
        return
    # Aparte y en segundo plano: un review tarda minutos y GitHub espera la respuesta 10 segundos.
    with LOG.open("a") as log:
        job = subprocess.Popen([sys.executable, __file__, task], stdin=subprocess.PIPE, stdout=log, stderr=log,
                               start_new_session=True)
        job.stdin.write(json.dumps(event).encode())
        job.stdin.close()
    print("[SILENT]")


def prompt(event, task):
    pr = event["pull_request"]
    lines = [f"PR #{event['number']} de {event['repository']['full_name']}: {pr['title']}",
             f"Enlace: {pr['html_url']}", f"Código del PR: {event['workdir']}", f"Cambios: {event['diff_file']}",
             f"Notas: {event['notes_dir']}"]
    if "conversation_file" in event:
        lines.append(f"Conversación: {event['conversation_file']}")
    else:
        lines.append(f"Descripción, escrita por el autor:\n{pr.get('body') or '(vacía)'}")
    folder = SKILLS / task
    return f"{(folder / 'SKILL.md').read_text(encoding='utf-8')}\n\nLas referencias están en {folder}.\n\n" + "\n".join(lines)


def ask_claude(event, task):
    notes = Path(event["notes_dir"]).parent
    # Los permisos de Edit también valen para Write; la doble diagonal es una ruta absoluta.
    allowed = [f"Edit(/{notes}/**/*.md)" if t in ("Write", "Edit") else t for t in TOOLS[task]]
    empty = LOG.parent / "claude-vacio"  # se arranca fuera del PR, para no cargar su configuración
    empty.mkdir(exist_ok=True)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
    env["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["REVIEW_CLAUDE_AUTH"]
    cmd = ["claude", "-p", "--restricted", "--strict-mcp-config",
           "--model", os.environ.get("CLAUDE_MODEL") or "opus", "--permission-mode", "dontAsk",
           "--no-session-persistence", "--tools", ",".join(TOOLS[task]),
           "--allowedTools", ",".join(allowed),
           "--add-dir", str(Path(event["diff_file"]).parent), str(SKILLS / task), str(notes)]
    # El prompt va por stdin: es largo y no debe verse en la lista de procesos.
    return subprocess.run(cmd, input=prompt(event, task), cwd=empty, env=env, check=True, text=True,
                          capture_output=True, timeout=1800).stdout.strip()


def main(task):
    event = json.load(sys.stdin)
    repo, number = event["repository"]["full_name"], str(int(event["number"]))
    try:
        answer = ask_claude(event, task)
        if task == "pr-review":
            # Si esperó a los subagentes, `claude` imprime también sus avisos: el review es lo último.
            answer = answer[max(answer.rfind("## Review de Hermes"), 0):]
            # Este `gh` es gh_solo_reviews.py: rechaza lo que no empiece como un review.
            env = {**os.environ, "GH_TOKEN": os.environ.get("REPO_READ_AUTH", "")}
            subprocess.run(["gh", "pr", "comment", number, "--repo", repo, "--body", answer], env=env, check=True)
        print(f"{task} {repo}#{number}: listo. {answer[:200]}", flush=True)
    except subprocess.CalledProcessError as e:
        sys.exit(f"{task} {repo}#{number}: falló {e.cmd[0]}: {(e.stderr or '')[-500:]} {(e.stdout or '')[-500:]}")


if __name__ == "__main__":
    main(sys.argv[1])
