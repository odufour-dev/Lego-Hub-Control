FROM python:3.11-slim AS base

# Bleak dialogue en D-Bus avec le BlueZ de l'hôte : rien à installer côté système
RUN pip install --no-cache-dir --root-user-action=ignore bleak==3.1.0 aiohttp==3.14.5 segno==1.6.6

ENV PYTHONUNBUFFERED=1
WORKDIR /app

# Image de l'application (make build)
FROM base AS app
COPY lego_hub/ lego_hub/
COPY dashboard/ dashboard/
COPY car/ car/
COPY profils/ profils/
COPY tools/ tools/
CMD ["python", "-m", "tools.info"]

# Image de test (make test)
FROM base AS test
RUN pip install --no-cache-dir --root-user-action=ignore pytest==9.2.0
COPY lego_hub/ lego_hub/
COPY dashboard/ dashboard/
COPY car/ car/
COPY profils/ profils/
COPY tools/ tools/
COPY tests/ tests/
CMD ["python", "-m", "pytest", "-q", "tests", "--ignore=tests/pages"]

# Image de test des pages, avec un navigateur (make test-pages)
FROM base AS test-pages
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir --root-user-action=ignore pytest==9.2.0 pytest-xdist==3.9.0 playwright==1.66.1 \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*
COPY --from=test /app /app
CMD ["python", "-m", "pytest", "-q", "-n", "4", "tests/pages"]
