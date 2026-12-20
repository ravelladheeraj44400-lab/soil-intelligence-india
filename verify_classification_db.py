import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone

DB = Path(r"data/processed/soil_measurements.sqlite")
OUT = Path(r"data/processed/national_soil_dataset_audit/classification_validation_report.json")

if not DB.exists():
    raise SystemExit(f"Database not found: {DB.resolve()}")

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()

tables = [r["name"] for r in cur.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
)]
if "soil_nutrient_classification" not in tables:
    raise SystemExit("Table soil_nutrient_classification was not found.")

count = cur.execute(
    "SELECT COUNT(*) FROM soil_nutrient_classification"
).fetchone()[0]

columns = [r["name"] for r in cur.execute(
    "PRAGMA table_info(soil_nutrient_classification)"
)]
required = {
    "source_record_id", "observation_year", "state_name", "state_code",
    "district_name", "district_code", "block_name", "block_code",
    "village_name", "village_code", "nutrient_type", "nutrient_name",
    "nutrient_level", "original_value", "value_numeric",
    "value_semantics_status", "source_id", "source_url", "download_url"
}
missing = sorted(required - set(columns))
if missing:
    raise SystemExit("Missing expected columns: " + ", ".join(missing))

null_ids = cur.execute("""
    SELECT COUNT(*) FROM soil_nutrient_classification
    WHERE source_record_id IS NULL OR TRIM(source_record_id) = ''
""").fetchone()[0]

distinct_ids = cur.execute("""
    SELECT COUNT(DISTINCT source_record_id)
    FROM soil_nutrient_classification
""").fetchone()[0]

duplicate_groups = cur.execute("""
    SELECT COUNT(*) FROM (
        SELECT source_record_id
        FROM soil_nutrient_classification
        GROUP BY source_record_id
        HAVING COUNT(*) > 1
    )
""").fetchone()[0]

nutrients = [dict(r) for r in cur.execute("""
    SELECT nutrient_name, nutrient_type, COUNT(*) AS records,
           COUNT(DISTINCT nutrient_level) AS distinct_levels,
           MIN(value_numeric) AS min_value,
           MAX(value_numeric) AS max_value
    FROM soil_nutrient_classification
    GROUP BY nutrient_name, nutrient_type
    ORDER BY nutrient_name
""")]

levels = [dict(r) for r in cur.execute("""
    SELECT nutrient_name, nutrient_level, COUNT(*) AS records
    FROM soil_nutrient_classification
    GROUP BY nutrient_name, nutrient_level
    ORDER BY nutrient_name, nutrient_level
""")]

years = [dict(r) for r in cur.execute("""
    SELECT observation_year, COUNT(*) AS records
    FROM soil_nutrient_classification
    GROUP BY observation_year
    ORDER BY observation_year
""")]

states = [dict(r) for r in cur.execute("""
    SELECT state_name, state_code, COUNT(*) AS records,
           COUNT(DISTINCT village_code) AS distinct_villages
    FROM soil_nutrient_classification
    GROUP BY state_name, state_code
    ORDER BY state_name
""")]

samples = [dict(r) for r in cur.execute("""
    SELECT observation_year, state_name, district_name, block_name,
           village_name, village_code, nutrient_name, nutrient_level,
           original_value, value_numeric, value_semantics_status
    FROM soil_nutrient_classification
    WHERE village_name IS NOT NULL AND TRIM(village_name) <> ''
    ORDER BY source_record_id
    LIMIT 20
""")]

result = {
    "validated_at_utc": datetime.now(timezone.utc).isoformat(),
    "database": str(DB.resolve()),
    "table": "soil_nutrient_classification",
    "total_records": count,
    "distinct_source_record_ids": distinct_ids,
    "missing_source_ids": null_ids,
    "duplicate_source_id_groups": duplicate_groups,
    "column_names": columns,
    "nutrient_summary": nutrients,
    "classification_level_counts": levels,
    "year_counts": years,
    "state_summary": states,
    "sample_records": samples,
    "interpretation_warning": (
        "Do not interpret value_numeric as a nutrient concentration until "
        "the source data dictionary and units confirm its meaning."
    )
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
con.close()

print("VALIDATION COMPLETE")
print(f"Total records: {count:,}")
print(f"Distinct source IDs: {distinct_ids:,}")
print(f"Missing source IDs: {null_ids:,}")
print(f"Duplicate source-ID groups: {duplicate_groups:,}")
print(f"Nutrient combinations: {len(nutrients)}")
print(f"Years found: {len(years)}")
print(f"States found: {len(states)}")
print(f"Report: {OUT.resolve()}")
print("\nNutrient summary:")
for row in nutrients:
    print(
        f"- {row['nutrient_name']} ({row['nutrient_type']}): "
        f"{row['records']:,} rows; "
        f"levels={row['distinct_levels']}; "
        f"value range={row['min_value']} to {row['max_value']}"
    )
