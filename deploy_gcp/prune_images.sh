#!/usr/bin/env bash
#
# Prune old images from the Artifact Registry repository that serves the app.
#
# Runs as the first step of the Cloud Build pipeline. It keeps the newest
# KEEP_VERSIONS distinct images, and always keeps the image the live Cloud Run
# revision is using, however old that is. Everything else is deleted, tags first.
#
# The default of three is deliberate: the prune runs before the build that adds
# the new image, so three kept plus one built leaves four at rest, which is the
# live image plus three rollback steps.
#
# Two guards matter:
#   * If the serving digest cannot be resolved, nothing is deleted. A cleanup
#     job that does not know what is live must not act.
#   * Failures are warnings, not errors. The step is housekeeping and carries
#     allowFailure in cloudbuild.yaml, so a broken cleanup never reddens a build.
#
# Environment:
#   REGION          default europe-west1
#   SERVICE         default h3-population-app
#   REPO_NAME       default cloud-run-source-deploy
#   PROJECT_ID      default hexamap-explorer
#   KEEP_VERSIONS   default 3, which leaves four at rest once the build adds one
#   DRY_RUN         1 to report and delete nothing
#   SERVING_DIGEST  override the live digest, for tests against a scratch repo
#
# See issue #11.

set -uo pipefail

REGION="${REGION:-europe-west1}"
SERVICE="${SERVICE:-h3-population-app}"
REPO_NAME="${REPO_NAME:-cloud-run-source-deploy}"
PROJECT_ID="${PROJECT_ID:-hexamap-explorer}"
KEEP_VERSIONS="${KEEP_VERSIONS:-3}"
DRY_RUN="${DRY_RUN:-0}"
SERVING_DIGEST="${SERVING_DIGEST:-}"

IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/${SERVICE}"

log() { printf '%s\n' "$*"; }

if [[ "$DRY_RUN" == "1" ]]; then
  log "prune: DRY RUN, nothing will be deleted"
fi
log "prune: repository ${IMAGE}, keeping ${KEEP_VERSIONS} images"

resolve_serving_digest() {
  [[ -n "$SERVING_DIGEST" ]] && return 0

  local ref
  ref=$(gcloud run services describe "$SERVICE" --region="$REGION" \
    --format='value(spec.template.spec.containers[0].image)' 2>/dev/null)

  if [[ -z "$ref" ]]; then
    log "prune: cannot read the image of the live ${SERVICE} revision"
    return 1
  fi

  if [[ "$ref" == *"@sha256:"* ]]; then
    SERVING_DIGEST="${ref##*@}"
  else
    SERVING_DIGEST=$(gcloud artifacts docker images describe "$ref" \
      --format='value(image_summary.digest)' 2>/dev/null)
  fi

  if [[ -z "$SERVING_DIGEST" ]]; then
    log "prune: cannot resolve a digest for the live image ${ref}"
    return 1
  fi
  return 0
}

if ! resolve_serving_digest; then
  log "prune: refusing to delete anything without knowing the live image"
  exit 0
fi
log "prune: live digest ${SERVING_DIGEST}"

# One row per distinct image, newest first. A digest tagged twice, as every
# deploy tags both the short SHA and latest, appears once.
#
# The digest comes from `version` here. `image_summary.digest` is populated by
# `describe` but empty in `list`, which returns nothing rather than failing, so
# the wrong field makes this script quietly believe the repository is empty.
mapfile -t digests < <(
  gcloud artifacts docker images list "$IMAGE" --include-tags \
    --sort-by='~CREATE_TIME' --format='value(version)' 2>/dev/null \
    | awk 'NF && !seen[$0]++'
)

if [[ ${#digests[@]} -eq 0 ]]; then
  log "prune: no images found, nothing to do"
  exit 0
fi
log "prune: ${#digests[@]} distinct images present"

kept=()
deleted=()
for i in "${!digests[@]}"; do
  digest="${digests[$i]}"
  if [[ $i -lt $KEEP_VERSIONS || "$digest" == "$SERVING_DIGEST" ]]; then
    kept+=("$digest")
  else
    deleted+=("$digest")
  fi
done

log "prune: keeping ${#kept[@]}, removing ${#deleted[@]}"

failures=0
for digest in "${deleted[@]}"; do
  if [[ "$DRY_RUN" == "1" ]]; then
    log "prune: would delete ${digest}"
    continue
  fi
  # Capture the reason. A silent delete failure looks exactly like a permission
  # problem that was never reported, and that is how a prune step rots.
  if error=$(gcloud artifacts docker images delete "${IMAGE}@${digest}" \
      --delete-tags --quiet 2>&1); then
    log "prune: deleted ${digest}"
  else
    log "prune: WARNING could not delete ${digest}"
    log "prune:   ${error}"
    failures=$((failures + 1))
  fi
done

# Deleting a tag leaves the manifest behind if it was the last tag, and an
# untagged manifest still costs storage while being invisible in the tag list.
if [[ "$DRY_RUN" != "1" ]]; then
  untagged=$(gcloud artifacts docker images list "$IMAGE" --include-tags \
    --format='value(version,TAGS)' 2>/dev/null \
    | awk '$2 == "" { print $1 }' | awk 'NF && !seen[$0]++')

  for digest in $untagged; do
    [[ "$digest" == "$SERVING_DIGEST" ]] && continue
    if error=$(gcloud artifacts docker images delete "${IMAGE}@${digest}" --quiet 2>&1); then
      log "prune: deleted untagged ${digest}"
    else
      log "prune: WARNING could not delete untagged ${digest}"
      log "prune:   ${error}"
      failures=$((failures + 1))
    fi
  done
fi

if [[ $failures -gt 0 ]]; then
  log "prune: finished with ${failures} failure(s); the deploy is unaffected"
  exit 0
fi

log "prune: done"
