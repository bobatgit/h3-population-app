FROM python:3.11-slim

WORKDIR /app

# Install dependencies first (layer cache — changes less often than app code)
COPY requirements.txt .
# gunicorn is required for production: Flask's built-in server is single-threaded
# and serializes requests under concurrent load (5-10 users).
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY server.py .
COPY static/ ./static/

# Copy database (read-only, baked into image)
# NOTE: hex_population.db is ~400-600MB. Build time is dominated by this COPY.
# The image is intentionally large — GCP does not penalize for image size.
COPY hex_population.db .

# Cloud Run expects PORT env var; default 8080
ENV PORT=8080
EXPOSE 8080

# gunicorn with 4 workers handles concurrent requests correctly.
# Flask's dev server (python server.py) must NOT be used in production.
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "4", "--timeout", "60", "server:app"]
