# H3 Population Explorer

Interactive web application for exploring global population data using Uber's H3 hexagonal grid system at resolution 4 (~1,770 km² per cell).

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

- **Population Tiers** — Toggle Low / Mid / High density tiles independently. Color-coded: tan → orange → dark red.
- **Stats Bar** — Live tile count, total population, and avg density/km² for the current viewport.
- **Hover Tooltips** — Hover over any hexagon to see population, H3 index, area, and density.
- **Compare Regions** — Draw two rectangles to compare population stats side-by-side. Equal-area hexagons make comparisons fair.
- **URL State** — Map position, zoom, active tiers, and tile limit are encoded in the URL. Share or bookmark any view.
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
| `hex_population.db` | SQLite database with 71,283 H3 hexagons (Kontur Population r4) |
| `static/index.html` | Single-page frontend |
| `static/vendor/` | Vendored Leaflet 1.9.4 + Leaflet.draw 1.0.4 |
| `build_database.py` | Script to rebuild the database |

## API Endpoints

### GET /api/hexagons

Returns GeoJSON for hexagons in the current viewport.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `min_lat`, `max_lat` | Latitude bounds | required |
| `min_lng`, `max_lng` | Longitude bounds | required |
| `min_pop` | Minimum population | `0` |
| `max_pop` | Maximum population | unlimited |
| `limit` | Max hexagons returned (hard cap: 5000) | `5000` |

### GET /api/stats

Returns database-level statistics: total hexagons, populated count, max/min/total population. No parameters.

### GET /api/region_stats

Returns aggregate stats (count, total population, avg density) for a bounding box. Used by Compare Regions.

Same parameters as `/api/hexagons`, no `limit`.

## Rebuilding the Database

```bash
python build_database.py
```

The database will be created in the same directory as the script.

## Data Source

Real-world population data from the [Kontur Population Dataset](https://data.humdata.org/dataset/kontur-population-dataset-22km) (r4, November 2023). Run `build_database.py` to download and rebuild.
