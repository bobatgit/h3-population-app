"""
Build SQLite database with H3 hexagon population data
Includes spatial indexing for efficient bbox queries
"""

import h3
import sqlite3
import numpy as np
import os
from pathlib import Path
from tqdm import tqdm

# Auto-detect paths relative to this script's location
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "hex_population.db")
H3_RESOLUTION = 4

# Population centers (same as before)
POPULATION_CENTERS = [
    (35.6762, 139.6503, 37.4), (34.6937, 135.5023, 19.3), (35.1796, 136.9066, 9.5),
    (43.0618, 141.3545, 2.7), (33.5904, 130.4017, 2.6), (34.3853, 132.4553, 2.1),
    (31.2304, 121.4737, 29.0), (39.9042, 116.4074, 21.5), (23.1291, 113.2644, 21.0),
    (22.5431, 114.0579, 17.5), (30.5728, 104.0668, 21.0), (29.5647, 106.5507, 17.0),
    (31.2989, 120.5853, 6.5), (30.2741, 120.1551, 10.0), (32.0603, 118.7969, 9.5),
    (34.2619, 108.9428, 13.0), (23.0207, 113.7517, 11.5), (22.2783, 114.1747, 7.5),
    (38.9140, 121.6147, 7.0), (36.0671, 120.3826, 10.0), (30.5844, 114.2986, 13.0),
    (28.2282, 112.9388, 10.5), (23.1167, 113.2500, 14.0), (36.6512, 117.1201, 9.0),
    (34.7472, 113.6249, 12.6), (45.7500, 126.6500, 10.6), (41.8057, 123.4315, 9.3),
    (43.8171, 125.3235, 8.8), (37.5665, 126.9780, 25.6), (35.1796, 129.0756, 3.4),
    (35.8714, 128.6014, 2.5), (37.4563, 126.7052, 3.0), (25.0330, 121.5654, 7.0),
    (22.6273, 120.3014, 2.8), (28.7041, 77.1025, 32.0), (19.0760, 72.8777, 21.0),
    (22.5726, 88.3639, 15.0), (13.0827, 80.2707, 11.5), (12.9716, 77.5946, 13.0),
    (17.3850, 78.4867, 10.5), (23.0225, 72.5714, 8.0), (18.5204, 73.8567, 7.5),
    (26.9124, 75.7873, 4.0), (26.8467, 80.9462, 3.5), (21.1702, 72.8311, 7.0),
    (22.3072, 73.1812, 2.4), (21.1458, 79.0882, 3.0), (23.2599, 77.4126, 2.5),
    (26.4499, 80.3319, 3.0), (25.3176, 82.9739, 2.0), (24.8607, 67.0011, 16.5),
    (31.5497, 74.3436, 13.0), (33.6844, 73.0479, 3.5), (24.8615, 67.0099, 3.1),
    (23.8103, 90.4125, 22.0), (22.3569, 91.7832, 5.0), (27.7172, 85.3240, 3.0),
    (6.9271, 79.8612, 6.0), (13.7563, 100.5018, 17.0), (7.0069, 100.4769, 1.5),
    (21.0278, 105.8342, 8.5), (10.8231, 106.6297, 14.0), (16.0544, 108.2022, 1.5),
    (14.5995, 120.9842, 14.5), (10.3157, 123.8854, 3.0), (7.0731, 125.6128, 2.0),
    (6.2088, 106.8456, 35.0), (-6.9175, 107.6191, 8.5), (-7.2575, 112.7521, 3.5),
    (-6.9666, 110.4196, 2.0), (3.1390, 101.6869, 8.5), (5.4141, 100.3288, 2.8),
    (1.3521, 103.8198, 6.0), (16.8661, 96.1951, 5.5), (11.5564, 104.9282, 2.5),
    (17.9757, 102.6331, 1.0), (41.0082, 28.9784, 15.5), (39.9334, 32.8597, 5.8),
    (38.4192, 27.1287, 4.5), (37.0017, 35.3213, 2.5), (35.6892, 51.3890, 9.5),
    (32.6546, 51.6680, 2.3), (36.2972, 59.6067, 3.3), (29.5918, 52.5837, 2.0),
    (33.3152, 44.3661, 8.5), (36.1901, 44.0091, 2.0), (31.9539, 35.9106, 2.2),
    (33.8869, 35.5131, 2.5), (33.5138, 36.2765, 2.5), (32.0853, 34.7818, 4.3),
    (31.7683, 35.2137, 1.0), (24.7136, 46.6753, 7.5), (21.5433, 39.1728, 4.5),
    (21.4225, 39.8262, 2.0), (25.2048, 55.2708, 3.5), (24.4539, 54.3773, 2.5),
    (25.2867, 51.5333, 2.0), (26.2285, 50.5860, 1.7), (23.4241, 53.8478, 1.5),
    (15.3694, 44.1910, 3.0), (30.0444, 31.2357, 21.5), (31.2001, 29.9187, 5.5),
    (36.8065, 10.1815, 2.8), (36.7538, 3.0588, 3.5), (33.5731, -7.5898, 4.0),
    (34.0209, -6.8416, 1.9), (6.5244, 3.3792, 21.0), (9.0579, 7.4951, 4.0),
    (6.6018, 3.3515, 2.5), (11.8469, 13.1603, 1.5), (5.6037, -0.1870, 2.5),
    (6.3702, 2.3912, 1.2), (6.1319, 1.2228, 2.0), (14.6937, -17.4441, 4.0),
    (5.3600, -4.0083, 5.5), (12.6392, -8.0029, 3.0), (12.3714, -1.5197, 3.0),
    (13.5127, 2.1128, 1.5), (12.1348, 15.0557, 1.5), (4.0511, 9.7679, 4.0),
    (3.8480, 11.5021, 4.5), (4.3612, 18.5550, 1.5), (-4.4419, 15.2663, 17.0),
    (-11.6876, 27.5026, 3.0), (-1.9403, 29.8739, 1.2), (0.3476, 32.5825, 3.5),
    (-1.2921, 36.8219, 5.0), (-1.9500, 30.0588, 1.2), (-3.3869, 29.3617, 1.0),
    (-6.1630, 39.1989, 7.5), (-15.3875, 28.3228, 3.0), (-17.8292, 31.0522, 2.5),
    (-25.9655, 32.5832, 1.2), (-19.8286, 34.8389, 1.0), (-26.2041, 28.0473, 6.0),
    (-33.9249, 18.4241, 4.8), (-29.8587, 31.0218, 3.5), (-25.7461, 28.1881, 3.0),
    (-8.8383, 13.2344, 9.0), (9.0054, 38.7636, 5.0), (15.5007, 32.5599, 6.0),
    (2.0469, 45.3182, 2.5), (51.5074, -0.1278, 9.5), (52.4862, -1.8904, 2.9),
    (53.4808, -2.2426, 2.8), (53.8008, -1.5491, 1.9), (55.8642, -4.2518, 1.8),
    (51.4545, -2.5879, 0.7), (48.8566, 2.3522, 12.5), (45.7640, 4.8357, 2.3),
    (43.2965, 5.3698, 1.8), (44.8378, -0.5792, 1.3), (43.6047, 1.4442, 1.4),
    (47.2184, -1.5536, 1.0), (52.5200, 13.4050, 3.7), (53.5511, 9.9937, 1.9),
    (48.1351, 11.5820, 1.6), (50.9375, 6.9603, 1.1), (50.1109, 8.6821, 2.7),
    (48.7758, 9.1829, 0.6), (51.2277, 6.7735, 0.6), (52.3759, 9.7320, 0.5),
    (41.3851, 2.1734, 5.7), (40.4168, -3.7038, 6.8), (37.3891, -5.9845, 1.0),
    (39.4699, -0.3763, 0.8), (36.7213, -4.4214, 0.6), (43.2627, -2.9253, 0.4),
    (41.9028, 12.4964, 4.4), (45.4642, 9.1900, 3.2), (40.8518, 14.2681, 3.0),
    (45.4408, 10.9929, 1.5), (43.7696, 11.2558, 0.4), (45.4384, 12.3267, 0.3),
    (52.3676, 4.9041, 1.2), (51.9244, 4.4777, 1.0), (52.0907, 5.1214, 0.4),
    (51.4416, 5.4697, 0.4), (50.8503, 4.3517, 2.1), (51.2194, 4.4025, 0.5),
    (38.7223, -9.1393, 3.0), (41.1579, -8.6291, 1.3), (37.9838, 23.7275, 3.2),
    (40.6401, 22.9444, 1.1), (59.3293, 18.0686, 2.4), (59.9139, 10.7522, 1.0),
    (55.6761, 12.5683, 1.4), (60.1699, 24.9384, 1.5), (64.1466, -21.9426, 0.2),
    (54.6872, 25.2797, 0.6), (56.9496, 24.1052, 0.7), (59.4370, 24.7536, 0.5),
    (52.2297, 21.0122, 1.8), (51.1079, 17.0385, 0.7), (50.0647, 19.9450, 0.8),
    (54.3520, 18.6466, 0.5), (50.0755, 14.4378, 1.3), (49.1951, 16.6068, 0.4),
    (48.2082, 16.3738, 1.9), (47.4979, 19.0402, 1.8), (44.4268, 26.1025, 2.2),
    (46.0569, 14.5058, 0.3), (45.8150, 15.9819, 0.8), (43.8563, 18.4131, 0.4),
    (42.6977, 23.3219, 1.3), (44.7866, 20.4489, 1.7), (42.4411, 19.2636, 0.2),
    (41.3275, 19.8187, 0.5), (42.0039, 21.4092, 0.3), (55.7558, 37.6173, 12.5),
    (59.9311, 30.3609, 5.5), (55.0084, 82.9357, 1.6), (56.8389, 60.6057, 1.5),
    (55.1644, 61.4368, 1.2), (56.3287, 44.0020, 1.3), (54.9885, 73.3242, 1.2),
    (55.0152, 82.9171, 1.1), (53.2001, 50.1500, 1.2), (47.2357, 39.7015, 1.1),
    (50.4501, 30.5234, 3.0), (49.9935, 36.2304, 1.5), (46.4825, 30.7233, 1.0),
    (48.4647, 35.0462, 1.0), (53.9045, 27.5615, 2.0), (49.2331, 28.4682, 0.4),
    (40.7128, -74.0060, 19.0), (34.0522, -118.2437, 13.0), (41.8781, -87.6298, 9.5),
    (29.7604, -95.3698, 7.0), (33.4484, -112.0740, 5.0), (29.4241, -98.4936, 2.6),
    (32.7157, -117.1611, 3.3), (32.7767, -96.7970, 7.5), (37.7749, -122.4194, 4.7),
    (47.6062, -122.3321, 4.0), (39.7392, -104.9903, 2.9), (42.3601, -71.0589, 4.9),
    (33.7490, -84.3880, 6.1), (25.7617, -80.1918, 6.2), (38.9072, -77.0369, 6.3),
    (39.9526, -75.1652, 6.1), (36.1699, -115.1398, 2.3), (35.2271, -80.8431, 2.7),
    (30.2672, -97.7431, 2.3), (44.9778, -93.2650, 3.6), (38.2527, -85.7585, 1.4),
    (39.7684, -86.1581, 2.1), (39.1031, -84.5120, 2.2), (41.4993, -81.6944, 2.1),
    (39.0997, -94.5786, 2.2), (35.4676, -97.5164, 1.4), (36.1627, -86.7816, 2.0),
    (35.1495, -90.0490, 1.4), (30.4583, -91.1403, 0.8), (29.9511, -90.0715, 1.3),
    (45.5152, -122.6784, 2.5), (43.6591, -79.3832, 6.5), (45.5017, -73.5673, 4.2),
    (49.2827, -123.1207, 2.6), (51.0447, -114.0719, 1.5), (53.5461, -113.4938, 1.5),
    (45.4215, -75.6972, 1.4), (49.8951, -97.1384, 0.8), (19.4326, -99.1332, 21.8),
    (20.6597, -103.3496, 5.3), (25.6866, -100.3161, 5.0), (19.0414, -98.2063, 3.2),
    (28.6353, -106.0889, 1.0), (32.5149, -117.0382, 2.0), (23.6345, -102.5528, 1.0),
    (20.9674, -89.5926, 1.3), (14.6349, -90.5069, 3.0), (13.6929, -89.2182, 1.8),
    (14.0723, -87.1921, 1.2), (12.1150, -86.2362, 1.1), (9.9281, -84.0907, 2.0),
    (8.9824, -79.5199, 1.9), (18.4861, -69.9312, 3.5), (18.5944, -72.3074, 3.0),
    (23.1136, -82.3666, 2.1), (18.1096, -77.2975, 0.7), (-23.5505, -46.6333, 22.0),
    (-22.9068, -43.1729, 13.5), (-19.9167, -43.9345, 6.0), (-25.4284, -49.2733, 3.7),
    (-30.0346, -51.2177, 4.4), (-8.0476, -34.8770, 4.1), (-12.9714, -38.5014, 4.0),
    (-3.7172, -38.5433, 4.2), (-15.7942, -47.8822, 4.8), (-1.4558, -48.4902, 2.5),
    (-3.1190, -60.0217, 2.2), (-16.6869, -49.2648, 2.5), (-34.6037, -58.3816, 15.5),
    (-31.4201, -64.1888, 1.6), (-32.8897, -68.8460, 1.2), (-38.9517, -68.0591, 0.3),
    (-33.4489, -70.6693, 7.0), (-33.0472, -71.6127, 1.0), (-36.8201, -73.0444, 1.0),
    (-12.0464, -77.0428, 11.0), (-16.3989, -71.5370, 1.0), (-13.5226, -71.9673, 0.5),
    (4.7110, -74.0721, 11.5), (6.2518, -75.5636, 4.0), (3.4516, -76.5320, 2.5),
    (11.2404, -74.2110, 1.3), (10.4806, -66.9036, 3.2), (10.0647, -69.3579, 2.0),
    (8.1157, -63.5500, 0.5), (-0.1807, -78.4678, 2.8), (-2.1710, -79.9224, 3.0),
    (-16.5000, -68.1500, 2.0), (-17.7863, -63.1812, 2.2), (-25.2637, -57.5759, 3.2),
    (-34.9011, -56.1645, 2.0), (-33.8688, 151.2093, 5.4), (-37.8136, 144.9631, 5.1),
    (-27.4698, 153.0251, 2.6), (-31.9505, 115.8605, 2.1), (-34.9285, 138.6007, 1.4),
    (-35.2809, 149.1300, 0.5), (-36.8509, 174.7645, 1.7), (-41.2866, 174.7756, 0.4),
    (-43.5321, 172.6362, 0.4), (-18.1416, 178.4419, 0.2), (-17.7334, -149.5667, 0.1),
]

REGION_DENSITIES = {
    "South Asia": (5, 35, 60, 100, 400),
    "East China": (20, 45, 100, 125, 300),
    "Japan Korea": (30, 45, 125, 145, 250),
    "Southeast Asia": (-10, 25, 95, 140, 150),
    "Western Europe": (35, 60, -10, 25, 120),
    "Eastern Europe": (40, 60, 20, 45, 80),
    "East Africa": (-10, 15, 25, 50, 60),
    "West Africa": (0, 20, -20, 20, 80),
    "North Africa": (20, 37, -15, 35, 20),
    "Middle East": (20, 40, 35, 65, 40),
    "US East Coast": (25, 45, -85, -70, 80),
    "US West Coast": (32, 50, -125, -115, 40),
    "Brazil Coast": (-30, 0, -55, -35, 50),
    "Argentina": (-40, -25, -70, -55, 20),
    "Central America": (5, 25, -100, -75, 70),
}


def create_database():
    """Create SQLite database with optimized schema"""
    print("Creating SQLite database...")
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Drop existing table
    c.execute("DROP TABLE IF EXISTS hexagons")
    
    # Create table with spatial columns for bbox queries
    c.execute("""
        CREATE TABLE hexagons (
            h3_index TEXT PRIMARY KEY,
            population INTEGER NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            min_lat REAL NOT NULL,
            max_lat REAL NOT NULL,
            min_lng REAL NOT NULL,
            max_lng REAL NOT NULL
        )
    """)
    
    # Create indexes for spatial queries and population filtering
    c.execute("CREATE INDEX idx_population ON hexagons(population)")
    c.execute("CREATE INDEX idx_lat ON hexagons(lat)")
    c.execute("CREATE INDEX idx_lng ON hexagons(lng)")
    c.execute("CREATE INDEX idx_bbox ON hexagons(min_lat, max_lat, min_lng, max_lng)")
    
    conn.commit()
    return conn


def generate_all_h3_cells():
    """Generate all H3 cells globally"""
    print(f"Generating global H3 grid at resolution {H3_RESOLUTION}...")
    
    base_cells = h3.get_res0_cells()
    all_cells = set()
    
    for base in tqdm(base_cells, desc="Expanding base cells"):
        children = h3.cell_to_children(base, H3_RESOLUTION)
        all_cells.update(children)
    
    print(f"Total cells: {len(all_cells):,}")
    return all_cells


def generate_population():
    """Generate population data"""
    print("Generating population data...")
    population = {}
    
    for lat, lng, pop_millions in tqdm(POPULATION_CENTERS, desc="Cities"):
        center_hex = h3.latlng_to_cell(lat, lng, H3_RESOLUTION)
        total_pop = pop_millions * 1_000_000
        
        ring_dist = min(int(np.sqrt(pop_millions)), 4)
        nearby = h3.grid_disk(center_hex, ring_dist)
        
        weights = {}
        total_weight = 0
        for hex_id in nearby:
            try:
                dist = h3.grid_distance(center_hex, hex_id)
            except:
                dist = ring_dist
            w = np.exp(-dist * 0.7)
            weights[hex_id] = w
            total_weight += w
        
        for hex_id, w in weights.items():
            pop = int(total_pop * w / total_weight)
            population[hex_id] = population.get(hex_id, 0) + pop
    
    # Rural population
    for region_name, params in REGION_DENSITIES.items():
        min_lat, max_lat, min_lng, max_lng, density = params
        n_samples = min(int((max_lat - min_lat) * (max_lng - min_lng) * 0.3), 2000)
        
        for _ in range(n_samples):
            lat = np.random.uniform(min_lat, max_lat)
            lng = np.random.uniform(min_lng, max_lng)
            hex_id = h3.latlng_to_cell(lat, lng, H3_RESOLUTION)
            
            if hex_id not in population:
                pop = int(np.random.exponential(density * 1770 * 0.3))
                if pop > 1000:
                    population[hex_id] = pop
    
    return population


def get_hex_bbox(h3_index):
    """Get bounding box for an H3 cell, handling antimeridian and polar regions"""
    coords = h3.cell_to_boundary(h3_index)
    lats = [c[0] for c in coords]
    lngs = [c[1] for c in coords]
    
    min_lat, max_lat = min(lats), max(lats)
    
    # Check longitude span
    lng_span = max(lngs) - min(lngs)
    
    if lng_span > 180:
        # Could be antimeridian crossing or polar hexagon
        # Check if it's a polar hexagon (vertices span most of globe)
        if lng_span > 300:
            # Polar hexagon - use full longitude range for queries
            min_lng, max_lng = -180, 180
        else:
            # Regular antimeridian crossing - normalize
            normalized_lngs = [lng + 360 if lng < 0 else lng for lng in lngs]
            min_lng, max_lng = min(normalized_lngs), max(normalized_lngs)
    else:
        min_lng, max_lng = min(lngs), max(lngs)
    
    return min_lat, max_lat, min_lng, max_lng


def populate_database(conn, all_cells, population):
    """Insert all hexagons into database"""
    print("Populating database...")
    
    c = conn.cursor()
    batch = []
    batch_size = 10000
    
    for hex_id in tqdm(all_cells, desc="Inserting hexagons"):
        lat, lng = h3.cell_to_latlng(hex_id)
        pop = population.get(hex_id, 0)
        min_lat, max_lat, min_lng, max_lng = get_hex_bbox(hex_id)
        
        batch.append((hex_id, pop, lat, lng, min_lat, max_lat, min_lng, max_lng))
        
        if len(batch) >= batch_size:
            c.executemany(
                "INSERT INTO hexagons VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                batch
            )
            conn.commit()
            batch = []
    
    if batch:
        c.executemany(
            "INSERT INTO hexagons VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            batch
        )
        conn.commit()
    
    # Get stats
    c.execute("SELECT COUNT(*) FROM hexagons")
    total = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM hexagons WHERE population > 0")
    populated = c.fetchone()[0]
    
    c.execute("SELECT MAX(population) FROM hexagons")
    max_pop = c.fetchone()[0]
    
    c.execute("SELECT SUM(population) FROM hexagons")
    total_pop = c.fetchone()[0]
    
    print(f"\nDatabase stats:")
    print(f"  Total hexagons: {total:,}")
    print(f"  Populated: {populated:,}")
    print(f"  Max population: {max_pop:,}")
    print(f"  Total population: {total_pop:,}")
    
    return max_pop


def main():
    print(f"App directory: {APP_DIR}")
    print(f"Database will be saved to: {DB_PATH}")
    print()
    
    conn = create_database()
    all_cells = generate_all_h3_cells()
    population = generate_population()
    max_pop = populate_database(conn, all_cells, population)
    
    conn.close()
    print(f"\nDatabase saved to: {DB_PATH}")
    return max_pop


if __name__ == "__main__":
    main()
