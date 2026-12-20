"""
Import source-backed soil measurements from a CSV into the national database.

Run:
    py src/import_soil_measurements.py path\to\your_measurements.csv

Required columns:
state_name, parameter, value, unit, source_name, source_url

All imported rows are marked pending_review unless quality_status is explicitly
set to verified after human/source validation. This script never assigns
village locations from names alone.
"""
import csv
import hashlib
import sqlite3
import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "soil_measurements.sqlite"

REQUIRED = ["state_name", "parameter", "value", "unit", "source_name", "source_url"]
FIELDS = [
    "sample_id", "state_name", "district_name", "subdistrict_name",
    "village_name", "village_code", "latitude", "longitude",
    "parameter", "value", "unit", "sample_date", "depth_cm",
    "method", "data_type", "source_name", "source_url",
    "publication_date", "spatial_resolution", "quality_status", "notes"
]

def clean(v):
    return (v or "").strip()

def main():
    if len(sys.argv) < 2:
        raise SystemExit("Usage: py src/import_soil_measurements.py <csv_path>")
    csv_path = Path(sys.argv[1]).expanduser()
    if not csv_path.is_absolute():
        csv_path = (Path.cwd() / csv_path).resolve()
    if not csv_path.exists():
        raise SystemExit(f"CSV not found: {csv_path}")
    if not DB.exists():
        raise SystemExit("Database missing. Run py src/setup_soil_measurements.py first.")

    inserted = skipped = invalid = 0
    errors = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit("CSV is missing required columns: " + ", ".join(missing))

        with sqlite3.connect(DB) as conn:
            for line_no, raw in enumerate(reader, start=2):
                row = {field: clean(raw.get(field)) for field in FIELDS}
                try:
                    if not row["source_url"].startswith(("https://", "http://")):
                        raise ValueError("source_url must be an http(s) URL")
                    if not row["state_name"] or not row["parameter"] or not row["unit"] or not row["source_name"]:
                        raise ValueError("required text field is blank")
                    value = float(row["value"])
                    latitude = float(row["latitude"]) if row["latitude"] else None
                    longitude = float(row["longitude"]) if row["longitude"] else None
                    if latitude is not None and not -90 <= latitude <= 90:
                        raise ValueError("latitude out of range")
                    if longitude is not None and not -180 <= longitude <= 180:
                        raise ValueError("longitude out of range")
                    row["value"] = value
                    row["latitude"] = latitude
                    row["longitude"] = longitude
                    row["data_type"] = row["data_type"] or "measured"
                    row["quality_status"] = row["quality_status"] or "pending_review"
                    # Stable source-row fingerprint prevents accidental duplicate imports.
                    fingerprint_text = "|".join(str(row.get(k, "")) for k in [
                        "sample_id", "state_name", "district_name", "village_code",
                        "parameter", "value", "unit", "sample_date", "source_url"
                    ])
                    fingerprint = hashlib.sha256(fingerprint_text.encode("utf-8")).hexdigest()
                    exists = conn.execute(
                        "SELECT 1 FROM soil_measurements WHERE notes LIKE ? LIMIT 1",
                        (f"%import_fingerprint:{fingerprint}%",)
                    ).fetchone()
                    if exists:
                        skipped += 1
                        continue
                    note = row["notes"]
                    marker = f"import_fingerprint:{fingerprint}"
                    row["notes"] = f"{note} [{marker}]".strip()
                    columns = ", ".join(FIELDS)
                    placeholders = ", ".join(["?"] * len(FIELDS))
                    conn.execute(
                        f"INSERT INTO soil_measurements ({columns}) VALUES ({placeholders})",
                        [row[field] for field in FIELDS]
                    )
                    inserted += 1
                except Exception as exc:
                    invalid += 1
                    if len(errors) < 20:
                        errors.append(f"Line {line_no}: {exc}")

    print("SOIL MEASUREMENT CSV IMPORT")
    print("Inserted:", inserted)
    print("Skipped duplicates:", skipped)
    print("Invalid rows:", invalid)
    for error in errors:
        print(error)
    print("Database:", DB)

if __name__ == "__main__":
    main()
