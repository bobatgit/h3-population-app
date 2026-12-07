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
| Build account (trigger) | `h3-build@hexamap-explorer.iam.gserviceaccount.com` — five project-level roles, plus `repoAdmin` scoped to the image repository | `gcloud builds triggers describe deploy-master --region=global --format=value(serviceAccount)` |
| Runtime account (Cloud Run) | `h3-app-run@hexamap-explorer.iam.gserviceaccount.com`, **deliberately has no IAM roles** | `gcloud run services describe h3-population-app --region=europe-west1 --format=value(spec.template.spec.serviceAccountName)` |
| Default Compute account | `62381780549-compute@developer.gserviceaccount.com` — **zero role bindings**, kept but powerless | `gcloud projects get-iam-policy hexamap-explorer --flatten=bindings --filter=bindings.members:62381780549-compute@developer.gserviceaccount.com` |
| Build logs bucket | `gs://hexamap-explorer_cloudbuild`, set by `logsBucket` in `cloudbuild.yaml` | `gcloud builds describe <build-id> --format=value(logsBucket)` |
| Basemap tiles (external) | `https://tile.openstreetmap.org`, no key and no account | `curl -s -o /dev/null -w "%{size_download}" https://tile.openstreetmap.org/2/2/1.png` |
| Enabled APIs | `run`, `cloudbuild`, `artifactregistry`, `storage` | `gcloud services list --enabled` |
| Runtime shape | 1 vCPU, 1 GiB, 0 to 1 instances, 300 s timeout, CPU boost on, concurrency 80 | `gcloud run services describe h3-population-app --region=europe-west1 --format=yaml` |

## Security posture

The application calls no Google Cloud API. It serves HTML and reads a SQLite file baked into the image.
So the runtime identity holds **no roles at all**: if the container were ever compromised, the metadata
token it can obtain unlocks nothing.

| Identity | Used for | Roles |
|---|---|---|
| `h3-app-run@hexamap-explorer.iam.gserviceaccount.com` | Cloud Run runtime | **None** |
| `h3-build@hexamap-explorer.iam.gserviceaccount.com` | Build and deploy | `run.admin`, `artifactregistry.writer`, `iam.serviceAccountUser`, `logging.logWriter`, `cloudbuild.builds.builder`, plus `storage.objectAdmin` on the staging bucket only, plus `roles/artifactregistry.repoAdmin` granted on the `cloud-run-source-deploy` repository itself rather than at project level |
| `62381780549-compute@developer.gserviceaccount.com` | Nothing | **None** |

The project default account still exists but holds no bindings, so a VM created tomorrow without an
explicit account inherits it and gets nothing. That is the intent.

`roles/editor` had been sitting on that default account without anyone granting it. It was removed in
#8, and it was the broadest binding this project ever had.

Because the default account can no longer build, every manual build must pass `--service-account`
explicitly (gotcha 10).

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
      +-- prune:  keeps the newest three images and the one serving traffic (allowFailure)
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

## Dependencies

`requirements.txt` pins every direct and transitive dependency with `==`. That is deliberate: the
image is tagged with the commit SHA, so the commit must fully determine what gets installed.

| Rule | Reason |
|---|---|
| Change a version, then commit | The pin is the review point for a dependency change |
| Never widen a pin to a range | A range lets upstream decide what production runs |
| Transitive pins are listed separately | A direct bump can force a transitive one; pip fails loudly on a conflict |
| `tqdm` is for `build_database.py` only | Everything else serves `server.py` |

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
That is what the prune step below bounds: the repository rests at four images instead of growing without
limit. Cloud Build logs also accumulate in Cloud Logging, which nothing prunes yet.

## Image pruning

Every build prunes the repository before it builds anything, so storage stays flat instead of growing by
roughly 500 MB per database rebuild. The rule:

- **Keep the newest three images.** With the image the build adds afterwards, the repository rests at four:
  the live one plus three rollback steps.
- **Always keep the live image**, whatever its age. Its digest is read from the revision serving traffic
  (`status.traffic[0]`), not from the service template. After
  `gcloud run services update-traffic --to-revisions=<old>=100` the template still names the newest image,
  so reading the template would un-protect the image an operator had just rolled back to. If the serving
  digest cannot be read, the step deletes nothing.
- **Delete by digest, not by tag.** Every deploy writes two tags, the short SHA and `latest`, onto one
  manifest. Counting tags would therefore prune at twice the intended rate.
- **Sweep untagged manifests.** Deleting a tag leaves the manifest behind, still billing storage while
  being invisible in the tag list.

The step runs **first**, not last. A tag pushed seconds ago can be missing from a listing, and deciding
before the build means the retention set has already settled.

`allowFailure: true` is deliberate. A failed prune prints a warning and the build stays green, because
cleanup is not worth failing a deploy over. If the prune step reports failures, the deploy is still
valid; suspect IAM first (gotcha 11).

See what it would do without deleting (needs bash 4 or newer for `mapfile`; macOS ships 3.2):

```bash
DRY_RUN=1 SERVICE=h3-population-app REPO_NAME=cloud-run-source-deploy bash deploy_gcp/prune_images.sh
```

See what is actually there:

```bash
gcloud artifacts docker images list \
  europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app \
  --include-tags --sort-by='~CREATE_TIME' --format='table(CREATE_TIME,TAGS)'
```

This caps rollback: the three most recent previous images survive and older ones do not. Going further
back means rebuilding from the commit, which the SHA tag and the pinned dependencies make reproducible.

## Rollback

Cheapest first.

**Move traffic to the previous revision.** No build, seconds:

```bash
gcloud run revisions list --service=h3-population-app --region=europe-west1
gcloud run services update-traffic h3-population-app --region=europe-west1 --to-revisions=<previous-revision>=100
```

On 2026-12-07 the previous good revision was `h3-population-app-00011-mwv`. Revision names change on every
deploy, so list them rather than trusting this line.

**Redeploy an earlier SHA tag.** Rebuilds nothing; it deploys an image that already exists:

```bash
gcloud run deploy h3-population-app \
  --image=europe-west1-docker.pkg.dev/hexamap-explorer/cloud-run-source-deploy/h3-population-app:f357ef0617a6 \
  --region=europe-west1 \
  --quiet
```

Omitted flags keep their current values, including the runtime identity. Keep this command in step with
`cloudbuild.yaml` if the runtime flags change there.

## Manual deploy

Useful when the trigger is broken or a deploy must happen without a push. There is no local docker
build path: the image is always built by Cloud Build.

From this workstation, put the Cloud CLI on `PATH` for the session:

```bat
set PATH=%PATH%;C:\Users\bob\Pi\tools\gcloud\google-cloud-sdk\bin
```

Then, here or in Cloud Shell:

```bash
gcloud builds submit --config deploy_gcp/cloudbuild.yaml \
  --substitutions=SHORT_SHA=<git short sha> \
  --service-account=projects/hexamap-explorer/serviceAccounts/h3-build@hexamap-explorer.iam.gserviceaccount.com .
```

Pass `SHORT_SHA` by hand: Cloud Build fills it in automatically only for trigger builds. Cloud Shell
has gcloud preinstalled and authenticated, so it needs no PATH step.

The script refuses a dirty tree, deploys, polls `/` until 200, checks `total_hexagons` on
`/api/stats`, and prints the exact `issues.py close` command with that output in it.

## One-time setup (done)

Recorded so the project can be rebuilt from nothing.

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com storage.googleapis.com

gcloud storage buckets create gs://h3-population-app-data --location=europe-west1 --uniform-bucket-level-access
python build_database.py --upload --bucket h3-population-app-data
gcloud storage buckets add-iam-policy-binding gs://h3-population-app-data --member=allUsers --role=roles/storage.objectViewer

```

Create the two identities and give the build account only what it needs:

```bash
gcloud iam service-accounts create h3-app-run --display-name=H3-app-runtime
gcloud iam service-accounts create h3-build --display-name=H3-build-and-deploy

gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/run.admin --condition=None --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/artifactregistry.writer --condition=None --quiet
gcloud artifacts repositories add-iam-policy-binding cloud-run-source-deploy --location=europe-west1 --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/artifactregistry.repoAdmin --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/iam.serviceAccountUser --condition=None --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/logging.logWriter --condition=None --quiet
gcloud projects add-iam-policy-binding hexamap-explorer --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/cloudbuild.builds.builder --condition=None --quiet

gcloud storage buckets add-iam-policy-binding gs://hexamap-explorer_cloudbuild --member=serviceAccount:h3-build@hexamap-explorer.iam.gserviceaccount.com --role=roles/storage.objectAdmin --quiet
gcloud iam service-accounts add-iam-policy-binding h3-build@hexamap-explorer.iam.gserviceaccount.com --member=serviceAccount:service-62381780549@gcp-sa-cloudbuild.iam.gserviceaccount.com --role=roles/iam.serviceAccountUser --quiet
```

The runtime account gets **no roles at all**. The build account gets exactly the list above: enough to
push an image, deploy, write logs and act as the runtime account, and nothing else.

Then, in order:

1. Point the Cloud Run service at `h3-app-run`.
2. Connect the repository in the console (gotcha 4), then create the trigger. If creating it through
the API fails, use the console (gotcha 7).
3. Set the trigger's service account to the `h3-build` resource name (gotcha 8).
4. Strip every binding from the default Compute account, including `roles/editor` (gotcha 10).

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
| 3 | `startup-cpu-boost` is not implied | Redeploying without `--cpu-boost` silently resets it to false, slowing cold starts on a 584 MB image | `cloudbuild.yaml` passes it explicitly |
| 4 | GitHub **authorize** is not **install** | The console offers to authorize and then reports "The GitHub App is not installed on any of your repositories" | Install at https://github.com/apps/google-cloud-build/installations/new for this repo |
| 5 | No docker or gcloud on this workstation | No local image build is possible at all | Cloud CLI is a portable zip at `C:\Users\bob\Pi\tools\gcloud\google-cloud-sdk`; every build goes through Cloud Build |
| 6 | `build_database.py --upload` needs `gcloud` on PATH | `shutil.which` finds `gcloud.cmd` but `subprocess` cannot launch the bare name | Resolved in code with `shutil.which`, but gcloud still must be on PATH to run it |
| 7 | Trigger writes are rejected while the trigger holds an invalid value | `create`, `patch` and `update` all returned `INVALID_ARGUMENT` while the file filter was stored as one wrong glob. Once a valid trigger existed, `PATCH` succeeded. | If creation through the API fails, create it in the console; edits work afterwards |
| 8 | `--service-account` takes a **resource name** | A bare email fails with `Failed to parse resource name` | Use `projects/PROJECT/serviceAccounts/NAME@PROJECT.iam.gserviceaccount.com` |
| 9 | A custom build account cannot read the default logs bucket | `invalid bucket 62381780549.cloudbuild-logs.googleusercontent.com; service account ... does not have access`. The bucket is Google-owned and its IAM rejects us. | `logsBucket` points at a project-owned bucket where that account has object access |
| 10 | The default build account is now powerless | `gcloud builds submit` without `--service-account` fails after #8 | Always pass the `h3-build` resource name |
| 11 | `roles/artifactregistry.writer` cannot delete anything | The role carries `versions.get`, `versions.list` and `attachments.delete` but **not** `versions.delete`, so a prune step fails with a permission error that `allowFailure` hides as a warning | Grant `roles/artifactregistry.repoAdmin` on the repository itself: `gcloud artifacts repositories add-iam-policy-binding` (#11) |
| 12 | An IAM condition on a project-level binding grants nothing on Artifact Registry | The binding is accepted and appears in the policy, but `artifactregistry.tags.delete` is still denied, because the condition is never evaluated for this service. A conditional grant here is worse than no grant: it looks right in an audit and does nothing | Grant on the repository itself with `gcloud artifacts repositories add-iam-policy-binding` (#11) |
| 13 | `image_summary.digest` is empty in `list`, populated by `describe` | The digest of a listed image is in the `version` field. Asking a listing for `image_summary.digest` returns nothing at all rather than an error, so a script reading it concludes the repository is empty and does nothing | Use `--format='value(version)'` when listing, `image_summary.digest` when describing (#11) |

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
| 2026-12-07 | Dedicated build account `h3-build`, roles kept project-level | Removes the build path from the default account; resource-scoped bindings would be tighter and are deferred | #8 |
| 2026-12-07 | Default Compute account keeps existing, loses every binding | Reversible in seconds, and a future VM cannot inherit rights through it | #8 |
| 2026-12-07 | `roles/editor` removed with the rest | Never granted deliberately, and the broadest binding in the project | #8 |
| 2026-12-07 | Build logs go to `gs://hexamap-explorer_cloudbuild` | A custom build account cannot be granted access to the Google-owned default logs bucket | #8 |
| 2026-12-07 | No local docker build path; `deploy.sh` deleted | Cloud Build is the only builder, so a second build path only created drift. Manual deploys use `gcloud builds submit` | #9 |
| 2026-12-07 | Images pruned to three before the build, four at rest | Storage grew about 500 MB per database rebuild. Running before the build means the retention decision never races a tag pushed seconds ago; keeping three there leaves the live image plus three rollback steps once the build adds its own. The step carries `allowFailure` so housekeeping never reddens a deploy | #11 |
| 2026-12-07 | Prune permission granted on the repository, not project-wide | A project-level binding with an IAM condition is accepted but never grants, so deletion was silently denied. Repository-level IAM scopes the grant exactly and actually works | #11 |

## Verification

```bash
curl -s -o /dev/null -w 'GET /           %{http_code}\n' https://h3-population-app-5ppym6jidq-ew.a.run.app/
curl -s https://h3-population-app-5ppym6jidq-ew.a.run.app/api/stats
```

expect `total_hexagons` around 2.09 million with both resolutions present. The build itself also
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
