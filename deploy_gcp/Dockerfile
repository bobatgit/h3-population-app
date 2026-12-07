FROM python:3.11-slim

WORKDIR /app

# Runtime dependencies first: this layer changes least often, so it stays cached.
COPY requirements.txt .
# gunicorn is required in production: the Flask dev server is single-threaded and
# serializes requests under concurrent load. gthread workers keep sending
# heartbeats during NDJSON streaming, so the arbiter will not kill them mid-stream.
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .
COPY static/ ./static/

# The population database (about 600 MB) is not in git. Fetch it at build time so
# the same Dockerfile works in Cloud Build and on a workstation.
#   docker build --build-arg DB_URL=... -f deploy_gcp/Dockerfile .
ARG DB_URL
RUN set -eu; \
    if [ -z "${DB_URL}" ]; then \
        printf 'ERROR: DB_URL build arg is required. See deploy_gcp/README.md.\n' >&2; \
        exit 1; \
    fi; \
    python -c "import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], 'hex_population.db')" "${DB_URL}"; \
    python -c "import sqlite3, sys; db = sqlite3.connect('hex_population.db'); rows = db.execute('SELECT COUNT(*) FROM hexagons').fetchone()[0]; print(f'hexagons: {rows:,}'); sys.exit(0 if rows else 1)"; \
    ls -lh hex_population.db

# Cloud Run injects PORT; 8080 matches the deploy flags.
ENV PORT=8080
EXPOSE 8080

# 2 workers x 4 threads = 8 concurrent request slots.
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--worker-class", "gthread", "--workers", "2", "--threads", "4", "--timeout", "300", "server:app"]
