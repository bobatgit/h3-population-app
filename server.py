"""
Flask API server for H3 hexagon population data
Serves tiles based on viewport bounds with filtering
"""

from flask import Flask, jsonify, request, send_from_directory, Response, stream_with_context
from flask_cors import CORS
import sqlite3
import json
import h3
import os
import threading

# Auto-detect paths relative to this script's location
APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, 'static')
DB_PATH = os.path.join(APP_DIR, 'hex_population.db')

app = Flask(__name__, static_folder=STATIC_DIR)
CORS(app)

# Average H3 cell area in km² by resolution
H3_CELL_AREA_KM2 = {
    4: 1770.3,
    6: 36.13,
}

# Hard cap on streaming response — prevents OOM on Cloud Run (512 MB limit).
# R6 global coverage is ~1.3 GB; cap at 200K rows (~150 MB) and return a truncation sentinel.
TILE_STREAM_LIMIT = 200_000

# Limit concurrent full-dataset streams to prevent OOM on Cloud Run (512 MB limit).
# R6 at ~30 MB/stream × 2 concurrent = 60 MB; safe headroom below the 512 MB cap.
_full_dataset_semaphore = threading.Semaphore(2)


def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def h3_to_geojson(h3_index):
    """Convert H3 index to GeoJSON polygon coordinates, handling antimeridian"""
    coords = h3.cell_to_boundary(h3_index)
    # Convert to [lng, lat] format for GeoJSON
    geojson_coords = [[c[1], c[0]] for c in coords]
    
    # Check if polygon crosses antimeridian (large longitude span)
    lngs = [c[0] for c in geojson_coords]
    if max(lngs) - min(lngs) > 180:
        # Normalize longitudes to avoid crossing - shift negative to positive
        geojson_coords = [
            [lng + 360 if lng < 0 else lng, lat] 
            for lng, lat in geojson_coords
        ]
    
    geojson_coords.append(geojson_coords[0])  # Close polygon
    return geojson_coords


@app.route('/')
def index():
    """Serve the main HTML page"""
    return send_from_directory(STATIC_DIR, 'index.html')


@app.route('/api/stats')
def get_stats():
    """Get database statistics

    Population figures are reported on one basis: the resolution whose total is
    the largest, ties going to the finer grid. Each resolution partitions the
    same population, so summing across them reports every person once per
    resolution. See issue #7.
    """
    conn = get_db()
    try:
        c = conn.cursor()

        c.execute("SELECT COUNT(*) FROM hexagons")
        total = c.fetchone()[0]

        c.execute("SELECT COUNT(*) FROM hexagons WHERE population > 0")
        populated = c.fetchone()[0]

        c.execute(
            "SELECT resolution, COUNT(*), SUM(population), MAX(population) "
            "FROM hexagons GROUP BY resolution"
        )
        rows = c.fetchall()
        by_resolution = {row[0]: row[1] for row in rows}
        population_by_resolution = {row[0]: row[2] or 0 for row in rows}

        if rows:
            basis = max(rows, key=lambda row: (row[2] or 0, row[0]))
            basis_resolution = basis[0]
            max_pop = basis[3] or 0
            c.execute(
                "SELECT MIN(population) FROM hexagons "
                "WHERE population > 0 AND resolution = ?",
                (basis_resolution,),
            )
            min_pop = c.fetchone()[0] or 0
        else:
            basis_resolution = None
            max_pop = 0
            min_pop = 0
    finally:
        conn.close()

    return jsonify({
        'total_hexagons': total,
        'populated_hexagons': populated,
        'max_population': max_pop,
        'min_population': min_pop,
        'total_population': population_by_resolution.get(basis_resolution, 0),
        'population_by_resolution': population_by_resolution,
        'reporting_resolution': basis_resolution,
        'by_resolution': by_resolution,
        'available_resolutions': sorted(by_resolution.keys()),
    })


@app.route('/api/region_stats')
def get_region_stats():
    """Get aggregate stats for a bounding box (no row limit) — used by comparison card"""
    try:
        min_lat = float(request.args.get('min_lat', -90))
        max_lat = float(request.args.get('max_lat', 90))
        min_lng = float(request.args.get('min_lng', -180))
        max_lng = float(request.args.get('max_lng', 180))
        min_pop = int(request.args.get('min_pop', 0))
        max_pop = int(request.args.get('max_pop', 999999999))
        resolution = int(request.args.get('resolution', 4))
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid parameter value'}), 400

    if not (-90 <= min_lat <= 90 and -90 <= max_lat <= 90):
        return jsonify({'error': 'lat out of range [-90, 90]'}), 400
    if not (-180 <= min_lng <= 180 and -180 <= max_lng <= 180):
        return jsonify({'error': 'lng out of range [-180, 180]'}), 400
    if resolution not in H3_CELL_AREA_KM2:
        return jsonify({'error': f'Unsupported resolution: {resolution}'}), 400

    cell_area = H3_CELL_AREA_KM2[resolution]

    crosses_antimeridian = min_lng > max_lng

    # Tier thresholds must match the TIERS constant in static/index.html:
    #   low: 1–99,999  |  mid: 100,000–999,999  |  high: 1,000,000+
    tier_sql = (
        "COUNT(CASE WHEN population >= 1 AND population < 100000 THEN 1 END) AS low_count,"
        "COUNT(CASE WHEN population >= 100000 AND population < 1000000 THEN 1 END) AS mid_count,"
        "COUNT(CASE WHEN population >= 1000000 THEN 1 END) AS high_count"
    )

    conn = get_db()
    try:
        c = conn.cursor()
        if crosses_antimeridian:
            query = f"""
                SELECT COUNT(*) AS count, COALESCE(SUM(population), 0) AS total_pop, {tier_sql}
                FROM hexagons
                WHERE resolution = ?
                  AND max_lat >= ? AND min_lat <= ?
                  AND ((lng >= ? AND lng <= 180) OR (lng >= -180 AND lng <= ?))
                  AND population >= ? AND population <= ?
            """
            c.execute(query, (resolution, min_lat, max_lat, min_lng, max_lng, min_pop, max_pop))
        else:
            query = f"""
                SELECT COUNT(*) AS count, COALESCE(SUM(population), 0) AS total_pop, {tier_sql}
                FROM hexagons
                WHERE resolution = ?
                  AND max_lat >= ? AND min_lat <= ?
                  AND max_lng >= ? AND min_lng <= ?
                  AND population >= ? AND population <= ?
            """
            c.execute(query, (resolution, min_lat, max_lat, min_lng, max_lng, min_pop, max_pop))
        row = c.fetchone()
    finally:
        conn.close()

    count      = row['count']      or 0
    total_pop  = row['total_pop']  or 0
    low_count  = row['low_count']  or 0
    mid_count  = row['mid_count']  or 0
    high_count = row['high_count'] or 0
    total_area_km2 = round(count * cell_area, 1)
    avg_density = round(total_pop / total_area_km2, 1) if total_area_km2 > 0 else 0

    return jsonify({
        'count': count,
        'total_population': total_pop,
        'total_area_km2': total_area_km2,
        'avg_density': avg_density,
        'tier_counts': {'low': low_count, 'mid': mid_count, 'high': high_count},
    })


@app.route('/api/hexagons')
def get_hexagons():
    """
    Stream hexagons within bounding box as NDJSON (one GeoJSON feature per line).

    Query params:
    - min_lat, max_lat, min_lng, max_lng: bounding box
    - min_pop: minimum population filter (default 0)
    - max_pop: maximum population filter (default unlimited)
    - resolution: H3 resolution to query (default 4)
    """
    try:
        min_lat    = float(request.args.get('min_lat', -90))
        max_lat    = float(request.args.get('max_lat', 90))
        min_lng    = float(request.args.get('min_lng', -180))
        max_lng    = float(request.args.get('max_lng', 180))
        min_pop    = int(request.args.get('min_pop', 0))
        max_pop    = int(request.args.get('max_pop', 999999999))
        resolution = int(request.args.get('resolution', 4))
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid parameter value'}), 400

    if not (-90 <= min_lat <= 90 and -90 <= max_lat <= 90):
        return jsonify({'error': 'lat out of range [-90, 90]'}), 400
    if not (-180 <= min_lng <= 180 and -180 <= max_lng <= 180):
        return jsonify({'error': 'lng out of range [-180, 180]'}), 400
    if resolution not in H3_CELL_AREA_KM2:
        return jsonify({'error': f'Unsupported resolution: {resolution}'}), 400

    cell_area            = H3_CELL_AREA_KM2[resolution]
    crosses_antimeridian = min_lng > max_lng

    if crosses_antimeridian:
        query  = """
            SELECT h3_index, population, lat, lng
            FROM hexagons
            WHERE resolution = ?
              AND max_lat >= ? AND min_lat <= ?
              AND ((lng >= ? AND lng <= 180) OR (lng >= -180 AND lng <= ?))
              AND population >= ? AND population <= ?
            LIMIT ?
        """
        params = (resolution, min_lat, max_lat, min_lng, max_lng, min_pop, max_pop, TILE_STREAM_LIMIT + 1)
    else:
        query  = """
            SELECT h3_index, population, lat, lng
            FROM hexagons
            WHERE resolution = ?
              AND max_lat >= ? AND min_lat <= ?
              AND max_lng >= ? AND min_lng <= ?
              AND population >= ? AND population <= ?
            LIMIT ?
        """
        params = (resolution, min_lat, max_lat, min_lng, max_lng, min_pop, max_pop, TILE_STREAM_LIMIT + 1)

    def generate():
        conn = get_db()
        try:
            c = conn.cursor()
            c.execute(query, params)
            count = 0
            truncated = False
            for row in c:
                if count >= TILE_STREAM_LIMIT:
                    truncated = True
                    break
                coords  = h3_to_geojson(row['h3_index'])
                feature = {
                    'type': 'Feature',
                    'geometry': {'type': 'Polygon', 'coordinates': [coords]},
                    'properties': {
                        'h3_index':     row['h3_index'],
                        'population':   row['population'],
                        'lat':          row['lat'],
                        'lng':          row['lng'],
                        'cell_area_km2': cell_area,
                    }
                }
                yield json.dumps(feature, separators=(',', ':')) + '\n'
                count += 1
            # Terminal sentinel — client uses _meta.truncated to detect the cap
            yield json.dumps({'_meta': {'total': count, 'truncated': truncated}}) + '\n'
        finally:
            conn.close()

    return Response(stream_with_context(generate()), content_type='application/x-ndjson')


@app.route('/api/full_dataset')
def get_full_dataset():
    """
    Stream the complete dataset for a given resolution as compact NDJSON.

    First line: {"_meta": {"total": N, "resolution": R}}
    Subsequent lines: {"h3": "...", "pop": N}

    No bounding-box filter — returns every row. Flush every 1000 rows to
    avoid buffering the full dataset in memory or triggering client timeouts.
    """
    try:
        resolution = int(request.args.get('resolution', 4))
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid parameter value'}), 400

    if resolution not in H3_CELL_AREA_KM2:
        return jsonify({'error': f'Unsupported resolution: {resolution}'}), 400

    if not _full_dataset_semaphore.acquire(blocking=False):
        return jsonify({'error': 'Too many concurrent dataset streams — try again shortly'}), 429

    def generate():
        conn = get_db()
        try:
            c = conn.cursor()
            c.execute('BEGIN DEFERRED')
            c.execute(
                'SELECT COUNT(*) FROM hexagons WHERE resolution = ?',
                (resolution,)
            )
            total = c.fetchone()[0]
            yield json.dumps({'_meta': {'total': total, 'resolution': resolution}}) + '\n'

            c.execute(
                'SELECT h3_index, population FROM hexagons WHERE resolution = ?',
                (resolution,)
            )
            count = 0
            for row in c:
                yield json.dumps({'h3': row['h3_index'], 'pop': row['population']},
                                 separators=(',', ':')) + '\n'
                count += 1
                if count % 1000 == 0:
                    pass  # Flask + gthread flushes per yield naturally
            yield json.dumps({'_done': True}) + '\n'
        finally:
            conn.close()
            _full_dataset_semaphore.release()

    return Response(stream_with_context(generate()), content_type='application/x-ndjson')


if __name__ == '__main__':
    print(f"App directory: {APP_DIR}")
    print(f"Static folder: {STATIC_DIR}")
    print(f"Database path: {DB_PATH}")
    print()
    
    if not os.path.exists(DB_PATH):
        print(f"ERROR: Database not found at {DB_PATH}")
        print("Run build_database.py first to create the database.")
        exit(1)
    
    print("Starting server at http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)
