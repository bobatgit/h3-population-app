# H3 Population Explorer

Interactive web application for exploring global population data using Uber's H3 hexagonal grid system. Supports two resolutions: R4 (~1,770 km² per cell) for regional overviews and R6 (~36 km² per cell) for city-level detail.

## Quick Start

```bash
# Install dependencies
pip install flask flask-cors h3

# Run the server
python server.py
```

Then open http://localhost:5000 in your browser.

**Note:** The application auto-detects its installation directory. You can run `server.py` from anywhere.

## Features

- **Dual Resolution** — Switch between R4 (regional) and R6 (city-level) via pill buttons. Cell area, stats, and CSV export all update automatically.
- **Population Tiers** — Toggle Low / Mid / High density tiles independently. Color-coded: tan → orange → dark red.
- **Stats Bar** — Live tile count, total population, and avg density/km² for the current viewport.
- **Hover Tooltips** — Hover over any hexagon to see population, H3 index, area, and density.
- **Compare Regions** — Draw two rectangles to compare population stats side-by-side. Equal-area hexagons make comparisons fair.
- **URL State** — Map position, zoom, active tiers, resolution, and tile limit are encoded in the URL. Share or bookmark any view.
- **CSV Export** — Download all visible hexagons with h3_index, population, lat/lng, area, and density columns.
- **Offline-ready** — Leaflet and Leaflet.draw are vendored locally (`static/vendor/`). Works without internet.
- **Mobile** — Collapse/expand control panel via hamburger toggle on narrow viewports.

## Population Tiers

| Tier | Range | Color |
|------|-------|-------|
| Low | 1 – 99,999 | `#f0c080` |
| Mid | 100,000 – 999,999 | `#d06020` |
| High | 1,000,000+ | `#8b1a1a` |

## Files

| File | Description |
|------|-------------|
| `server.py` | Flask API server |
| `hex_population.db` | SQLite database — 71,283 R4 hexagons + 2,016,971 R6 hexagons (Kontur Population, Nov 2023) |
| `static/index.html` | Single-page frontend |
| `static/vendor/` | Vendored Leaflet 1.9.4 + Leaflet.draw 1.0.4 |
| `build_database.py` | Script to rebuild the database (downloads R4 + R6 from Kontur) |

## API Endpoints

### GET /api/hexagons

Returns GeoJSON for hexagons in the current viewport.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `min_lat`, `max_lat` | Latitude bounds | required |
| `min_lng`, `max_lng` | Longitude bounds | required |
| `resolution` | H3 resolution to query (`4` or `6`) | `4` |
| `min_pop` | Minimum population | `0` |
| `max_pop` | Maximum population | unlimited |
| `limit` | Max hexagons returned (hard cap: 5000) | `5000` |

### GET /api/stats

Returns database-level statistics: total hexagons, populated count, max/min/total population, and counts by resolution. No parameters.

### GET /api/region_stats

Returns aggregate stats (count, total population, avg density) for a bounding box. Used by Compare Regions.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `min_lat`, `max_lat` | Latitude bounds | required |
| `min_lng`, `max_lng` | Longitude bounds | required |
| `resolution` | H3 resolution to query (`4` or `6`) | `4` |
| `min_pop` | Minimum population | `0` |
| `max_pop` | Maximum population | unlimited |

## Rebuilding the Database

```bash
python build_database.py
```

Downloads and imports both R4 and R6 Kontur datasets. The database will be created in the same directory as the script.

## Data Source

Real-world population data from the [Kontur Population Dataset](https://data.humdata.org/dataset/kontur-population-dataset-22km) (November 2023). Both R4 and R6 resolutions are imported. Run `build_database.py` to download and rebuild.
