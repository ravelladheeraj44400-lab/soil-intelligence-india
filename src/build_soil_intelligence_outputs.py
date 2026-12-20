"""
Soil Intelligence India — build deployable nutrient summaries.

Run from the project root:
    py src/build_soil_intelligence_outputs.py

Reads the existing 6 GB SQLite database without modifying it.
Writes compact, provenance-preserving aggregate CSV/JSON files to:
    data/processed/public_soil_intelligence/
"""
from pathlib import Path
import sqlite3
import csv
import json
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "soil_measurements.sqlite"
OUT = ROOT / "data" / "processed" / "public_soil_intelligence"
OUT.mkdir(parents=True, exist_ok=True)

if not DB.exists():
    raise SystemExit(f"Database not found: {DB}")

con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
con.execute("PRAGMA query_only=ON")
con.execute("PRAGMA temp_store=FILE")

def write_query(filename, sql, params=()):
    path = OUT / filename
    cur = con.execute(sql, params)
    headers = [d[0] for d in cur.description]
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(headers)
        while True:
            rows = cur.fetchmany(50000)
            if not rows:
                break
            w.writerows(rows)
    print(f"Created {path.relative_to(ROOT)}")

# Only source-provided labels/counts are aggregated. No threshold is invented.
write_query(
    "national_nutrient_distribution.csv",
    """
    SELECT nutrient_name, nutrient_type, nutrient_level,
           value_semantics_status, COUNT(*) AS record_count,
           COUNT(DISTINCT state_code) AS states,
           COUNT(DISTINCT district_code) AS districts,
           COUNT(DISTINCT block_code) AS blocks,
           COUNT(DISTINCT village_code) AS villages
    FROM soil_nutrient_classification
    GROUP BY nutrient_name, nutrient_type, nutrient_level, value_semantics_status
    ORDER BY nutrient_name, nutrient_level, value_semantics_status
    """
)

write_query(
    "state_nutrient_distribution.csv",
    """
    SELECT state_name, state_code, nutrient_name, nutrient_type,
           nutrient_level, value_semantics_status,
           COUNT(*) AS record_count,
           COUNT(DISTINCT district_code) AS districts,
           COUNT(DISTINCT block_code) AS blocks,
           COUNT(DISTINCT village_code) AS villages
    FROM soil_nutrient_classification
    GROUP BY state_name, state_code, nutrient_name, nutrient_type,
             nutrient_level, value_semantics_status
    ORDER BY state_name, nutrient_name, nutrient_level
    """
)

write_query(
    "district_nutrient_distribution.csv",
    """
    SELECT state_name, state_code, district_name, district_code,
           nutrient_name, nutrient_type, nutrient_level,
           value_semantics_status, COUNT(*) AS record_count,
           COUNT(DISTINCT block_code) AS blocks,
           COUNT(DISTINCT village_code) AS villages
    FROM soil_nutrient_classification
    GROUP BY state_name, state_code, district_name, district_code,
             nutrient_name, nutrient_type, nutrient_level, value_semantics_status
    ORDER BY state_name, district_name, nutrient_name, nutrient_level
    """
)

write_query(
    "block_nutrient_distribution.csv",
    """
    SELECT state_name, state_code, district_name, district_code,
           block_name, block_code, nutrient_name, nutrient_type,
           nutrient_level, value_semantics_status,
           COUNT(*) AS record_count,
           COUNT(DISTINCT village_code) AS villages
    FROM soil_nutrient_classification
    GROUP BY state_name, state_code, district_name, district_code,
             block_name, block_code, nutrient_name, nutrient_type,
             nutrient_level, value_semantics_status
    ORDER BY state_name, district_name, block_name, nutrient_name, nutrient_level
    """
)

write_query(
    "village_nutrient_distribution.csv",
    """
    SELECT state_name, state_code, district_name, district_code,
           block_name, block_code, village_name, village_code,
           nutrient_name, nutrient_type, nutrient_level,
           value_semantics_status, COUNT(*) AS record_count,
           MIN(observation_year) AS first_observation_year,
           MAX(observation_year) AS last_observation_year,
           GROUP_CONCAT(DISTINCT source_id) AS source_ids,
           GROUP_CONCAT(DISTINCT source_url) AS source_urls
    FROM soil_nutrient_classification
    GROUP BY state_name, state_code, district_name, district_code,
             block_name, block_code, village_name, village_code,
             nutrient_name, nutrient_type, nutrient_level, value_semantics_status
    ORDER BY state_name, district_name, block_name, village_name, nutrient_name
    """
)

# Summary counts and distinct geography from the exact source table.
summary = {
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "database": "soil_measurements.sqlite",
    "table": "soil_nutrient_classification",
    "classification_records": con.execute(
        "SELECT COUNT(*) FROM soil_nutrient_classification"
    ).fetchone()[0],
    "geography": {
        "states_or_uts": con.execute(
            "SELECT COUNT(DISTINCT state_code) FROM soil_nutrient_classification"
        ).fetchone()[0],
        "districts": con.execute(
            "SELECT COUNT(DISTINCT district_code) FROM soil_nutrient_classification"
        ).fetchone()[0],
        "blocks": con.execute(
            "SELECT COUNT(DISTINCT block_code) FROM soil_nutrient_classification"
        ).fetchone()[0],
        "village_codes": con.execute(
            "SELECT COUNT(DISTINCT village_code) FROM soil_nutrient_classification"
        ).fetchone()[0],
    },
    "direct_measurement_records": con.execute(
        "SELECT COUNT(*) FROM soil_measurements"
    ).fetchone()[0],
    "interpretation_warning": (
        "Source-provided classification labels only. The current database marks "
        "value_semantics_status as unverified_classification_statistic. "
        "Do not interpret counts as verified laboratory measurements or apply "
        "deficiency thresholds beyond the source-provided labels."
    )
}
(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2), encoding="utf-8"
)
print(f"Created {OUT / 'summary.json'}")
con.close()
print("DONE. Original database was opened read-only and not modified.")
