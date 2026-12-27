# Hermes: reviews automáticos de PRs

Cuando alguien abre o actualiza un PR, Hermes baja el código, lo revisa y deja un comentario. Cuando el PR se
acepta, anota en Obsidian qué hace la aplicación, y usa esas notas en los siguientes reviews.

## Arrancar

Necesitas Podman y Python 3. Crea un archivo `.env` (nunca se sube a Git):

```
GH_TOKEN=...                  # token de GitHub solo para el repo a revisar: Contents lectura, Pull requests escritura
CLAUDE_CODE_OAUTH_TOKEN=...   # sale de `claude setup-token`; es para uso individual
```

En lugar de la cuenta de Claude puedes usar `OPENCODE_ZEN_API_KEY`, `OPENCODE_GO_API_KEY` u `OPENROUTER_API_KEY`.
`MODEL=...` cambia el modelo.

```
./run.py    # arranca o reinicia
./test.py   # comprueba que todo responda, sin publicar nada
```

El repo a revisar se pone en `config.yaml`, en las dos rutas, y en `test.py`. En GitHub necesita dos webhooks de tipo
`pull_request`, con el `WEBHOOK_SECRET` que `run.py` genera en `.env`: uno a `/webhooks/pr` y otro a `/webhooks/notas`.

## Qué hay aquí

| Archivo | Para qué |
|---|---|
| `config.yaml` | Qué avisos de GitHub se aceptan y qué puede hacer cada tarea |
| `skills/pr-review`, `skills/pr-notas` | Instrucciones del review y de las notas |
| `scripts/fetch_pr.py`, `scripts/fetch_merged.py` | Bajan el código y la conversación del PR |
| `scripts/claude_code.py` | Hace el trabajo con la cuenta de Claude Code |
| `scripts/gh_solo_reviews.py` | Solo deja publicar reviews, y nunca con una llave dentro |
| `plugins/notas` | Permiso para escribir notas cuando no se usa Claude Code |
| `Dockerfile`, `run.py`, `test.py` | Contenedor, arranque y comprobaciones |

Las notas quedan en `obsidian/`, que tampoco se sube: ábrela con la app de Obsidian.
