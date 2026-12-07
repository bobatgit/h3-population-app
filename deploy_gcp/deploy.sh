#!/usr/bin/env bash
# Build, push, deploy and smoke-test h3-population-app on Cloud Run.
#
# Normal deploys are automatic: a push to master triggers Cloud Build, which
# runs deploy_gcp/cloudbuild.yaml. Use this script to deploy by hand, from Cloud
# Shell or any machine that has docker and gcloud installed.
#
#   deploy_gcp/deploy.sh --issue 12
#   deploy_gcp/deploy.sh --rollback 528199e0a1b2
#
# It refuses to run on a dirty tree, tags the image with the git short SHA,
# deploys, then checks / and /api/stats on the public URL and prints the
# evidence line to paste into the issue when closing it.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

ISSUE_NUMBER=""
ROLLBACK_SHA=""

usage() {
  printf 'usage: %s [--issue N] [--rollback SHA]\n' "$0" >&2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --issue)    ISSUE_NUMBER="${2:-}"; shift 2 ;;
    --rollback) ROLLBACK_SHA="${2:-}"; shift 2 ;;
    -h|--help)  usage; exit 0 ;;
    *)          usage; exit 2 ;;
  esac
done

if [ -f "${SCRIPT_DIR}/deploy.config" ]; then
  # shellcheck disable=SC1091
  source "${SCRIPT_DIR}/deploy.config"
fi

PROJECT_ID="${GCP_PROJECT_ID:-}"
REGION="${GCP_REGION:-europe-west1}"
SERVICE_NAME="${SERVICE_NAME:-h3-population-app}"
ARTIFACT_REPO="${ARTIFACT_REPO:-cloud-run-source-deploy}"
DB_BUCKET="${DB_BUCKET:-}"
DB_OBJECT="${DB_OBJECT:-hex_population.db}"

fail() { printf 'error: %s\n' "$*" >&2; exit 1; }

[ -n "${PROJECT_ID}" ] || fail "GCP_PROJECT_ID is unset. Copy deploy_gcp/deploy.config.example to deploy_gcp/deploy.config."
command -v gcloud >/dev/null 2>&1 || fail "gcloud is not installed. Use Cloud Shell."
command -v curl >/dev/null 2>&1 || fail "curl is not installed."

IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPO}/${SERVICE_NAME}"

if [ -n "$(git -C "${REPO_ROOT}" status --porcelain)" ]; then
  fail "working tree is dirty. Commit before deploying."
fi

if [ -n "${ROLLBACK_SHA}" ]; then
  REVISION="${ROLLBACK_SHA}"
  echo "==> rollback to ${IMAGE}:${REVISION}"
else
  REVISION="$(git -C "${REPO_ROOT}" rev-parse --short=12 HEAD)"
  [ -n "${DB_BUCKET}" ] || fail "DB_BUCKET is unset. Set it in deploy_gcp/deploy.config."
  DB_URL="https://storage.googleapis.com/${DB_BUCKET}/${DB_OBJECT}"
  echo "==> image    ${IMAGE}:${REVISION}"
  echo "==> database ${DB_URL}"
fi

if [ -z "${ROLLBACK_SHA}" ]; then
  command -v docker >/dev/null 2>&1 || fail "docker is not installed. Use Cloud Shell, or install Docker Desktop."
  echo "==> build"
  gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
  docker build \
    -f "${SCRIPT_DIR}/Dockerfile" \
    --build-arg "DB_URL=${DB_URL}" \
    -t "${IMAGE}:${REVISION}" \
    -t "${IMAGE}:latest" \
    "${REPO_ROOT}"

  echo "==> push"
  docker push --all-tags "${IMAGE}"
fi

echo "==> deploy"
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE}:${REVISION}" \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --port 8080 \
  --timeout 300s \
  --min-instances 0 \
  --max-instances 1 \
  --memory 1Gi \
  --cpu 1 \
  --cpu-boost \
  --concurrency 80 \
  --quiet

URL="$(gcloud run services describe "${SERVICE_NAME}" \
  --project "${PROJECT_ID}" --region "${REGION}" \
  --format 'value(status.url)')"
[ -n "${URL}" ] || fail "could not read the service URL."
echo "==> url      ${URL}"

echo "==> smoke test"
ROOT_CODE=""
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do
  ROOT_CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "${URL}/" || true)"
  if [ "${ROOT_CODE}" = "200" ]; then
    break
  fi
  echo "    / returned ${ROOT_CODE:-no response} (attempt ${attempt}/12)"
  sleep 5
done
[ "${ROOT_CODE}" = "200" ] || fail "smoke test failed: / returned ${ROOT_CODE}."

STATS="$(curl -s --max-time 30 "${URL}/api/stats")"
TOTAL="$(printf '%s' "${STATS}" | tr -d ' \n' | sed -n 's/.*"total_hexagons":\([0-9][0-9]*\).*/\1/p')"
[ -n "${TOTAL}" ] || fail "smoke test failed: /api/stats did not return total_hexagons. Response: ${STATS}"
[ "${TOTAL}" -gt 0 ] || fail "smoke test failed: total_hexagons is 0."

EVIDENCE="Deployed ${URL} from ${REVISION}. GET / -> 200. /api/stats total_hexagons=${TOTAL}."

printf '\nDeploy verified.\n'
printf '  url            %s\n' "${URL}"
printf '  revision       %s\n' "${REVISION}"
printf '  GET /          200\n'
printf '  total_hexagons %s\n' "${TOTAL}"
printf '\n'
if [ -n "${ISSUE_NUMBER}" ]; then
  printf 'Close the issue with:\n  python tools/issues.py close %s --body "%s"\n' "${ISSUE_NUMBER}" "${EVIDENCE}"
else
  printf 'Close the issue with:\n  python tools/issues.py close <N> --body "%s"\n' "${EVIDENCE}"
fi
