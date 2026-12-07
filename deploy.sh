#!/usr/bin/env bash
# Deploy h3-population-app to Google Cloud Run
# Usage: ./deploy.sh [PROJECT_ID] [REGION]
# Defaults are loaded from deploy.config if present
set -euo pipefail

# Load deployment preferences (non-secret config)
if [ -f "$(dirname "$0")/deploy.config" ]; then
  source "$(dirname "$0")/deploy.config"
fi

PROJECT_ID="${1:-${GOOGLE_CLOUD_PROJECT:-${GCP_PROJECT_ID:-}}}"
REGION="${2:-${GCP_REGION:-us-central1}}"
SERVICE_NAME="h3-population-app"
REPO="cloud-run-source-deploy"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE_NAME}"

if [ -z "$PROJECT_ID" ]; then
  echo "Usage: ./deploy.sh PROJECT_ID [REGION]"
  echo "  or set GOOGLE_CLOUD_PROJECT environment variable"
  echo "  or copy deploy.config.example to deploy.config and fill it in"
  exit 1
fi

echo "==> Configuring Docker auth for Artifact Registry..."
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet

echo "==> Building image: ${IMAGE}..."
docker build -t "${IMAGE}" .

echo "==> Pushing image..."
docker push "${IMAGE}"

echo "==> Deploying to Cloud Run (${SERVICE_NAME} in ${REGION})..."
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE}" \
  --platform managed \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --allow-unauthenticated \
  --port 8080 \
  --timeout 300s \
  --min-instances 0 \
  --max-instances 1 \
  --memory 1Gi \
  --cpu 1

echo ""
echo "==> Deploy complete."
gcloud run services describe "${SERVICE_NAME}" \
  --platform managed \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --format "value(status.url)"
