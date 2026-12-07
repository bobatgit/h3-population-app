"""
Build SQLite database with H3 hexagon population data from Kontur Population dataset.
Real-world population data — no synthetic generation.
Supports R4 (~1770 km²/cell) and R6 (~36 km²/cell) resolutions.
"""

import argparse
import gzip
import os
import shutil
import sqlite3
import subprocess
import urllib.request

import h3
from tqdm import tqdm

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "hex_population.db")

DATASETS = {
    4: {
        'url': 'https://geodata-eu-central-1-kontur-public.s3.eu-central-1.amazonaws.com/kontur_datasets/kontur_population_20231101_r4.gpkg.gz',
        'gz_path': os.path.join(APP_DIR, 'kontur_population_r4.gpkg.gz'),
        'gpkg_path': os.path.join(APP_DIR, 'kontur_population_r4.gpkg'),
    },
    6: {
        'url': 'https://geodata-eu-central-1-kontur-public.s3.eu-central-1.amazonaws.com/kontur_datasets/kontur_population_20231101_r6.gpkg.gz',
        'gz_path': os.path.join(APP_DIR, 'kontur_population_r6.gpkg.gz'),
        'gpkg_path': os.path.join(APP_DIR, 'kontur_population_r6.gpkg'),
    },
}


# ---------------------------------------------------------------------------
# Download & decompress
# ---------------------------------------------------------------------------

def download_file(url, dest_path, label=""):
    print(f"Downloading Kontur {label} dataset...")
    print(f"  URL: {url}")

    class _Progress:
        def __init__(self):
            self.pbar = None

        def __call__(self, block_num, block_size, total_size):
            if self.pbar is None:
                self.pbar = tqdm(total=total_size, unit='B', unit_scale=True, desc="  Progress")
            self.pbar.update(block_size)
            if block_num * block_size >= total_size:
                self.pbar.close()

    urllib.request.urlretrieve(url, dest_path, _Progress())
    print(f"  Saved to: {dest_path}\n")


def decompress_gz(gz_path, out_path):
    gz_size = os.path.getsize(gz_path)
    print(f"Decompressing ({gz_size / 1024**2:.1f} MB compressed)...")
    with gzip.open(gz_path, 'rb') as f_in:
        with open(out_path, 'wb') as f_out:
            shutil.copyfileobj(f_in, f_out, length=1024 * 1024)
    print(f"  Decompressed to: {out_path} ({os.path.getsize(out_path) / 1024**2:.1f} MB)\n")


# ---------------------------------------------------------------------------
# Output database
# ---------------------------------------------------------------------------

def create_output_db():
    print("Creating output database...")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DROP TABLE IF EXISTS hexagons")
    c.execute("""
        CREATE TABLE hexagons (
            h3_index TEXT PRIMARY KEY,
            resolution INTEGER NOT NULL,
            population INTEGER NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            min_lat REAL NOT NULL,
            max_lat REAL NOT NULL,
            min_lng REAL NOT NULL,
            max_lng REAL NOT NULL
        )
    """)
    c.execute("CREATE INDEX idx_resolution ON hexagons(resolution)")
    c.execute("CREATE INDEX idx_population ON hexagons(population)")
    c.execute("CREATE INDEX idx_lat ON hexagons(lat)")
    c.execute("CREATE INDEX idx_lng ON hexagons(lng)")
    c.execute("CREATE INDEX idx_bbox ON hexagons(min_lat, max_lat, min_lng, max_lng)")
    c.execute("CREATE INDEX idx_res_bbox ON hexagons(resolution, min_lat, max_lat, min_lng, max_lng)")
    conn.commit()
    print("  Schema ready.\n")
    return conn


# ---------------------------------------------------------------------------
# H3 geometry helpers
# ---------------------------------------------------------------------------

def get_hex_bbox(h3_index):
    coords = h3.cell_to_boundary(h3_index)
    lats = [c[0] for c in coords]
    lngs = [c[1] for c in coords]
    min_lat, max_lat = min(lats), max(lats)
    lng_span = max(lngs) - min(lngs)
    if lng_span > 300:
        # Polar pentagon — spans entire longitude range
        min_lng, max_lng = -180.0, 180.0
    elif lng_span > 180:
        # Antimeridian crossing — normalize to 0-360
        normalized = [lng + 360 if lng < 0 else lng for lng in lngs]
        min_lng, max_lng = min(normalized), max(normalized)
    else:
        min_lng, max_lng = min(lngs), max(lngs)
    return min_lat, max_lat, min_lng, max_lng


# ---------------------------------------------------------------------------
# Import from GeoPackage
# ---------------------------------------------------------------------------

def find_feature_table(gpkg_conn):
    c = gpkg_conn.cursor()
    c.execute("SELECT table_name FROM gpkg_contents WHERE data_type = 'features'")
    rows = c.fetchall()
    if not rows:
        raise RuntimeError("No feature tables found in GeoPackage.")
    return rows[0][0]


def get_column_map(gpkg_conn, table_name):
    c = gpkg_conn.cursor()
    c.execute(f'PRAGMA table_info("{table_name}")')
    return {row[1].lower(): row[1] for row in c.fetchall()}


def import_kontur(gpkg_path, out_conn, resolution):
    print(f"Opening GeoPackage (R{resolution}): {gpkg_path}")
    gpkg_conn = sqlite3.connect(gpkg_path)

    table_name = find_feature_table(gpkg_conn)
    cols = get_column_map(gpkg_conn, table_name)
    print(f"  Table: {table_name}")
    print(f"  Columns: {list(cols.keys())}")

    h3_col = cols.get('h3')
    pop_col = cols.get('population')
    if not h3_col or not pop_col:
        raise RuntimeError(f"Expected 'h3' and 'population' columns. Found: {list(cols.keys())}")

    c_src = gpkg_conn.cursor()
    c_src.execute(f'SELECT COUNT(*) FROM "{table_name}"')
    total_rows = c_src.fetchone()[0]
    print(f"  Rows in source: {total_rows:,}\n")

    c_out = out_conn.cursor()
    batch = []
    batch_size = 10_000
    inserted = 0
    skipped = 0

    c_src.execute(f'SELECT "{h3_col}", "{pop_col}" FROM "{table_name}"')

    with tqdm(total=total_rows, desc=f"Importing R{resolution}", unit="hex") as pbar:
        for h3_raw, pop in c_src:
            pbar.update(1)

            if not pop or pop <= 0:
                skipped += 1
                continue

            # H3 index may be stored as integer or hex string
            if isinstance(h3_raw, int):
                h3_index = h3.int_to_str(h3_raw)
            else:
                h3_index = str(h3_raw)

            population = int(round(pop))
            lat, lng = h3.cell_to_latlng(h3_index)
            min_lat, max_lat, min_lng, max_lng = get_hex_bbox(h3_index)

            batch.append((h3_index, resolution, population, lat, lng, min_lat, max_lat, min_lng, max_lng))

            if len(batch) >= batch_size:
                c_out.executemany(
                    "INSERT OR REPLACE INTO hexagons VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    batch
                )
                out_conn.commit()
                inserted += len(batch)
                batch = []

    if batch:
        c_out.executemany(
            "INSERT OR REPLACE INTO hexagons VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            batch
        )
        out_conn.commit()
        inserted += len(batch)

    gpkg_conn.close()

    # Stats for this resolution
    c_out.execute("SELECT COUNT(*) FROM hexagons WHERE resolution = ?", (resolution,))
    total = c_out.fetchone()[0]
    c_out.execute("SELECT MAX(population) FROM hexagons WHERE resolution = ?", (resolution,))
    max_pop = c_out.fetchone()[0]
    c_out.execute("SELECT SUM(population) FROM hexagons WHERE resolution = ?", (resolution,))
    total_pop = c_out.fetchone()[0]

    print(f"\nR{resolution} import complete:")
    print(f"  Inserted:              {inserted:>12,}")
    print(f"  Skipped (pop=0/null):  {skipped:>12,}")
    print(f"  Total hexagons in DB:  {total:>12,}")
    print(f"  Max population/hex:    {max_pop:>12,}")
    print(f"  Total population:      {total_pop:>12,}")


# ---------------------------------------------------------------------------
# Publish to the deploy bucket
# ---------------------------------------------------------------------------

def upload_to_bucket(local_path, bucket, object_name):
    """Copy the finished database to gs://bucket/object with gcloud."""
    gcloud = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if gcloud is None:
        raise SystemExit(
            "gcloud not found. Upload from a machine that has gcloud, "
            "for example Cloud Shell."
        )
    destination = f"gs://{bucket}/{object_name}"
    print(f"Uploading to {destination} ...")
    subprocess.run([gcloud, "storage", "cp", str(local_path), destination], check=True)
    print("  Upload complete.\n")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build hex_population.db from the Kontur Population dataset.",
    )
    parser.add_argument(
        "--upload",
        action="store_true",
        help="Copy the finished database to the deploy bucket.",
    )
    parser.add_argument(
        "--bucket",
        default=os.environ.get("DB_BUCKET", ""),
        help="Bucket for --upload (default: the DB_BUCKET environment variable).",
    )
    parser.add_argument(
        "--object",
        default=os.environ.get("DB_OBJECT", "hex_population.db"),
        help="Object name inside the bucket (default: hex_population.db).",
    )
    args = parser.parse_args(argv)
    if args.upload and not args.bucket:
        parser.error("--upload needs --bucket or a DB_BUCKET environment variable.")

    print(f"App directory:    {APP_DIR}")
    print(f"Output database:  {DB_PATH}")
    print()

    out_conn = create_output_db()

    for res, cfg in sorted(DATASETS.items()):
        label = f"R{res}"
        print(f"{'-' * 60}")
        print(f"  Dataset: {label}")
        print(f"{'-' * 60}")

        if not os.path.exists(cfg['gz_path']):
            download_file(cfg['url'], cfg['gz_path'], label)
        else:
            print(f"Already downloaded: {cfg['gz_path']}\n")

        if not os.path.exists(cfg['gpkg_path']):
            decompress_gz(cfg['gz_path'], cfg['gpkg_path'])
        else:
            print(f"Already decompressed: {cfg['gpkg_path']}\n")

        import_kontur(cfg['gpkg_path'], out_conn, res)
        print()

    out_conn.close()
    print(f"\nDone. Database saved to: {DB_PATH}")

    if args.upload:
        upload_to_bucket(DB_PATH, args.bucket, args.object)


if __name__ == "__main__":
    main()
