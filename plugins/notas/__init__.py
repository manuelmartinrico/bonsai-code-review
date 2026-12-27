"""Permiso de escritura en las notas, separado del de leer archivos.

El toolset `file` de Hermes lee y escribe a la vez, así que se lo dejamos sin dónde escribir
(HERMES_WRITE_SAFE_ROOT en run.py) y solo la ruta `notas` recibe esta herramienta.
Con la cuenta de Claude no se usa: ahí lo limita scripts/claude_code.py.
"""
import json
import os
from pathlib import Path

NOTES = Path(os.environ.get("NOTES_DIR", "/opt/data/notas")).resolve()


def write_note(args, **_):
    path = (NOTES / args["ruta"]).resolve()
    if path.suffix != ".md" or not path.is_relative_to(NOTES):
        return json.dumps({"error": f"solo se escriben archivos .md dentro de {NOTES}"})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(args["texto"], encoding="utf-8")
    return json.dumps({"escrita": str(path)})


def register(ctx):
    text = {"type": "string"}
    # Sin default_platforms, Hermes se la da a todas las rutas aunque no la pidan.
    ctx.register_tool(name="escribir_nota", toolset="notas", handler=write_note, default_platforms=("cli",), schema={
        "name": "escribir_nota",
        "description": "Crea o reemplaza completa una nota .md. `ruta`: ruta completa de la nota.",
        "parameters": {"type": "object", "properties": {"ruta": text, "texto": text}, "required": ["ruta", "texto"]}})
