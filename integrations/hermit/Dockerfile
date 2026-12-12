ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE}

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/hermit
COPY --from=hermit pyproject.toml README-pypi.md LICENSE ./
COPY --from=hermit hermit ./hermit
COPY --from=hermit docs/_examples/first_training ./docs/_examples/first_training
RUN python -m pip install --no-cache-dir "pip>=25.1" \
    && python -m pip install --no-cache-dir -e . --group harness2

COPY offline.py prepare.py candidate_guard.py /opt/aethel/
COPY one_task /opt/aethel/one_task
WORKDIR /out
ENV HOME=/tmp GIT_AUTHOR_NAME=Aethel GIT_AUTHOR_EMAIL=aethel@localhost \
    GIT_COMMITTER_NAME=Aethel GIT_COMMITTER_EMAIL=aethel@localhost \
    PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
ENTRYPOINT ["python", "/opt/aethel/offline.py"]
