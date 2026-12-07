#!/usr/bin/env bash
#
# Prune old images from the Artifact Registry repository that serves the app.
#
# Runs as the first step of the Cloud Build pipeline. It keeps the newest
# KEEP_VERSIONS distinct images, and always keeps the image the revision
# SERVING TRAFFIC is running, however old that is. Everything else is deleted,
# tags first.
#
# The default of three is deliberate: the prune runs before the build that adds
# the new image, so three kept plus one built leaves four at rest, which is the
# live image plus three rollback steps.
#
# Why the serving revision, and not the service template: after
# `gcloud run services update-traffic --to-revisions=<old>=100` the template
# still names the newest image while an older one serves. Reading the template
# would therefore un-protect the image an operator just rolled back to, and the
# next push would delete it. status.traffic says what is actually serving.
#
# Guards:
#   * If the serving digest cannot be resolved, nothing is deleted.
#   * Failures are reported and the script exits non-zero. The step carries
#     allowFailure, so the deploy stays green while the failed step is visible
#     instead of hiding in a log nobody reads.
#   * Untagged manifests never occupy a retention slot, and a digest that was
#     kept is never deleted by the untagged sweep.
#
# Requires bash 4 or newer: mapfile, and ${array[@]+...} for empty arrays under
# set -u. The cloud-sdk build image qualifies; macOS /bin/bash 3.2 does not.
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

  local revision ref
  revision=$(gcloud run services describe "$SERVICE" --region="$REGION" \
    --project="$PROJECT_ID" \
    --format='value(status.traffic[0].revisionName)' 2>/dev/null)

  if [[ -z "$revision" ]]; then
    log "prune: cannot determine which revision is serving traffic"
    return 1
  fi

  # A revision pins its image by digest, so this needs no extra lookup.
  ref=$(gcloud run revisions describe "$revision" --region="$REGION" \
    --project="$PROJECT_ID" \
    --format='value(spec.containers[0].image)' 2>/dev/null)

  if [[ -z "$ref" ]]; then
    log "prune: cannot read the image of revision ${revision}"
    return 1
  fi

  if [[ "$ref" == *"@sha256:"* ]]; then
    SERVING_DIGEST="${ref##*@}"
  else
    SERVING_DIGEST=$(gcloud artifacts docker images describe "$ref" \
      --project="$PROJECT_ID" \
      --format='value(image_summary.digest)' 2>/dev/null)
  fi

  if [[ -z "$SERVING_DIGEST" ]]; then
    log "prune: cannot resolve a digest for the image of ${revision}"
    return 1
  fi
  return 0
}

if ! resolve_serving_digest; then
  log "prune: refusing to delete anything without knowing the live image"
  exit 0
fi
log "prune: live digest ${SERVING_DIGEST}"

# One row per distinct image, newest first, as "digest<TAB>tags".
#
# stderr is captured separately, never merged into stdout. gcloud writes its
# "Listing items under project ..." banner to stderr, and merging the two turns
# the words of that banner into image names, which then get deleted-against and
# fail as NOT_FOUND.
errfile=$(mktemp)
if ! listing=$(gcloud artifacts docker images list "$IMAGE" --include-tags \
    --sort-by='~CREATE_TIME' --format='value(version,TAGS)' \
    --project="$PROJECT_ID" 2>"$errfile"); then
  log "prune: listing images failed"
  sed 's/^/prune:   /' "$errfile"
  rm -f "$errfile"
  exit 1
fi
rm -f "$errfile"

# Accept only real digests, whatever else may have reached stdout.
listing=$(printf '%s\n' "$listing" | awk -F'\t' '$1 ~ /^sha256:[0-9a-f]+$/')

# Only tagged images take a retention slot. An untagged manifest is debris from
# an interrupted push, and letting it consume a slot would evict a real version.
mapfile -t digests < <(
  printf '%s\n' "$listing" \
    | awk -F'\t' 'NF && $2 != "" { print $1 }' \
    | awk 'NF && !seen[$0]++'
)

if [[ ${#digests[@]} -eq 0 ]]; then
  log "prune: no tagged images found, nothing to do"
  exit 0
fi
log "prune: ${#digests[@]} tagged images present"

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
for digest in "${deleted[@]+"${deleted[@]}"}"; do
  if [[ "$DRY_RUN" == "1" ]]; then
    log "prune: would delete ${digest}"
    continue
  fi
  # Capture the reason. A silent delete failure looks exactly like a permission
  # problem that was never reported, and that is how a prune step rots.
  if error=$(gcloud artifacts docker images delete "${IMAGE}@${digest}" \
      --delete-tags --quiet --project="$PROJECT_ID" 2>&1); then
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
  untagged=$(printf '%s\n' "$listing" \
    | awk -F'\t' 'NF && $2 == "" { print $1 }' \
    | awk 'NF && !seen[$0]++')

  for digest in $untagged; do
    [[ "$digest" == "$SERVING_DIGEST" ]] && continue
    # Defensive: never delete something the retention loop decided to keep.
    for kept_digest in "${kept[@]+"${kept[@]}"}"; do
      [[ "$digest" == "$kept_digest" ]] && continue 2
    done
    if error=$(gcloud artifacts docker images delete "${IMAGE}@${digest}" \
        --quiet --project="$PROJECT_ID" 2>&1); then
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
  exit 1
fi

log "prune: done"
