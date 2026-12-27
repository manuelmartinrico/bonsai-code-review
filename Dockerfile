FROM docker.io/nousresearch/hermes-agent@sha256:0f6a4bb65f7dafe51fdcb42428fb58bdb6d529de59299f2ebf24cb6ec03e11c1
# Debian patches released after the official image.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
# Hermes posts with gh, which its image lacks; Debian's build is old and has CVE-2026-48501.
ADD https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_linux_amd64.tar.gz /tmp/gh.tar.gz
RUN echo "09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e  /tmp/gh.tar.gz" | sha256sum -c - \
  && tar -xzf /tmp/gh.tar.gz -C /usr/bin --strip-components=2 gh_2.108.0_linux_amd64/bin/gh && rm /tmp/gh.tar.gz
# OpenCode writes the reviews and the notes.
ADD https://github.com/anomalyco/opencode/releases/download/v2.6.7/opencode-linux-x64.tar.gz /tmp/opencode.tar.gz
RUN echo "528ca8f31e1260ac12e3a1898227637fec5254fd0286f0b56dbe740b8ba87217  /tmp/opencode.tar.gz" | sha256sum -c - \
  && tar -xzf /tmp/opencode.tar.gz -C /usr/local/bin opencode && rm /tmp/opencode.tar.gz && opencode --version
COPY --chmod=755 scripts/gh_reviews_only.py /usr/local/bin/gh
