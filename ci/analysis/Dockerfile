# LR6 static analysis images. Each target is a separate CI gate.
FROM python:3.12-slim AS tools
WORKDIR /src
RUN pip install --no-cache-dir \
    ruff==0.17.6 bandit==1.9.4 detect-secrets==1.5.0
COPY pyproject.toml ./
COPY app ./app
COPY ci ./ci
COPY scripts ./scripts
COPY deploy ./deploy

FROM tools AS ruff
RUN ruff check app --select E9,F63,F7,F82
RUN ruff check app

FROM tools AS bandit
RUN bandit -q -r app -lll

FROM tools AS secrets
COPY ci/analysis/check_secrets.py /check_secrets.py
RUN detect-secrets scan app ci scripts deploy --all-files > /tmp/secrets.json \
    && python /check_secrets.py /tmp/secrets.json
