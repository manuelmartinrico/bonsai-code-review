#!/usr/bin/env python3
"""Se instala como `gh`. Hermes manda por aquí todo lo que "dice", incluso avisos internos y errores.

Al PR solo llega lo que empieza como un review y no contiene ninguna de nuestras llaves.
"""
import os
import sys

SECRETS = ("GH_TOKEN", "REPO_READ_AUTH", "REVIEW_CLAUDE_AUTH", "OPENCODE_ZEN_API_KEY", "OPENCODE_GO_API_KEY",
           "OPENROUTER_API_KEY", "WEBHOOK_SECRET")

body = sys.argv[-1]
if not body.startswith("## Review de Hermes"):
    sys.exit(f"no es un review, no se publica: {body[:300]}")
for name in SECRETS:
    if os.environ.get(name) and os.environ[name] in body:
        sys.exit(f"el comentario contiene {name}, no se publica")
os.execv("/usr/bin/gh", ["gh", *sys.argv[1:]])
