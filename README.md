# H3 Population Explorer

Interactive web app for exploring global population density using Uber's H3 hexagonal grid and Kontur's dataset. Supports R4 (~1,770 km²/cell) for regional overviews and R6 (~36 km²/cell) for city-level detail. Tiles are coloured by **density (pop/km²)**, not raw population, so the same geography shows the same colour at both zoom levels.

Source for the Kontur dataset can be found here: https://www.kontur.io/datasets/population-dataset/

Deployed on Cloud Run: service `h3-population-app` in project `hexamap-explorer` (europe-west1).

Public URL: https://h3-population-app-5ppym6jidq-ew.a.run.app/ (also https://h3-population-app-62381780549.europe-west1.run.app/)

## Quick Start

```bash
python -m venv .venv

# Windows
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe server.py

# macOS / Linux
source .venv/bin/activate && pip install -r requirements.txt
python server.py
```

Open http://localhost:5000.

Local installs only - never install into the system interpreter. The server exits
immediately if `hex_population.db` is missing; build it first (see **Rebuilding the Database**).

## Features

- **Client-Side Preload** — R4 (~71K tiles, ~4 MB) loads fully on page load; R6 (~2M tiles, ~30 MB) loads on first selection. Post-preload, all pan/zoom/filter interactions are instant with zero API calls.
- **R6 Zoom Gate** — R6 is only available at zoom 8+. Zooming out auto-switches to R4 with a toast; zooming back in auto-restores R6 if the user had it active.
- **7 Density Bands** — Tiles coloured by pop/km², split across 7 toggleable bands (d1–d7): very sparse → urban core. Zoom-invariant across R4/R6.
- **NDJSON Streaming** — Tiles stream in as they load (no page freeze). Hard cap: 200K tiles per viewport request to prevent OOM; full dataset uses `/api/full_dataset` with no cap.
- **Session Tile Cache** — Up to 150K tiles cached client-side (FIFO eviction) for pre-preload fallback.
- **Region History** — Draw rectangles on the map to save up to 10 named regions. Each gets a colour swatch and a density histogram.
- **Compare Card** — Check exactly 2 regions to open a side-by-side comparison: tile count, total population, area, avg density, and per-band histogram.
- **Tile Popups** — Click any hexagon for H3 index, population, density chip, band, and resolution.
- **Stats Bar** — Live viewport summary: tile count, total population, avg density/km².
- **URL State** — Map position, zoom, resolution, and active density bands are encoded in the URL. Bookmark or share any view.
- **CSV Export** — Downloads all tiles for the active resolution (full dataset when preloaded, visible viewport otherwise).
- **Vendored assets** - Leaflet, Leaflet.draw and h3-js are served from the repository, not a CDN. Basemap tiles are the only runtime request to a third party.
- **Mobile** — Sidebar collapses behind a hamburger toggle on narrow viewports.

## Density Bands

Colours are keyed to **density (pop/km²)** — zoom-invariant across R4 and R6.

| Band | Range (pop/km²) | Colour |
|------|-----------------|--------|
| d1 | ≤ 9 | `#c8b890` |
| d2 | 10 – 99 | `#f0c080` |
| d3 | 100 – 499 | `#e09840` |
| d4 | 500 – 999 | `#d06020` |
| d5 | 1,000 – 4,999 | `#b84010` |
| d6 | 5,000 – 9,999 | `#982010` |
| d7 | ≥ 10,000 | `#8b1a1a` |

## Issue Tracking

Every unit of work starts as a GitHub issue. Three kinds, and nothing else:

| Kind | Meaning | Form |
|------|---------|------|
| **BUG** | Something does not work at all, or breaks when being used. | Strict - every field required |
| **DEFECT** | Works, but not as intended by the needs, specification or criteria. | Strict - must cite the intended behaviour |
| **FEATURE** | Something that does not exist yet. | Light - need and outcome, then grilling |

File through the GitHub forms in `.github/ISSUE_TEMPLATE/`, or from the terminal:

```bash
python tools/issues.py create --kind bug --title "R6 map stays blank" --severity S2 --area frontend --body-file report.md
python tools/issues.py list --kind bug
python tools/issues.py grill 15 --body-file decisions.md
```

Write commands need `GITHUB_TOKEN` (or `GH_TOKEN`) with `repo` scope. The token is read from `GITHUB_TOKEN`/`GH_TOKEN`, or from a gitignored `.env` file. It is never committed. Use `--dry-run` to preview the payload without a token.

Labels: `kind:*`, `area:*`, `sev:S1`-`sev:S4`, and `needs-grilling`. Create them once with `python tools/issues.py labels sync`.

A FEATURE keeps `needs-grilling` until the decisions are recorded as a comment on the issue. The full protocol is in `AGENTS.md`.


## Files

| File | Description |
|------|-------------|
| `server.py` | Flask API server |
| `hex_population.db` | SQLite — 71,283 R4 hexagons + 2,016,971 R6 hexagons (Kontur Population, Nov 2023) |
| `static/index.html` | Single-page frontend |
| `static/vendor/` | Vendored Leaflet 1.9.4 + Leaflet.draw 1.0.4 + h3-js 4.1.0 (UMD) |
| `build_database.py` | Rebuild the database from Kontur source data |
| `deploy_gcp/` | Dockerfile, Cloud Build config and runbook (`deploy_gcp/README.md`) |
| `DESIGN.md` | Design system — colours, typography, spacing, component patterns |
| `.github/ISSUE_TEMPLATE/` | Issue forms for BUG, DEFECT and FEATURE |
| `.github/labels.json` | Label taxonomy - source of truth for `issues.py labels sync` |
| `tools/issues.py` | Issue tracking CLI - create, list, grill, triage, close |
| `AGENTS.md` | Working agreement - issues first, traceability, definition of done |

## API

### GET /api/full_dataset

Streams the complete dataset for a given resolution as compact NDJSON. No bounding-box filter — returns every row. Used by the client-side preload.

- First line: `{"_meta": {"total": N, "resolution": R}}`
- Data lines: `{"h3": "...", "pop": N}`
- Final line: `{"_done": true}` — confirms the stream completed without truncation
- Returns **429** if two concurrent full-dataset streams are already active (Cloud Run OOM guard)

| Parameter | Description | Default |
|-----------|-------------|---------|
| `resolution` | `4` or `6` | `4` |

### GET /api/hexagons

Streams hexagons for a bounding box as **NDJSON** (one GeoJSON Feature per line). The final line is a metadata sentinel: `{"_meta": {"total": N, "truncated": false}}`. `truncated: true` means the 200K cap was hit — zoom in for full detail.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `min_lat`, `max_lat` | Latitude bounds | `-90` / `90` |
| `min_lng`, `max_lng` | Longitude bounds | `-180` / `180` |
| `resolution` | `4` or `6` | `4` |
| `min_pop`, `max_pop` | Population filter | `0` / unlimited |

### GET /api/region_stats

Aggregate stats for a bounding box — used by the Compare card.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `min_lat`, `max_lat`, `min_lng`, `max_lng` | Bounding box | required |
| `resolution` | `4` or `6` | `4` |
| `min_pop`, `max_pop` | Population filter | `0` / unlimited |

Returns: `count`, `total_population`, `total_area_km2`, `avg_density`, `tier_counts`.

### GET /api/stats

Database-level summary: total hexagons, populated count, max/min/total population, counts by resolution. No parameters.

Population figures are reported on one basis, so the same people are never counted twice. The basis is the resolution with the largest total, ties going to the finer grid. `reporting_resolution` names it, `population_by_resolution` gives each resolution's own total, and `max_population` and `min_population` are the extremes within that basis. `total_hexagons`, `populated_hexagons` and `by_resolution` are counts of rows, so they span every resolution present.

## Rebuilding the Database

```bash
python build_database.py
```

Downloads and imports R4 + R6 Kontur datasets into `hex_population.db`.

Publish the result to the bucket that deploys read from:

```bash
python build_database.py --upload --bucket h3-population-app-data
```

## Deployment

Live at https://h3-population-app-5ppym6jidq-ew.a.run.app/ .

A push to `master` builds and deploys automatically through Cloud Build, filtered to the paths that affect the running service (`server.py`, `requirements.txt`, `static/**`, `deploy_gcp/**`). The database is downloaded from a GCS bucket during the image build, so it never enters git.

Shipped-code changes are deployed and verified on the public URL before their issue is closed. Manual deploy, rollback and the one-time GCP setup are in `deploy_gcp/README.md`.

## Data Source

[Kontur Population Dataset](https://data.humdata.org/dataset/kontur-population-dataset-22km) (November 2023). R4 and R6 resolutions.

## Attribution

Basemap tiles come from [OpenStreetMap](https://www.openstreetmap.org/), (c) OpenStreetMap contributors, under the [Open Database License](https://www.openstreetmap.org/copyright). The map displays this attribution and must keep displaying it.

Tile requests follow the [OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/). This app is low traffic. If load ever grows, move to a provider with a service agreement rather than add load to the OSM project.

