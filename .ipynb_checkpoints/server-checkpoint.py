"""
Flask API server for H3 hexagon population data
Serves tiles based on viewport bounds with filtering
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import sqlite3
import h3
import os

app = Flask(__name__, static_folder='h3_population_app/static')
CORS(app)

DB_PATH = "hex_population.db"


def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def h3_to_geojson(h3_index):
    """Convert H3 index to GeoJSON polygon coordinates"""
    coords = h3.cell_to_boundary(h3_index)
    # Convert to [lng, lat] format for GeoJSON
    geojson_coords = [[c[1], c[0]] for c in coords]
    geojson_coords.append(geojson_coords[0])  # Close polygon
    return geojson_coords


@app.route('/')
def index():
    """Serve the main HTML page"""
    return send_from_directory('/home/claude/static', 'index.html')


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
    
    # Query with spatial and population filters
    # Order by population descending to get most important tiles first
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
    app.run(host='0.0.0.0', port=5000, debug=False)
