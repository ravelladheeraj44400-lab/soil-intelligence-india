import sqlite3, json, csv
from pathlib import Path
from collections import Counter

db_path = Path("data/raw/telangana_soil_atlas/telangana_soil_atlas.sqlite")
out_dir = Path("data/processed/telangana_soil_atlas_audit")
out_dir.mkdir(parents=True, exist_ok=True)

if not db_path.exists():
    raise SystemExit(f"Database not found: {db_path}")

con = sqlite3.connect(db_path)
con.row_factory = sqlite3.Row

tables = [r[0] for r in con.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
)]
if "soil_atlas_features" not in tables:
    raise SystemExit("soil_atlas_features table not found.")

cols = [r[1] for r in con.execute("PRAGMA table_info(soil_atlas_features)")]
required = {"fid", "attributes_json", "geometry_json"}
if not required.issubset(cols):
    raise SystemExit(f"Unexpected table schema. Columns found: {cols}")

total = con.execute("SELECT COUNT(*) FROM soil_atlas_features").fetchone()[0]
distinct_fids = con.execute("SELECT COUNT(DISTINCT fid) FROM soil_atlas_features").fetchone()[0]
null_attrs = con.execute("SELECT COUNT(*) FROM soil_atlas_features WHERE attributes_json IS NULL OR attributes_json=''").fetchone()[0]
null_geometry = con.execute("SELECT COUNT(*) FROM soil_atlas_features WHERE geometry_json IS NULL OR geometry_json=''").fetchone()[0]

districts, mandals, villages, soil_types = Counter(), Counter(), Counter(), Counter()
geometry_types, spatial_refs = Counter(), Counter()
bad_json = 0
sample_records = []

for row in con.execute("SELECT fid, attributes_json, geometry_json FROM soil_atlas_features ORDER BY fid"):
    try:
        a = json.loads(row["attributes_json"] or "{}")
    except Exception:
        bad_json += 1
        continue
    district = (a.get("District") or a.get("D_Name") or "").strip()
    mandal = (a.get("Mandal") or a.get("M_Name") or "").strip()
    village = (a.get("Village") or a.get("V_Name") or "").strip()
    soil_type = (a.get("Soil_Type") or "").strip()
    if district: districts[district] += 1
    if mandal: mandals[(district, mandal)] += 1
    if village: villages[(district, mandal, village)] += 1
    if soil_type: soil_types[soil_type] += 1

    gtxt = row["geometry_json"]
    if gtxt:
        try:
            g = json.loads(gtxt)
            if isinstance(g, dict):
                geometry_types[g.get("type", "ArcGIS geometry (type unspecified)")] += 1
                sr = g.get("spatialReference") or {}
                wkid = sr.get("latestWkid") or sr.get("wkid")
                if wkid is not None:
                    spatial_refs[str(wkid)] += 1
        except Exception:
            bad_json += 1

    if len(sample_records) < 10:
        sample_records.append({
            "fid": row["fid"], "district": district, "mandal": mandal,
            "village": village, "soil_type": soil_type,
            "soil_description": a.get("Soil_Descr"),
            "land_capability": a.get("Land_capab"),
            "rock_type": a.get("ROCK_TYPE"),
            "area": a.get("Area")
        })

def counter_rows(counter, keys):
    rows = []
    for k, n in counter.most_common():
        vals = k if isinstance(k, tuple) else (k,)
        rows.append(dict(zip(keys, vals)) | {"feature_count": n})
    return rows

report = {
    "database": str(db_path),
    "feature_table": "soil_atlas_features",
    "total_rows": total,
    "distinct_fids": distinct_fids,
    "duplicate_fid_count": total - distinct_fids,
    "null_or_empty_attributes": null_attrs,
    "null_or_empty_geometry": null_geometry,
    "invalid_json_count": bad_json,
    "district_feature_counts": counter_rows(districts, ["district"]),
    "district_mandal_feature_counts": counter_rows(mandals, ["district", "mandal"]),
    "unique_district_count": len(districts),
    "unique_district_mandal_count": len(mandals),
    "unique_district_mandal_village_count": len(villages),
    "soil_type_feature_counts": counter_rows(soil_types, ["soil_type"]),
    "geometry_types": dict(geometry_types),
    "geometry_spatial_references": dict(spatial_refs),
    "sample_records": sample_records,
    "interpretation_note": (
        "Counts are feature/polygon counts, not necessarily unique villages or "
        "area totals. Do not treat Soil_Type or Soil_Descr as laboratory nutrient measurements."
    )
}
report_path = out_dir / "validation_report.json"
report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

with (out_dir / "district_coverage.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["district", "feature_count"])
    w.writeheader()
    w.writerows(report["district_feature_counts"])

with (out_dir / "soil_type_counts.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["soil_type", "feature_count"])
    w.writeheader()
    w.writerows(report["soil_type_feature_counts"])

print("\nTELANGANA SOIL ATLAS VALIDATION")
print(f"Rows/features                 : {total:,}")
print(f"Distinct FIDs                 : {distinct_fids:,}")
print(f"Duplicate FIDs                : {total-distinct_fids:,}")
print(f"Missing attributes            : {null_attrs:,}")
print(f"Missing geometries            : {null_geometry:,}")
print(f"Invalid JSON values           : {bad_json:,}")
print(f"Unique districts              : {len(districts):,}")
print(f"Unique district-mandals       : {len(mandals):,}")
print(f"Unique district-mandal-villages: {len(villages):,}")
print("\nDISTRICT FEATURE COUNTS")
for name, n in districts.most_common():
    print(f"  {name}: {n:,}")
print("\nSOIL TYPE FEATURE COUNTS")
for name, n in soil_types.most_common():
    print(f"  {name}: {n:,}")
print("\nGEOMETRY TYPES:", dict(geometry_types))
print("SPATIAL REFERENCES:", dict(spatial_refs))
print(f"\nReport: {report_path}")
print(f"CSV files: {out_dir / 'district_coverage.csv'} and {out_dir / 'soil_type_counts.csv'}")
con.close()
