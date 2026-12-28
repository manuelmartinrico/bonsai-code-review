#!/bin/bash
# First boot of the server, as root. Bonsai runs in Docker, started by the `bonsai` user.
# Terraform fills in the repo and the branch. The deploy (update.sh) does the rest: secrets, build, start.
set -eux
until (exec 3<>/dev/tcp/github.com/443) 2>/dev/null; do sleep 2; done # the public address arrives a moment after boot
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y docker.io docker-buildx git
snap install aws-cli --classic
# The docker group is as good as root on this machine. It does nothing else, and the secrets are this user's anyway.
useradd --create-home --shell /bin/bash --groups docker bonsai
runuser -l bonsai -c 'git clone -q --branch ${branch} https://github.com/${repo}.git bonsai'
