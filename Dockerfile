FROM docker.io/nousresearch/hermes-agent@sha256:0f6a4bb65f7dafe51fdcb42428fb58bdb6d529de59299f2ebf24cb6ec03e11c1
# Parches de Debian posteriores a la imagen oficial.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
# Hermes publica con gh y su imagen no lo trae; el de Debian es viejo y tiene CVE-2026-48501.
ADD https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_linux_amd64.tar.gz /tmp/gh.tar.gz
RUN echo "09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e  /tmp/gh.tar.gz" | sha256sum -c - \
  && tar -xzf /tmp/gh.tar.gz -C /usr/bin --strip-components=2 gh_2.108.0_linux_amd64/bin/gh && rm /tmp/gh.tar.gz
# Programa oficial de Claude Code: el único que puede usar la suscripción de Claude.
RUN npm install -g --prefix /usr/local --allow-scripts=@anthropic-ai/claude-code @anthropic-ai/claude-code@2.1.352 && claude --version
COPY --chmod=755 scripts/gh_solo_reviews.py /usr/local/bin/gh
