# Deploying to Cloud Run

Everything needed to build, deploy, verify and roll back the service lives in this folder.
Nothing deploy-related belongs at the repository root except `.dockerignore`, which Docker only
reads from the build-context root.

## The service

| Fact | Value |
|---|---|
| Public URL | https://h3-population-app-62381780549.europe-west1.run.app/ |
| GCP project | `hexamap-explorer` |
| Region | `europe-west1` |
| Service | `h3-population-app` |
| Image | `europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app` |
| Runtime | 1 vCPU, 1 GiB memory, 0 to 1 instances, 300 s timeout |
| Health check | `GET /` returns 200, `GET /api/stats` returns non-zero `total_hexagons` |

## Order of operations

**Deploy, verify, then close.** Never the other way round.

1. Implement and test locally.
2. Commit and push to `master`.
3. The push triggers Cloud Build, which builds, pushes and deploys.
4. Verify the public URL.
5. Close the issue, pasting the verification output as evidence.

Deploying on issue close was considered and rejected: it declares code verified before it has
ever run in production.

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | Image build. Fetches the database from GCS at build time. |
| `cloudbuild.yaml` | Automatic build and deploy on push to master. |
| `deploy.sh` | Manual build, deploy, smoke test and evidence output. Also does rollback. |
| `deploy.config.example` | Template for `deploy.config`. |
| `deploy.config` | Local values. Gitignored — never commit it. |

## Automatic deploys

A push to `master` that touches `server.py`, `requirements.txt`, `static/**` or `deploy_gcp/**`
runs `cloudbuild.yaml`. A docs-only push does not rebuild the image.

The image is tagged twice: with the git short SHA, which is the rollback target, and `latest`,
which is a convenience only.

## Manual deploys

Use Cloud Shell. It has `docker` and `gcloud` preinstalled and is already authenticated, so
nothing has to be installed on a workstation.

```bash
gcloud config set project hexamap-explorer
git clone https://github.com/bobatgit/h3-population-app
cd h3-population-app
cp deploy_gcp/deploy.config.example deploy_gcp/deploy.config   # once
deploy_gcp/deploy.sh --issue 12
```

The script refuses to run on a dirty working tree, tags by SHA, deploys, polls `/` until it
returns 200, checks `total_hexagons` on `/api/stats`, and prints the exact `issues.py close`
command with real output in it. If either check fails, it exits non-zero and prints nothing
you could mistake for success.

## Rollback

Every deploy is tagged with its commit, so rollback is a redeploy of the previous tag:

```bash
deploy_gcp/deploy.sh --rollback 528199e0a1b2
```

Find candidate tags with:

```bash
gcloud artifacts docker tags list europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app
```

## One-time setup

Done once per project. Needs the GCP console or Cloud Shell, not a workstation.

### 1. Bucket for the database

The database is about 600 MB and is not in git, so the image pulls it at build time.

```bash
export PROJECT_ID=hexamap-explorer
gcloud config set project "$PROJECT_ID"

gcloud storage buckets create gs://h3-population-app-data \
  --location=europe-west1 \
  --uniform-bucket-level-access
```

### 2. Put the database in the bucket

Build it first, then upload:

```bash
python build_database.py --upload --bucket h3-population-app-data
```

The bucket must allow anonymous read, because `docker build` inside Cloud Build downloads it
over plain HTTPS with no credentials:

```bash
gcloud storage buckets add-iam-policy-binding gs://h3-population-app-data \
  --member=allUsers \
  --role=roles/storage.objectViewer
```

This exposes the population database to anyone with the URL. That is acceptable here: the
underlying Kontur Population dataset is already public. If that is not acceptable, the
alternative is a signed URL passed as `_DB_URL`, but signed URLs expire and would break an
unattended trigger.

### 3. Permissions for the Cloud Build service account

```bash
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
BUILD_SA="${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com"

for role in roles/run.admin roles/iam.serviceAccountUser roles/artifactregistry.writer roles/logging.logWriter; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${BUILD_SA}" \
    --role="$role" \
    --quiet
done
```

Check the Cloud Build settings page if builds fail with permission errors: some projects run
builds as the Compute Engine default service account instead of this one.

### 4. Trigger pointing at this folder

Cloud Build → Triggers → Connect repository → GitHub → select `bobatgit/h3-population-app`.

Then create a trigger with:

| Setting | Value |
|---|---|
| Event | Push to a branch, `^master$` |
| Configuration | Cloud Build configuration file |
| Location | `deploy_gcp/cloudbuild.yaml` |
| Included files filter | `server.py`, `requirements.txt`, `static/**`, `deploy_gcp/**` |

The substitutions in `cloudbuild.yaml` are already set for this project. Change them there, not
in the console, so the two sources cannot drift.

### 5. First deploy

Push any commit that touches a filtered path, or run `deploy_gcp/deploy.sh` manually. Confirm
`GET /api/stats` reports a non-zero `total_hexagons`.

## Verification

```bash
URL=https://h3-population-app-62381780549.europe-west1.run.app
curl -s -o /dev/null -w 'GET /           %{http_code}\n' "$URL/"
curl -s "$URL/api/stats" | head -c 200; echo
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Build fails: `DB_URL build arg is required` | Trigger has no `_DB_URL` substitution | Check `cloudbuild.yaml` substitutions |
| Database download returns 403 | Object missing, or bucket not readable | Check the object name and the `allUsers` binding |
| Build fails after `hexagons: 0` | Uploaded file is empty or not a SQLite database | Rebuild, then re-upload |
| Deploy succeeds, map is empty | Database has no rows for that resolution | Check `by_resolution` in `/api/stats` |
| `Permission 'iam.serviceaccounts.actAs' denied` | Build SA lacks `roles/iam.serviceAccountUser` | Run the loop in step 3 |
| Manual script: `docker: command not found` | Not in Cloud Shell and Docker is not installed | Use Cloud Shell |
| Manual script: `working tree is dirty` | Uncommitted changes | Commit first; deploys are tied to a commit |

## Why the database is not in git

`hex_population.db` is roughly 600 MB and regenerated by `build_database.py`. Git is a poor
store for it: every rebuild would add a new 600 MB blob to history forever. The bucket is the
single canonical copy, and both the local script and Cloud Build read from the same URL so they
cannot diverge.
