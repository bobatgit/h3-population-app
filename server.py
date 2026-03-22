"""
Flask API server for H3 hexagon population data
Serves tiles based on viewport bounds with filtering
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import sqlite3
import h3
import os

# Auto-detect paths relative to this script's location
APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, 'static')
DB_PATH = os.path.join(APP_DIR, 'hex_population.db')

app = Flask(__name__, static_folder=STATIC_DIR)
CORS(app)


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
    """Get database statistics"""
    conn = get_db()
    c = conn.cursor()
    
    c.execute("SELECT COUNT(*) FROM hexagons")
    total = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM hexagons WHERE population > 0")
    populated = c.fetchone()[0]
    
    c.execute("SELECT MAX(population) FROM hexagons")
    max_pop = c.fetchone()[0]
    
    c.execute("SELECT MIN(population) FROM hexagons WHERE population > 0")
    min_pop = c.fetchone()[0] or 0
    
    c.execute("SELECT SUM(population) FROM hexagons")
    total_pop = c.fetchone()[0]
    
    conn.close()
    
    return jsonify({
        'total_hexagons': total,
        'populated_hexagons': populated,
        'max_population': max_pop,
        'min_population': min_pop,
        'total_population': total_pop
    })


@app.route('/api/hexagons')
def get_hexagons():
    """
    Get hexagons within bounding box with filters
    
    Query params:
    - min_lat, max_lat, min_lng, max_lng: bounding box
    - min_pop: minimum population filter (default 0)
    - max_pop: maximum population filter (default unlimited)
    - limit: max number of hexagons to return (default 1000)
    """
    # Get bbox from query params
    min_lat = float(request.args.get('min_lat', -90))
    max_lat = float(request.args.get('max_lat', 90))
    min_lng = float(request.args.get('min_lng', -180))
    max_lng = float(request.args.get('max_lng', 180))
    
    # Get filters
    min_pop = int(request.args.get('min_pop', 0))
    max_pop = int(request.args.get('max_pop', 999999999))
    limit = int(request.args.get('limit', 1000))
    limit = min(limit, 2000)  # Cap at 2000
    
    conn = get_db()
    c = conn.cursor()
    
    # Check if query crosses antimeridian
    crosses_antimeridian = min_lng > max_lng
    
    if crosses_antimeridian:
        # Query in two parts: min_lng to 180 and -180 to max_lng
        query = """
            SELECT h3_index, population, lat, lng
            FROM hexagons
            WHERE max_lat >= ? AND min_lat <= ?
              AND ((lng >= ? AND lng <= 180) OR (lng >= -180 AND lng <= ?))
              AND population >= ?
              AND population <= ?
            ORDER BY population DESC
            LIMIT ?
        """
        c.execute(query, (min_lat, max_lat, min_lng, max_lng, min_pop, max_pop, limit))
    else:
        # Normal query
        query = """
            SELECT h3_index, population, lat, lng
            FROM hexagons
            WHERE max_lat >= ? AND min_lat <= ?
              AND max_lng >= ? AND min_lng <= ?
              AND population >= ?
              AND population <= ?
            ORDER BY population DESC
            LIMIT ?
        """
        c.execute(query, (min_lat, max_lat, min_lng, max_lng, min_pop, max_pop, limit))
    
    rows = c.fetchall()
    
    # Build GeoJSON features
    features = []
    for row in rows:
        coords = h3_to_geojson(row['h3_index'])
        features.append({
            'type': 'Feature',
            'geometry': {
                'type': 'Polygon',
                'coordinates': [coords]
            },
            'properties': {
                'h3_index': row['h3_index'],
                'population': row['population'],
                'lat': row['lat'],
                'lng': row['lng']
            }
        })
    
    conn.close()
    
    return jsonify({
        'type': 'FeatureCollection',
        'features': features,
        'meta': {
            'count': len(features),
            'limit': limit,
            'filters': {
                'min_pop': min_pop,
                'max_pop': max_pop
            }
        }
    })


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
