# Working agreement - issues first

This repository is run by a Product Owner (human) and an AI Lead Developer (agent, you).
The Product Owner decides *what* and *why*. The AI Lead Developer decides *how* and does the work.

This document is binding for both. `DESIGN.md` is binding for anything visual.

## Non-negotiables

1. **Every unit of work starts as a GitHub issue.** No exception for typos, chores or "quick fixes". A one-line issue takes twenty seconds; an untracked change is invisible forever.
2. **The issue exists before the work starts**, not after. If a request arrives without an issue, the agent's first action is to create one and report its number.
3. **One issue, one coherent change.** If a fix grows into a rewrite, stop and file what the rewrite actually is.
4. **No issue is closed without evidence** in a comment: a passing check, a screenshot, a query result, or a commit hash.
5. **Local installs only.** Never install a package into the system interpreter. Use the repo virtual environment.

## The three kinds

The Product Owner's definitions are canonical. Do not reinterpret them.

| Kind | Definition (verbatim) | Test |
|---|---|---|
| **BUG** | Something does not work at all or breaks when being used. | Can the user complete the action? If no, it is a BUG. |
| **DEFECT** | Something does not work as *intended*, given the user needs, specifications, or other criteria that define what it should be doing. | It works, but the result disagrees with a stated intention. |
| **FEATURE** | Something that does not exist yet. | The capability is absent, not broken. |

Choose in this order:

1. Does it fail outright or break mid-use? -> **BUG**
2. Does it produce a result that contradicts a need, spec or design rule? -> **DEFECT**
3. Does the capability not exist? -> **FEATURE**

A DEFECT without a cited source of intent is only an opinion. The form requires one, and will not submit without it.

## Severity

Severity exists to order work, nothing more. It applies to BUG and DEFECT only; features are ordered by grilling outcome.

| Label | Meaning | Work order |
|---|---|---|
| `sev:S1` | App unusable or crashes | Immediately, before anything else |
| `sev:S2` | Major function broken, no workaround | Next |
| `sev:S3` | Degraded behaviour, a workaround exists | After S1 and S2 |
| `sev:S4` | Cosmetic or edge case | Last, batch with related work |

At equal severity, BUGs come before DEFECTs. A wrong number always outranks a wrong colour.

## Labels

Four groups. Nothing else - resist adding more.

| Group | Values |
|---|---|
| Kind | `kind:bug`, `kind:defect`, `kind:feature` |
| Area | `area:backend`, `area:frontend`, `area:data`, `area:design`, `area:deploy`, `area:docs` |
| Severity | `sev:S1`, `sev:S2`, `sev:S3`, `sev:S4` |
| Gate | `needs-grilling` |

The source of truth is `.github/labels.json`. Apply it with `python tools/issues.py labels sync`.

Web-filed issues carry only their kind label. Run `python tools/issues.py triage` to read the form answers and apply the matching `sev:` and `area:` labels.

## Lifecycle

```
BUG / DEFECT      open -> triage -> in progress -> verified -> closed
FEATURE           open + needs-grilling -> grilled -> in progress -> closed
```

A FEATURE cannot leave `needs-grilling` until a grilling record is committed as a comment on the issue. That comment is the log of why the work looks the way it does.

## Grilling a FEATURE

Filing is deliberately cheap. Grilling is where the real decisions happen, and it is a dialogue between the Product Owner and the AI Lead Developer.

A grilling record must state:

1. **Decisions** - numbered, each one a choice that was made, with the reason.
2. **Scope** - what is built.
3. **Non-goals** - what is explicitly not built.
4. **Acceptance criteria** - testable statements.
5. **Open questions** - must be empty before the gate is released. If one remains, the feature is not ready.

Record it, which posts the comment and removes the label in one step:

```bash
python tools/issues.py grill 15 --body-file decisions.md
```

The Product Owner always confirms the decisions. The agent must not release its own gate on a feature the Product Owner has not seen.

## Code traceability

Every commit names its issue. Every pull request closes it.

| Prefix | Use |
|---|---|
| `fix(#12):` | BUG and DEFECT |
| `feat(#15):` | FEATURE |
| `docs(#18):` | Documentation, including DESIGN.md and README |
| `refactor(#19):` | Behaviour-preserving change |
| `test(#20):` | Test-only change |
| `chore(#21):` | Build, tooling, deployment |

The pull request body must contain `Fixes #12` so GitHub closes the issue on merge.

An issue number in a commit that does not exist, or belongs to a closed unrelated issue, is worse than no number. Check with `python tools/issues.py show 12`.

## Deploying

A change to `server.py`, `requirements.txt`, `static/**` or `deploy_gcp/**` is not done until it runs in production.

1. Commit and push to `master`. Cloud Build deploys automatically via `deploy_gcp/cloudbuild.yaml`.
2. Or deploy by hand with `gcloud builds submit` against `deploy_gcp/cloudbuild.yaml`, passing the `h3-build` service account. Cloud Build is the only builder; there is no local docker path.
3. The script smoke-tests `/` and `/api/stats`, then prints an evidence line.
4. Paste that output into `python tools/issues.py close`, then close the issue.

Documentation-only changes do not need a deploy. Never close a shipped-code issue on the strength of a local test alone. The runbook, including rollback and one-time setup, is `deploy_gcp/README.md`.

## Definition of done

| Kind | Done means |
|---|---|
| BUG | The reproduction steps no longer fail. Before/after evidence is in the issue. Nothing else regressed. |
| DEFECT | Every acceptance criterion on the issue is verified. If the intention itself changed, the source document was updated and the change noted. |
| FEATURE | The grilling record exists and every decision is implemented. Acceptance criteria verified. Documentation updated where behaviour or design changed. |

## Environment rules

- Python lives in `.venv/`. Use `.venv/Scripts/python.exe` on Windows.
- Never run a root or system-wide install, for any language or tool. If a tool needs to be installed, it goes into the venv or a user-local path agreed with the Product Owner.
- `hex_population.db` is not in the repo. `server.py` refuses to start without it; `build_database.py` creates it from the Kontur datasets.
- Check `DESIGN.md` before any visual change. Off-palette colours and non-system fonts are defects, not preferences.

## Command reference

| Task | Command |
|---|---|
| Create an issue | `python tools/issues.py create --kind bug --title "..." --severity S2 --area frontend --body-file report.md` |
| List open work | `python tools/issues.py list` |
| List by kind | `python tools/issues.py list --kind bug` |
| Read one issue | `python tools/issues.py show 12` |
| Comment | `python tools/issues.py comment 12 --body "..."` |
| Record grilling | `python tools/issues.py grill 15 --body-file decisions.md` |
| Apply form labels | `python tools/issues.py triage` |
| Close with evidence | `python tools/issues.py close 12 --body "Verified: ..."` |
| Sync labels | `python tools/issues.py labels sync` |
| Preview without a token | add `--dry-run` to `create`, `comment`, `close`, `grill`, `triage`, `labels sync` |

Write commands need `GITHUB_TOKEN` (or `GH_TOKEN`) with `repo` scope. The token is read from `GITHUB_TOKEN`/`GH_TOKEN`, or from a gitignored `.env` file. It is never committed.

## Keeping the record true

Standing facts about infrastructure - resources, names, regions, trigger settings, cost assumptions - live in `deploy_gcp/README.md`. That file is the project's memory.

A change that alters any of those facts must update that file in the same commit. A fact that exists only in a chat, a browser console, or someone's head is already lost.

| Question | File |
|---|---|
| What does the product do | `README.md` |
| What exists in Google Cloud, and how to check it | `deploy_gcp/README.md` |
| How should anything look | `DESIGN.md` |
| What must happen before an issue closes | `AGENTS.md` (this file) |
| Why a thing is the way it is | The GitHub issue named in the decisions log |
