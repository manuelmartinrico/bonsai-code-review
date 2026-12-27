#!/bin/bash
# Run on the server by the deploy, as the `hermes` user, after `git pull`: fresh secrets, restart, checks.
set -eu
cd "$(dirname "$0")/.."
# The secrets live in Parameter Store: not on GitHub, not in the Terraform state.
# Through a variable: run like this, the `aws` from snap fails when its output goes straight to a file.
secrets=$(aws ssm get-parameter --name /hermes/env --with-decryption --query Parameter.Value --output text)
(umask 077 && printf '%s\n' "$secrets" >.env.new)
# Without it run.py would invent a new one on every deploy, and GitHub's webhooks would stop matching.
grep -q '^WEBHOOK_SECRET=' .env.new || { echo "WEBHOOK_SECRET is missing from /hermes/env" >&2; exit 1; }
mv .env.new .env
./run.py
sleep 2
./test.py
