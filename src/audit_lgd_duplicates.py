
import json
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/national_geography/lgd_villages_pages"

groups = defaultdict(list)

for path in sorted(RAW.glob("page_*.json")):
    data = json.loads(path.read_text(encoding="utf-8"))

    for row in data.get("records", []):
        code = str(row.get("villageCode", "")).strip()
        if code:
            groups[code].append(row)

duplicates = {
    code: rows for code, rows in groups.items()
    if len(rows) > 1
}

fields = [
    "villageCode",
    "villageNameEnglish",
    "villageNameLocal",
    "villageCensus2011Code",
    "subdistrictCode",
    "subdistrictNameEnglish",
    "districtCode",
    "districtNameEnglish",
    "stateCode",
    "stateNameEnglish",
]

identical_groups = 0
conflicting_groups = 0

print("=" * 70)
print("LGD DUPLICATE DETAIL AUDIT — READ ONLY")
print("=" * 70)

for code, rows in duplicates.items():
    versions = {
        tuple(str(row.get(field, "")).strip() for field in fields)
        for row in rows
    }

    if len(versions) == 1:
        identical_groups += 1
    else:
        conflicting_groups += 1

print(f"Duplicate code groups:       {len(duplicates):,}")
print(f"Identical duplicate groups:  {identical_groups:,}")
print(f"Conflicting duplicate groups: {conflicting_groups:,}")

print("\nFIRST 15 CONFLICTING GROUPS")

shown = 0
for code, rows in duplicates.items():
    versions = {
        tuple(str(row.get(field, "")).strip() for field in fields)
        for row in rows
    }

    if len(versions) <= 1:
        continue

    print(f"\nVillage code: {code}")
    for row in rows:
        print(
            "  Name:", row.get("villageNameEnglish"),
            "| Subdistrict:", row.get("subdistrictNameEnglish"),
            "| District:", row.get("districtNameEnglish"),
            "| State:", row.get("stateNameEnglish")
        )

    shown += 1
    if shown >= 15:
        break

print("\nAudit complete. No files or database records modified.")
