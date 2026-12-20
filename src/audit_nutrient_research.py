"""
Read-only audit of Soil Intelligence India nutrient research records.

Run from project root:
    py src/audit_nutrient_research.py
"""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "processed" / "soil_parameter_knowledge.json"
RAW_DIR = ROOT / "data" / "raw" / "nutrient_research"

if not DATA_FILE.exists():
    raise SystemExit(f"Research file not found: {DATA_FILE}")

try:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
except Exception as exc:
    raise SystemExit(f"Could not read JSON: {exc}")

if isinstance(data, dict):
    records = data.get("records", [])
elif isinstance(data, list):
    records = data
else:
    records = []

categories = Counter()
parameters = Counter()
sources = Counter()
statuses = Counter()
missing_url = 0
missing_quote = 0
missing_parameter = 0
bad_urls = 0
ids = Counter()

for row in records:
    if not isinstance(row, dict):
        continue
    categories[str(row.get("category") or "[missing category]")] += 1
    parameters[str(row.get("parameter") or "[missing parameter]")] += 1
    sources[str(row.get("source_name") or "[missing source]")] += 1
    statuses[str(row.get("review_status") or "[missing status]")] += 1
    if not str(row.get("source_url") or "").strip():
        missing_url += 1
    elif not str(row.get("source_url")).startswith(("https://", "http://")):
        bad_urls += 1
    if not str(row.get("evidence_quote") or "").strip():
        missing_quote += 1
    if not str(row.get("parameter") or "").strip():
        missing_parameter += 1
    if row.get("record_id"):
        ids[str(row["record_id"])] += 1

raw_files = list(RAW_DIR.glob("*.md")) if RAW_DIR.exists() else []
duplicate_ids = sum(n - 1 for n in ids.values() if n > 1)

print("=" * 68)
print("NUTRIENT RESEARCH DATA AUDIT — READ ONLY")
print("=" * 68)
print(f"Total records:                  {len(records):,}")
print(f"Unique record IDs:              {len(ids):,}")
print(f"Duplicate record IDs:           {duplicate_ids:,}")
print(f"Raw Markdown source files:      {len(raw_files):,}")
print(f"Records missing source URL:     {missing_url:,}")
print(f"Records with invalid URL form:  {bad_urls:,}")
print(f"Records missing evidence quote: {missing_quote:,}")
print(f"Records missing parameter:      {missing_parameter:,}")

print("\nRECORDS BY CATEGORY")
for key, count in categories.most_common():
    print(f"{key:<32} {count:>8,}")

print("\nRECORDS BY PARAMETER")
for key, count in parameters.most_common():
    print(f"{key:<32} {count:>8,}")

print("\nRECORDS BY SOURCE")
for key, count in sources.most_common():
    print(f"{key:<60} {count:>8,}")

print("\nREVIEW STATUS")
for key, count in statuses.most_common():
    print(f"{key:<32} {count:>8,}")

print("\nNo files or records were modified.")
