# H3 Population Explorer

Interactive web app for exploring global population density using Uber's H3 hexagonal grid and Kontur's dataset. Supports R4 (~1,770 km²/cell) for regional overviews and R6 (~36 km²/cell) for city-level detail. Tiles are coloured by **density (pop/km²)**, not raw population, so the same geography shows the same colour at both zoom levels.

Source for the Kontur dataset can be found here: https://www.kontur.io/datasets/population-dataset/

Deployed on Cloud Run: `hexamap-explorer` (europe-west1).

## Quick Start

```bash
pip install flask flask-cors h3
python server.py
```

Open http://localhost:5000.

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
- **Offline-ready** — Leaflet, Leaflet.draw, and h3-js are vendored locally. No CDN required.
- **Mobile** — Sidebar collapses behind a hamburger toggle on narrow viewports.

## Density Bands

Colours are keyed to **density (pop/km²)** — zoom-invariant across R4 and R6.

| Band | Range (pop/km²) | Colour |
|------|-----------------|--------|
| d1 | < 9 | `#c8b890` |
| d2 | 10 – 99 | `#f0c080` |
| d3 | 100 – 499 | `#e09840` |
| d4 | 500 – 999 | `#d06020` |
| d5 | 1,000 – 4,999 | `#b84010` |
| d6 | 5,000 – 10,000 | `#982010` |
| d7 | > 10,000 | `#8b1a1a` |

## Files

| File | Description |
|------|-------------|
| `server.py` | Flask API server |
| `hex_population.db` | SQLite — 71,283 R4 hexagons + 2,016,971 R6 hexagons (Kontur Population, Nov 2023) |
| `static/index.html` | Single-page frontend |
| `static/vendor/` | Vendored Leaflet 1.9.4 + Leaflet.draw 1.0.4 + h3-js 4.1.0 (UMD) |
| `build_database.py` | Rebuild the database from Kontur source data |
| `Dockerfile` | Container build for Cloud Run — gunicorn gthread workers (2×4 threads) |
| `deploy.sh` | Cloud Run deployment script |
| `DESIGN.md` | Design system — colours, typography, spacing, component patterns |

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

## Rebuilding the Database

```bash
python build_database.py
```

Downloads and imports R4 + R6 Kontur datasets into `hex_population.db`.

## Data Source

[Kontur Population Dataset](https://data.humdata.org/dataset/kontur-population-dataset-22km) (November 2023). R4 and R6 resolutions.
