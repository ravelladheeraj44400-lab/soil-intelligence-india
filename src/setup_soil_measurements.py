"""
Initialize the Soil Intelligence India national measurements database.
Run from project root:
    py src/setup_soil_measurements.py
This creates an empty measurement table and a CSV import template.
"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "soil_measurements.sqlite"
TEMPLATE = ROOT / "data" / "processed" / "soil_measurements_import_template.csv"

DB.parent.mkdir(parents=True, exist_ok=True)
TEMPLATE.parent.mkdir(parents=True, exist_ok=True)

schema = """
CREATE TABLE IF NOT EXISTS soil_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_id TEXT,
    state_name TEXT NOT NULL,
    district_name TEXT,
    subdistrict_name TEXT,
    village_name TEXT,
    village_code TEXT,
    latitude REAL,
    longitude REAL,
    parameter TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    sample_date TEXT,
    depth_cm TEXT,
    method TEXT,
    data_type TEXT NOT NULL DEFAULT 'measured',
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    publication_date TEXT,
    spatial_resolution TEXT,
    quality_status TEXT NOT NULL DEFAULT 'pending_review',
    notes TEXT,
    imported_at_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_measurements_location
ON soil_measurements(state_name, district_name, subdistrict_name, village_name);
CREATE INDEX IF NOT EXISTS idx_measurements_parameter
ON soil_measurements(parameter);
CREATE INDEX IF NOT EXISTS idx_measurements_date
ON soil_measurements(sample_date);
"""

with sqlite3.connect(DB) as conn:
    conn.executescript(schema)

headers = [
    "sample_id", "state_name", "district_name", "subdistrict_name",
    "village_name", "village_code", "latitude", "longitude",
    "parameter", "value", "unit", "sample_date", "depth_cm",
    "method", "data_type", "source_name", "source_url",
    "publication_date", "spatial_resolution", "quality_status", "notes"
]

if not TEMPLATE.exists():
    with TEMPLATE.open("w", newline="", encoding="utf-8-sig") as f:
        import csv
        writer = csv.writer(f)
        writer.writerow(headers)

print("National soil-measurement database initialized.")
print("Database:", DB)
print("CSV template:", TEMPLATE)
print("No measurement values were fabricated or inserted.")
