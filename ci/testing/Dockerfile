FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt \
    && python -m pip check

COPY --chown=65534:65534 alembic.ini pytest.ini ./
COPY --chown=65534:65534 app ./app
COPY --chown=65534:65534 migrations ./migrations
COPY --chown=65534:65534 tests ./tests

USER 65534:65534
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=/tmp/pytest.xml"]
