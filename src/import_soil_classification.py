#!/usr/bin/env python3
"""
Import the national Soil Health classification CSV into a separate SQLite table.

- Does NOT modify the original CSV.
- Does NOT insert these rows into soil_measurements.
- Preserves the original Value as text and stores a parsed numeric copy when possible.
- Uses source record ID for idempotent/resumable imports.
- Commits in batches; rerunning skips already imported source IDs.
- Keeps all records; it does not silently remove repeated geography/classification rows.

Run from project root:
  py src/import_soil_classification.py
Optional:
  py src/import_soil_classification.py "C:\\Users\\...\\Downloads\\soil-nutrient-analysis.csv"
"""
import csv
import json
import math
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = Path.home() / "Downloads" / "soil-nutrient-analysis.csv"
DB_PATH = ROOT / "data" / "processed" / "soil_measurements.sqlite"
BATCH_SIZE = 25000

SOURCE_ID = "INDIA_DATA_PORTAL_SOIL_NUTRIENT_ANALYSIS_001"
SOURCE_URL = (
    "https://ckandev.indiadataportal.com/en/dataset/soil-health-card"
)
DOWNLOAD_URL = (
    "https://ckandev.indiadataportal.com/dataset/"
    "9f3010cc-1d5b-48ec-83f0-62d78238523c/resource/"
    "024cf507-4281-4c89-a40e-37b5add3a4df/download/"
    "soil-nutrient-analysis.csv"
)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS soil_nutrient_classification (
    source_record_id TEXT PRIMARY KEY,
    observation_year TEXT,
    state_name TEXT,
    state_code TEXT,
    district_name TEXT,
    district_code TEXT,
    block_name TEXT,
    block_code TEXT,
    village_name TEXT,
    village_code TEXT,
    nutrient_type TEXT,
    nutrient_name TEXT,
    nutrient_level TEXT,
    original_value TEXT,
    value_numeric REAL,
    value_semantics_status TEXT NOT NULL DEFAULT
        'unverified_classification_statistic',
    source_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    download_url TEXT NOT NULL,
    imported_at_utc TEXT NOT NULL
)
"""

INSERT_SQL = """
INSERT OR IGNORE INTO soil_nutrient_classification (
    source_record_id, observation_year,
    state_name, state_code, district_name, district_code,
    block_name, block_code, village_name, village_code,
    nutrient_type, nutrient_name, nutrient_level,
    original_value, value_numeric, value_semantics_status,
    source_id, source_url, download_url, imported_at_utc
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

EXPECTED = {
    "id", "year", "state_name", "state_code",
    "district_name", "district_code", "block_name", "block_code",
    "village_name", "village_code", "nutrient_type",
    "nutrient_name", "nutrient_level", "value"
}

def clean(value):
    if value is None:
        return None
    value = str(value).strip()
    return value if value else None

def numeric_value(value):
    if value is None:
        return None
    try:
        result = float(str(value).strip().replace(",", ""))
        if not math.isfinite(result):
            return None
        return result
    except (TypeError, ValueError):
        return None

def main():
    csv_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_CSV
    csv_path = csv_path.resolve()
    if not csv_path.exists():
        raise SystemExit(f"CSV not found: {csv_path}")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    print(f"CSV: {csv_path}")
    print(f"SQLite DB: {DB_PATH}")
    print(f"CSV size: {csv_path.stat().st_size:,} bytes")
    print(f"Batch size: {BATCH_SIZE:,}")
    print("Import mode: resumable; existing source IDs will be skipped.")
    print("Target table: soil_nutrient_classification")
    print("The original soil_measurements table will not be changed.")

    conn = sqlite3.connect(DB_PATH, timeout=120)
    conn.execute("PRAGMA busy_timeout=120000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute(CREATE_TABLE)
    conn.commit()

    before = conn.execute(
        "SELECT COUNT(*) FROM soil_nutrient_classification"
    ).fetchone()[0]

    imported_run = 0
    skipped_run = 0
    malformed_run = 0
    batch = []
    started = time.time()
    imported_at = datetime.now(timezone.utc).isoformat()

    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            sample = f.read(65536)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;|\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(f, dialect=dialect)
            headers = set(reader.fieldnames or [])
            missing = EXPECTED - headers
            if missing:
                raise SystemExit(
                    "CSV is missing required columns: " + ", ".join(sorted(missing))
                )

            for row in reader:
                source_record_id = clean(row.get("id"))
                if not source_record_id:
                    malformed_run += 1
                    continue

                original_value = clean(row.get("value"))
                batch.append((
                    source_record_id,
                    clean(row.get("year")),
                    clean(row.get("state_name")),
                    clean(row.get("state_code")),
                    clean(row.get("district_name")),
                    clean(row.get("district_code")),
                    clean(row.get("block_name")),
                    clean(row.get("block_code")),
                    clean(row.get("village_name")),
                    clean(row.get("village_code")),
                    clean(row.get("nutrient_type")),
                    clean(row.get("nutrient_name")),
                    clean(row.get("nutrient_level")),
                    original_value,
                    numeric_value(original_value),
                    "unverified_classification_statistic",
                    SOURCE_ID,
                    SOURCE_URL,
                    DOWNLOAD_URL,
                    imported_at
                ))

                if len(batch) >= BATCH_SIZE:
                    before_changes = conn.total_changes
                    conn.executemany(INSERT_SQL, batch)
                    changed = conn.total_changes - before_changes
                    imported_run += changed
                    skipped_run += len(batch) - changed
                    conn.commit()
                    batch.clear()
                    scanned = imported_run + skipped_run
                    if scanned and scanned % 250000 == 0:
                        elapsed = max(time.time() - started, 0.001)
                        print(
                            f"Processed {scanned:,} rows in this run; "
                            f"new={imported_run:,}; skipped={skipped_run:,}; "
                            f"rate={scanned / elapsed:,.0f} rows/sec"
                        )

            if batch:
                before_changes = conn.total_changes
                conn.executemany(INSERT_SQL, batch)
                changed = conn.total_changes - before_changes
                imported_run += changed
                skipped_run += len(batch) - changed
                conn.commit()
                batch.clear()

        print("\nCreating lookup indexes (this may take a while)...")
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_soil_class_state_district
            ON soil_nutrient_classification(state_name, district_name)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_soil_class_village_code
            ON soil_nutrient_classification(village_code)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_soil_class_year_nutrient
            ON soil_nutrient_classification(observation_year, nutrient_name)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_soil_class_level
            ON soil_nutrient_classification(nutrient_level)
        """)
        conn.commit()

        after = conn.execute(
            "SELECT COUNT(*) FROM soil_nutrient_classification"
        ).fetchone()[0]
        nutrient_rows = conn.execute("""
            SELECT nutrient_name, nutrient_type, COUNT(*)
            FROM soil_nutrient_classification
            GROUP BY nutrient_name, nutrient_type
            ORDER BY nutrient_name
        """).fetchall()
        state_count = conn.execute("""
            SELECT COUNT(DISTINCT state_code)
            FROM soil_nutrient_classification
            WHERE state_code IS NOT NULL
        """).fetchone()[0]
        year_counts = conn.execute("""
            SELECT observation_year, COUNT(*)
            FROM soil_nutrient_classification
            GROUP BY observation_year
            ORDER BY observation_year
        """).fetchall()

        report = {
            "source_csv": str(csv_path),
            "source_id": SOURCE_ID,
            "source_catalogue_url": SOURCE_URL,
            "download_url": DOWNLOAD_URL,
            "target_database": str(DB_PATH),
            "target_table": "soil_nutrient_classification",
            "rows_before_import": before,
            "new_rows_inserted_this_run": imported_run,
            "existing_source_ids_skipped_this_run": skipped_run,
            "rows_missing_source_id": malformed_run,
            "rows_after_import": after,
            "distinct_state_codes": state_count,
            "nutrient_counts": [
                {"nutrient_name": r[0], "nutrient_type": r[1], "rows": r[2]}
                for r in nutrient_rows
            ],
            "year_counts": [
                {"year": r[0], "rows": r[1]} for r in year_counts
            ],
            "value_semantics_status": "unverified_classification_statistic",
            "note": (
                "All rows are preserved by source_record_id. The original value "
                "is retained as text; numeric copy is for filtering only. "
                "No unit is assigned and no value is claimed to be a direct "
                "laboratory measurement."
            ),
            "completed_at_utc": datetime.now(timezone.utc).isoformat()
        }
        report_path = (
            ROOT / "data" / "processed" /
            "national_soil_dataset_audit" / "classification_import_report.json"
        )
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        elapsed = time.time() - started
        print("\nIMPORT COMPLETE")
        print(f"New rows inserted this run: {imported_run:,}")
        print(f"Existing rows skipped: {skipped_run:,}")
        print(f"Rows missing source ID: {malformed_run:,}")
        print(f"Total rows in target table: {after:,}")
        print(f"Distinct state codes: {state_count}")
        print(f"Elapsed: {elapsed / 60:.1f} minutes")
        print(f"Import report: {report_path}")
        print("\nNutrient totals:")
        for name, ntype, count in nutrient_rows:
            print(f" - {name} ({ntype}): {count:,}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
