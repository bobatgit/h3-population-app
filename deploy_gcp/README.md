# Deploying to Cloud Run

Everything needed to build, deploy, verify and roll back the service lives in this folder.
Nothing deploy-related belongs at the repository root except `.dockerignore`, because Docker only
reads that file from the build-context root.

## The service

| Fact | Value |
|---|---|
| Public URL (canonical) | https://h3-population-app-5ppym6jidq-ew.a.run.app/ |
| Public URL (alternate) | https://h3-population-app-62381780549.europe-west1.run.app/ |
| GCP project | `hexamap-explorer` (number 62381780549) |
| Region | `europe-west1` |
| Service | `h3-population-app` |
| Image | `europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app` |
| Tags per build | git short SHA and `latest` |
| Runtime | 1 vCPU, 1 GiB, 0 to 1 instances, 300 s request timeout, CPU boost on, concurrency 80 |
| Build service account | `62381780549-compute@developer.gserviceaccount.com` |
| Database bucket | `gs://h3-population-app-data`, `europe-west1`, uniform access, anonymous read |
| Health check | `GET /` returns 200 and `GET /api/stats` returns non-zero `total_hexagons` |

Current state as of 2026-12-07: revision `h3-population-app-00012-dqf` serves 100% of traffic from
tag `f357ef0617a6` (digest `sha256:909bf71085a75eb16b5532ddc4dbd6062714172ea09a18b044871c93da93cc83`).
Rollback baseline before that was `h3-population-app-00011-mwv`.

## Order of operations

**Deploy, verify, then close.** Never the other way round.

1. Implement and test locally.
2. Commit and push to `master`.
3. Build and deploy, automatically or by hand.
4. Verify the public URL.
5. Close the issue, pasting the verification output as evidence.

Deploying on issue close was considered and rejected: it declares code verified before it has ever
run in production.

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | Image build. Downloads the database from the bucket at build time. |
| `cloudbuild.yaml` | Build, push and deploy. Used by the trigger and by manual submits. |
| `deploy.sh` | Manual build, deploy, smoke test and evidence output. Also does rollback. |
| `deploy.config.example` | Template for `deploy.config`. |
| `deploy.config` | Local values. Gitignored — never commit it. |

## Automatic deploys

**Not wired up yet.** Issue #6 tracks connecting the repository. Once the Cloud Build GitHub app is
connected, create the trigger with:

| Setting | Value |
|---|---|
| Event | Push to a branch, branch name `master` (the trigger uses an anchored branch pattern) |
| Configuration | Cloud Build configuration file |
| Location | `deploy_gcp/cloudbuild.yaml` |
| Included files filter | `server.py`, `requirements.txt`, `static/**`, `deploy_gcp/**` |

A docs-only push then does not rebuild a 600 MB image. Substitutions live in `cloudbuild.yaml`; change
them there, not in the console, so the two cannot drift.

## Manual deploys

### From this workstation

`docker` is not installed here, so `deploy.sh` is for Cloud Shell. The Cloud CLI is installed per-user
with no installer and no PATH change:

| Item | Location |
|---|---|
| gcloud | `C:\Users\bob\Pi\tools\gcloud\google-cloud-sdk\bin\gcloud.cmd` |
| Credentials | `%APPDATA%\gcloud` |

Put it on `PATH` for one shell session:

```bat
set PATH=%PATH%;C:\Users\bob\Pi\tools\gcloud\google-cloud-sdk\bin
```

Then build and deploy without a trigger:

```bash
gcloud builds submit --config deploy_gcp/cloudbuild.yaml --substitutions=SHORT_SHA=<git short sha> .
```

Pass `SHORT_SHA` by hand here: Cloud Build only fills it in automatically for repository-triggered
builds. This is how the first deploy was verified on 2026-12-07.

### From Cloud Shell

Cloud Shell has `docker` and `gcloud` preinstalled and authenticated.

```bash
git clone https://github.com/bobatgit/h3-population-app
cd h3-population-app
cp deploy_gcp/deploy.config.example deploy_gcp/deploy.config
deploy_gcp/deploy.sh --issue 12
```

The script refuses a dirty working tree, tags by SHA, deploys, polls `/` until it returns 200, checks
`total_hexagons` on `/api/stats`, and prints the exact `issues.py close` command with real output in
it. If either check fails it exits non-zero and prints nothing that could be mistaken for success.

## Rollback

Two levels, cheapest first.

**Point traffic at the previous revision.** No build, no push, seconds to apply:

```bash
gcloud run services update-traffic h3-population-app \
  --region=europe-west1 \
  --to-revisions=h3-population-app-00011-mwv=100
```

List revisions with `gcloud run revisions list --service=h3-population-app --region=europe-west1`.

**Redeploy an earlier SHA tag.** Needs `docker` unless you use `--rollback`, which skips the build:

```bash
deploy_gcp/deploy.sh --rollback f357ef0617a6
```

List available tags:

```bash
gcloud artifacts docker tags list europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app
```

## One-time setup (done)

Recorded so the project can be rebuilt from scratch. Needs the console or Cloud Shell, not a
workstation.

### 1. APIs

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com storage.googleapis.com
```

### 2. Bucket for the database

```bash
gcloud storage buckets create gs://h3-population-app-data --location=europe-west1 --uniform-bucket-level-access
```

Upload the database. The build downloads it over plain HTTPS with no credentials, so the object must
be anonymously readable:

```bash
python build_database.py --upload --bucket h3-population-app-data
gcloud storage buckets add-iam-policy-binding gs://h3-population-app-data --member=allUsers --role=roles/storage.objectViewer
```

That exposes the population database to anyone with the URL. Acceptable here: the underlying Kontur
Population dataset is already public. A signed URL is the alternative, but it expires and would break
an unattended trigger.

### 3. Permissions for the build service account

Do not assume the legacy Cloud Build account. Ask:

```bash
gcloud builds get-default-service-account --format=value(service_account_email)
```

For this project it returns `62381780549-compute@developer.gserviceaccount.com`, the Compute Engine
default account. Grant four roles to whatever that command returns:

```bash
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:62381780549-compute@developer.gserviceaccount.com --role=roles/run.admin --condition=None --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:62381780549-compute@developer.gserviceaccount.com --role=roles/iam.serviceAccountUser --condition=None --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:62381780549-compute@developer.gserviceaccount.com --role=roles/artifactregistry.writer --condition=None --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:62381780549-compute@developer.gserviceaccount.com --role=roles/logging.logWriter --condition=None --quiet
```

### 4. Connect the repository

Cloud Build → Triggers → Connect repository → GitHub → install the Cloud Build GitHub app for
`bobatgit/h3-population-app`. This is an OAuth app install and cannot be done by `gcloud`. Tracked by
issue #6.

## Verification

```bash
curl -s -o /dev/null -w 'GET /           %{http_code}\n' https://h3-population-app-5ppym6jidq-ew.a.run.app/
curl -s https://h3-population-app-5ppym6jidq-ew.a.run.app/api/stats
```

Expect `total_hexagons` around 2.09 million and both resolutions present. The build itself also proves
the database loaded: the Dockerfile prints `hexagons: <count>` and fails the build when the count is
zero.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Build fails: `DB_URL build arg is required` | No `_DB_URL` substitution | Check `cloudbuild.yaml` |
| Database download returns 403 | Object missing, or bucket not readable | Check the object name and the `allUsers` binding |
| Build fails after `hexagons: 0` | Uploaded file is empty or not SQLite | Rebuild, then re-upload |
| Deploy succeeds, map is empty | No rows for that resolution | Check `by_resolution` in `/api/stats` |
| `iam.serviceaccounts.actAs` denied | Build account lacks `roles/iam.serviceAccountUser` | Step 3 above |
| Manual submit builds with an empty tag | `SHORT_SHA` not passed | Add `--substitutions=SHORT_SHA=<sha>` |

## Why the database is not in git

`hex_population.db` is about 600 MB and regenerated by `build_database.py`. Git would keep every
rebuild in history forever. The bucket is the single canonical copy, and both Cloud Build and local
builds read the same URL so they cannot diverge.
