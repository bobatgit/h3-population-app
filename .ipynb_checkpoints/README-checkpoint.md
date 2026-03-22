# H3 Population Explorer

Interactive web application for exploring global population data using Uber's H3 hexagonal grid system.

## Quick Start

```bash
# Install dependencies
pip install flask flask-cors h3

# Run the server
python server.py
```

Then open http://localhost:5000 in your browser.

## Features

- **SQLite Database**: All 288,122 H3 hexagons stored locally with spatial indexing
- **Dynamic Tile Loading**: Only loads hexagons in current viewport
- **Population Filter**: Slider to filter by min/max population
- **Tile Limit**: Control how many tiles to load (0-2000)
- **Real-time Updates**: Map updates as you pan/zoom

## Files

| File | Description |
|------|-------------|
| `server.py` | Flask API server |
| `hex_population.db` | SQLite database (56MB) |
| `static/index.html` | Frontend interface |
| `build_database.py` | Script to rebuild database |

## API Endpoints

### GET /api/stats
Returns database statistics (total hexagons, max population, etc.)

### GET /api/hexagons
Returns GeoJSON features for hexagons in viewport.

Query parameters:
- `min_lat`, `max_lat`, `min_lng`, `max_lng`: Bounding box
- `min_pop`: Minimum population filter (default: 0)
- `max_pop`: Maximum population filter (default: unlimited)
- `limit`: Max hexagons to return (default: 1000, max: 2000)

## Data Source

Demo data based on major world cities and regional population densities.
For real data, use the [Kontur Population Dataset](https://data.humdata.org/dataset/kontur-population-dataset-22km).
