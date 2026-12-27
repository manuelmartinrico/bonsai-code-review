#!/usr/bin/env python3
"""Simula avisos de GitHub y comprueba cuáles acepta Hermes. No publica nada. Requiere ./run.py antes."""
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

from run import HERE, read_env

REPO = "manuelmartinrico/hermes-prueba"
SECRET = read_env()["WEBHOOK_SECRET"]
PR = int(time.time())  # un PR que no existe: pasa los filtros, pero no hay nada que bajar ni comentar


def send(action, route="pr", repo=REPO, secret=SECRET, merged=False, fork=False):
    """Devuelve el código HTTP y por qué Hermes ignoró el aviso."""
    body = json.dumps({"action": action, "number": PR, "repository": {"full_name": repo}, "pull_request": {
        "title": "PR de prueba", "merged": merged, "user": {"login": "x"}, "head": {"repo": {"fork": fork}},
        "base": {"ref": "main", "sha": "0" * 40}, "html_url": f"https://github.com/{repo}/pull/{PR}"}}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:8644/webhooks/{route}", body, {
        "Content-Type": "application/json", "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": f"test-{secrets.token_hex(8)}",
        "X-Hub-Signature-256": "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.status, json.load(r).get("reason")
    except urllib.error.HTTPError as e:
        return e.code, None


def comment(body):
    """Lo que contesta nuestro `gh` ante un comentario que no debe publicar."""
    return subprocess.run([sys.executable, HERE / "scripts/gh_solo_reviews.py", body], capture_output=True, text=True,
                          env={**os.environ, "GH_TOKEN": "llave-falsa"}).stderr.strip()


PASSED, FILTERED = (200, "script"), (200, "filter")  # "script": pasó los filtros y falló al bajar el PR falso
CHECKS = [
    ("PR abierto pasa los filtros", send("opened"), PASSED),
    ("PR cerrado se ignora", send("closed"), FILTERED),
    ("repo no configurado se ignora", send("opened", repo="otro/repo"), FILTERED),
    ("PR desde un fork se ignora", send("opened", fork=True), FILTERED),
    # Hermes contesta 404 a una firma inválida, para no revelar que la ruta existe.
    ("firma falsa se rechaza", send("opened", secret="falso"), (404, None)),
    ("notas: PR aceptado pasa los filtros", send("closed", "notas", merged=True), PASSED),
    ("notas: PR cerrado sin merge se ignora", send("closed", "notas"), FILTERED),
    ("notas: PR abierto se ignora", send("opened", "notas"), FILTERED),
    ("un aviso interno no se publica", comment("Error"), "no es un review, no se publica: Error"),
    ("una llave no se publica", comment("## Review de Hermes\nllave-falsa"),
     "el comentario contiene GH_TOKEN, no se publica"),
]
for name, got, expected in CHECKS:
    print("ok   " if got == expected else "FALLA", name, "" if got == expected else f"{got} != {expected}")
sys.exit(any(got != expected for _, got, expected in CHECKS))
