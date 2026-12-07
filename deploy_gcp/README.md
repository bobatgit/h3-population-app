# Deploying to Cloud Run

This is the operations manual for the running service. Everything about the deployed
infrastructure lives here: what exists, where, how to check it, and why it was chosen that way.

`README.md` points here. `AGENTS.md` makes updating this file mandatory when infrastructure changes.

## Infrastructure inventory

Every row is a fact plus the command that proves it. If a command disagrees with the table, the
table is wrong and must be fixed in the same change that revealed it.

| Resource | Value | Verify with |
|---|---|---|
| GCP project | `hexamap-explorer` (number 62381780549) | `gcloud projects describe hexamap-explorer --format=value(projectId)` |
| Region | `europe-west1` | see service row |
| Cloud Run service | `h3-population-app` | `gcloud run services list --region=europe-west1` |
| Public URL | https://h3-population-app-5ppym6jidq-ew.a.run.app/ | `gcloud run services describe h3-population-app --region=europe-west1 --format=value(status.url)` |
| Alternate URL | https://h3-population-app-62381780549.europe-west1.run.app/ | `curl -s -o /dev/null -w "%{http_code}"` on it |
| Image repository | `europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app` | `gcloud artifacts repositories list --location=europe-west1` |
| Image tags | git short SHA and `latest`, per build | `gcloud artifacts docker tags list europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app` |
| Build trigger | `deploy-master`, region `global`, id `29848aa5-f000-4a83-9760-9c3d389d95e0` | `gcloud builds triggers list --region=global` |
| Trigger filter | `server.py`, `requirements.txt`, `static/**`, `deploy_gcp/**` | `gcloud builds triggers describe deploy-master --region=global --format=value(includedFiles)` |
| Database bucket | `gs://h3-population-app-data`, `europe-west1`, uniform access, anonymously readable | `gcloud storage buckets describe gs://h3-population-app-data` |
| Database object | `hex_population.db`, 612,225,024 bytes | `gcloud storage objects describe gs://h3-population-app-data/hex_population.db --format=value(size)` |
| Build account (trigger) | `62381780549-compute@developer.gserviceaccount.com` — still the default account; replaced by #8 | `gcloud builds get-default-service-account` |
| Runtime account (Cloud Run) | `h3-app-run@hexamap-explorer.iam.gserviceaccount.com`, **deliberately has no IAM roles** | `gcloud run services describe h3-population-app --region=europe-west1 --format=value(spec.template.spec.serviceAccountName)` |
| Enabled APIs | `run`, `cloudbuild`, `artifactregistry`, `storage` | `gcloud services list --enabled` |
| Runtime shape | 1 vCPU, 1 GiB, 0 to 1 instances, 300 s timeout, CPU boost on, concurrency 80 | `gcloud run services describe h3-population-app --region=europe-west1 --format=yaml` |

## Security posture

The application calls no Google Cloud API. It serves HTML and reads a SQLite file baked into the image.
So the runtime identity holds **no roles at all**: if the container were ever compromised, the metadata
token it can obtain unlocks nothing.

| Identity | Used for | Roles |
|---|---|---|
| `h3-app-run@hexamap-explorer.iam.gserviceaccount.com` | Cloud Run runtime | None |
| `62381780549-compute@developer.gserviceaccount.com` | Build and deploy | `run.admin`, `artifactregistry.writer`, `iam.serviceAccountUser`, `logging.logWriter`, plus the project default `roles/editor` |

The build account is the remaining weak point: it is the Compute Engine default account and it holds
`roles/editor`, which nobody granted on purpose. Issue #8 replaces it with a purpose-built account and
strips the default. Until then, do not add a service account key or widen these roles.

## How a deploy happens

```
git push origin master
      |
      v
GitHub notifies Cloud Build (webhook, metadata only, no code, no credentials)
      |
      v
Cloud Build runs deploy_gcp/cloudbuild.yaml from that commit
      |
      +-- build:  pulls hex_population.db from the bucket, verifies the SQLite table has rows
      +-- push:   tags the image with the short SHA and latest
      +-- deploy: gcloud run deploy, all runtime flags explicit
```

A push that touches none of the filtered paths does nothing. A push that touches them starts a
build within seconds.

The filter includes all of `deploy_gcp/`, so editing this runbook also starts a build. It is free and
harmless, but it does create a new revision. Narrowing the filter is not possible: trigger edits are
rejected by the API (gotcha 7), so it can only be changed in the console.

Builds are **not ordered**. Two pushes inside one build window can finish out of order and leave
the older commit deployed. Rollback is seconds, so this is acceptable; if it ever bites, add a guard
step that stops the deploy when the build's commit is no longer the tip of master.

## Cost

Chosen to stay at zero at this project's volume.

| Item | Rate | Our exposure |
|---|---|---|
| Build minutes, `E2_STANDARD_2` | \$0.006/min; **2,500 min/month free** for this type | Free at any realistic volume |
| Build minutes, `E2_HIGHCPU_8` | \$0.0156/min, **not** in the free tier | Rejected for cost |
| Build SSD | First 100 GB free | Free, we request exactly 100 GB |
| Artifact Registry storage | First 0.5 GiB free, then about \$0.10/GiB-month | Image is dominated by the 584 MB database |
| Cloud Storage | About \$0.02/GiB-month | 584 MB, roughly 1 cent/month |
| Image pull, registry to Cloud Run, same region | Free | Free |
| Cloud Run | Per request-second, scales to zero | Idle costs nothing |

Measured build times on the same commit:

| Machine type | Wall clock | Cost per build |
|---|---|---|
| `E2_HIGHCPU_8` | 2 m 6 s | \$0.033 |
| `E2_STANDARD_2` | 3 m 24 s | \$0.020, inside the free tier |

The cheaper type is 78 seconds slower and effectively free. The build is dominated by a 584 MB
download and a 600 MB push, so the extra vCPUs bought little.

Cost grows in one place: **every database rebuild adds a fresh ~500 MB layer** to Artifact Registry.
Old image tags should be pruned when that matters. Cloud Build logs also accumulate in Cloud Logging.

## Rollback

Cheapest first.

**Move traffic to the previous revision.** No build, seconds:

```bash
gcloud run revisions list --service=h3-population-app --region=europe-west1
gcloud run services update-traffic h3-population-app --region=europe-west1 --to-revisions=<previous-revision>=100
```

On 2026-12-07 the previous good revision was `h3-population-app-00011-mwv`. Revision names change on every
deploy, so list them rather than trusting this line.

**Redeploy an earlier SHA tag.** Skips the build, so it does not need docker:

```bash
deploy_gcp/deploy.sh --rollback f357ef0617a6
```

## Manual deploy

Useful when the trigger is broken or a deploy must happen without a push.

From this workstation, docker is not installed, so build through Cloud Build instead:

```bat
set PATH=%PATH%;C:\Users\bob\Pi\tools\gcloud\google-cloud-sdk\bin
```

```bash
gcloud builds submit --config deploy_gcp/cloudbuild.yaml --substitutions=SHORT_SHA=<git short sha> .
```

Pass `SHORT_SHA` by hand here: Cloud Build fills it in automatically only for trigger builds.

From Cloud Shell, docker and gcloud are preinstalled:

```bash
cp deploy_gcp/deploy.config.example deploy_gcp/deploy.config
deploy_gcp/deploy.sh --issue 12
```

The script refuses a dirty tree, deploys, polls `/` until 200, checks `total_hexagons` on
`/api/stats`, and prints the exact `issues.py close` command with that output in it.

## One-time setup (done)

Recorded so the project can be rebuilt from nothing.

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com storage.googleapis.com

gcloud storage buckets create gs://h3-population-app-data --location=europe-west1 --uniform-bucket-level-access
python build_database.py --upload --bucket h3-population-app-data
gcloud storage buckets add-iam-policy-binding gs://h3-population-app-data --member=allUsers --role=roles/storage.objectViewer

gcloud builds get-default-service-account --format=value(service_account_email)
```

Grant `roles/run.admin`, `roles/iam.serviceAccountUser`, `roles/artifactregistry.writer` and
`roles/logging.logWriter` to whatever the last command returns. For this project that is
`62381780549-compute@developer.gserviceaccount.com`, the Compute Engine default account — **not** the
legacy Cloud Build account.

Then connect the repository in the console and create the trigger (see gotcha 4 and 7).

The bucket is anonymously readable because `docker build` inside Cloud Build downloads the database
over plain HTTPS with no credentials. The underlying Kontur Population dataset is already public, so
nothing private is exposed. A signed URL is the alternative, but it expires and would break an
unattended trigger.

## Gotchas

Each of these cost a failed attempt. They are recorded so they cost nothing twice.

| # | Gotcha | What happens | Fix |
|---|---|---|---|
| 1 | `includedFiles` must be **separate array entries** | The console accepts a comma-separated line and stores it as **one** glob, which matches nothing. The trigger then looks healthy and never fires. | Enter one pattern per entry. Verify with `gcloud builds triggers describe ... --format=value(includedFiles)` |
| 2 | Build config machine type is an **enum** | `machineType: e2-standard-2` fails with `unknown value ... for enum BuildOptions.MachineType`. The lowercase spelling is the `--machine-type` CLI form. | Use `E2_STANDARD_2` in YAML, `e2-standard-2` on the CLI |
| 3 | `startup-cpu-boost` is not implied | Redeploying without `--cpu-boost` silently resets it to false, slowing cold starts on a 584 MB image | Both `cloudbuild.yaml` and `deploy.sh` pass it explicitly |
| 4 | GitHub **authorize** is not **install** | The console offers to authorize and then reports "The GitHub App is not installed on any of your repositories" | Install at https://github.com/apps/google-cloud-build/installations/new for this repo |
| 5 | No docker or gcloud on this workstation | `deploy.sh` cannot build here | Cloud CLI is a portable zip at `C:\Users\bob\Pi\tools\gcloud\google-cloud-sdk`; build through Cloud Build |
| 6 | `build_database.py --upload` needs `gcloud` on PATH | `shutil.which` finds `gcloud.cmd` but `subprocess` cannot launch the bare name | Resolved in code with `shutil.which`, but gcloud still must be on PATH to run it |
| 7 | Trigger creation through the API is rejected | `create`, `patch` and `update` all return `INVALID_ARGUMENT` for this project, even with a clean payload | Create and edit the trigger in the console. Everything else is scriptable |

## Decisions log

| Date | Decision | Why | Issue |
|---|---|---|---|
| 2026-12-07 | Cloud Build trigger on push to master, not GitHub Actions | No GCP credential is stored in GitHub; GitHub only notifies | #5 |
| 2026-12-07 | Database pulled from GCS at image build | The 584 MB file must not live in git or in a build context | #5 |
| 2026-12-07 | Deploy, verify, then close — never close then deploy | Closing is a claim of verification, so verification must already have happened | #5 |
| 2026-12-07 | Everything deploy-related under `deploy_gcp/` | One place to look; `.dockerignore` stays at the root because Docker reads it only there | #5 |
| 2026-12-07 | Images tagged with commit SHA and `latest` | The SHA is the rollback target and ties a revision to an issue | #5 |
| 2026-12-07 | `E2_STANDARD_2` build machine | Only machine type inside the 2,500 free minutes; the build is network-bound | #6 |
| 2026-12-07 | Bucket object anonymously readable | The image build downloads it with no credentials; the data is already public | #5, #6 |
| 2026-12-07 | Runtime identity `h3-app-run` with no IAM roles | A compromised container would otherwise hold `roles/editor` over the whole project | #8 |

## Verification

```bash
curl -s -o /dev/null -w 'GET /           %{http_code}\n' https://h3-population-app-5ppym6jidq-ew.a.run.app/
curl -s https://h3-population-app-5ppym6jidq-ew.a.run.app/api/stats
```

Expect `total_hexagons` around 2.09 million with both resolutions present. The build itself also
proves the database loaded: the Dockerfile prints `hexagons: <count>` and fails when the count is zero.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Push to master starts no build | Filter does not match, or the trigger is disabled | Check `includedFiles` and `disabled` (gotcha 1) |
| Build fails: `DB_URL build arg is required` | No `_DB_URL` substitution | Check `cloudbuild.yaml` |
| Database download returns 403 | Object missing, or bucket not readable | Check the object name and the `allUsers` binding |
| Build fails after `hexagons: 0` | Uploaded file is empty or not SQLite | Rebuild, then re-upload |
| Deploy succeeds, map is empty | No rows for that resolution | Check `by_resolution` in `/api/stats` |
| `iam.serviceaccounts.actAs` denied | Build account lacks `roles/iam.serviceAccountUser` | One-time setup above |
| Manual submit builds with an empty tag | `SHORT_SHA` not passed | Add `--substitutions=SHORT_SHA=<sha>` |
| Trigger edits rejected by the API | Known for this project (gotcha 7) | Edit in the console |

## Why the database is not in git

`hex_population.db` is about 600 MB and regenerated by `build_database.py`. Git would keep every
rebuild in history forever. The bucket is the single canonical copy; Cloud Build and local builds
read the same URL so they cannot diverge.
