FROM docker.io/library/python@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
# gh posts the comments; Debian's build is old and has CVE-2026-48501.
ADD https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_linux_amd64.tar.gz /tmp/gh.tar.gz
RUN echo "09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e  /tmp/gh.tar.gz" | sha256sum -c - \
  && tar -xzf /tmp/gh.tar.gz -C /usr/bin --strip-components=2 gh_2.108.0_linux_amd64/bin/gh && rm /tmp/gh.tar.gz
# Official Claude Code CLI: the only program allowed to use a Claude subscription.
ADD --chmod=755 https://storage.googleapis.com/claude-code-dist-86c565f3-f756-42ad-8dfa-d59b1c096819/claude-code-releases/2.1.352/linux-x64/claude /usr/local/bin/claude
RUN echo "8bc94a846d365351c589c3e249b3c15de0f4fa7b17e32b903ad137d9cfdfa2fa  /usr/local/bin/claude" | sha256sum -c - \
  && claude --version
# OpenCode writes the reviews and the notes when the key is from OpenRouter.
ADD https://github.com/anomalyco/opencode/releases/download/v2.6.7/opencode-linux-x64.tar.gz /tmp/opencode.tar.gz
RUN echo "528ca8f31e1260ac12e3a1898227637fec5254fd0286f0b56dbe740b8ba87217  /tmp/opencode.tar.gz" | sha256sum -c - \
  && tar -xzf /tmp/opencode.tar.gz -C /usr/local/bin opencode && rm /tmp/opencode.tar.gz && opencode --version
COPY --chmod=755 scripts/gh_reviews_only.py /usr/local/bin/gh
# The volume with the fetched PRs starts as a copy of this folder: whoever runs inside can write to it.
RUN mkdir -p /opt/data/repos && chmod 1777 /opt/data/repos
# git, and the Debian patches released after the official image. Last, and run.py changes PATCH_WEEK
# every week: otherwise the build cache would keep the patches of the first build forever.
ARG PATCH_WEEK
RUN export DEBIAN_FRONTEND=noninteractive && apt-get update && apt-get upgrade -y \
  && apt-get install -y --no-install-recommends git \
  && rm -rf /var/lib/apt/lists/*
