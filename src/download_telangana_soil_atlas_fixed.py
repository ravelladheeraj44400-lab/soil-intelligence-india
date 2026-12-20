#!/usr/bin/env python3
"""Resumable Telangana Soil Atlas downloader using the verified corrected layer."""
import json, sqlite3, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYER_URL = "https://tgrac.telangana.gov.in/arcgis/rest/services/SoilAtlas_Folder/Soil_Atlas/MapServer/1"
OUT_DIR = ROOT / "data" / "raw" / "telangana_soil_atlas"
DB_PATH = OUT_DIR / "telangana_soil_atlas.sqlite"
REPORT_PATH = OUT_DIR / "download_report.json"
BATCH_SIZE, RETRIES, PAUSE = 200, 4, 0.35

def get_json(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "SoilIntelligenceIndia-research/1.0"})
    error = None
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.loads(r.read().decode("utf-8"))
            if "error" in data:
                raise RuntimeError(json.dumps(data["error"], ensure_ascii=False))
            return data
        except Exception as e:
            error = e
            if attempt < RETRIES:
                time.sleep(attempt * 1.5)
    raise RuntimeError(f"Request failed after {RETRIES} attempts: {error}")

def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Checking corrected Telangana Soil Atlas layer...")
    meta = get_json(LAYER_URL, {"f": "pjson"})
    oid = meta.get("objectIdField") or meta.get("objectIdFieldName")
    if not oid:
        oid = next((f["name"] for f in meta.get("fields", []) if f.get("type") == "esriFieldTypeOID"), None)
    if not oid:
        raise RuntimeError("Cannot identify Object ID field from layer metadata.")
    fields = [f["name"] for f in meta.get("fields", [])]
    query = LAYER_URL + "/query"
    ids_data = get_json(query, {"where": "1=1", "returnIdsOnly": "true", "f": "json"})
    ids = sorted(set(ids_data.get("objectIds") or []))
    if not ids:
        raise RuntimeError("Corrected layer returned no object IDs.")
    print(f"Layer: {meta.get('name')} | Object ID field: {oid} | IDs: {len(ids):,}")

    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS soil_atlas_features (
        object_id INTEGER PRIMARY KEY, attributes_json TEXT NOT NULL,
        geometry_json TEXT, raw_feature_json TEXT NOT NULL,
        downloaded_at_utc TEXT NOT NULL)""")
    db.commit()
    stored_ids = {r[0] for r in db.execute("SELECT object_id FROM soil_atlas_features")}
    pending = [x for x in ids if x not in stored_ids]
    print(f"Already stored: {len(stored_ids):,} | To download: {len(pending):,}")
    failures, new_count = [], 0

    for pos in range(0, len(pending), BATCH_SIZE):
        batch = pending[pos:pos+BATCH_SIZE]
        try:
            result = get_json(query, {
                "objectIds": ",".join(map(str, batch)),
                "outFields": "*", "returnGeometry": "true",
                "outSR": "4326", "f": "json"
            })
            features = result.get("features", [])
            now = datetime.now(timezone.utc).isoformat()
            rows, got = [], set()
            for feat in features:
                attrs = feat.get("attributes") or {}
                value = attrs.get(oid)
                if value is None:
                    continue
                got.add(int(value))
                rows.append((
                    int(value), json.dumps(attrs, ensure_ascii=False),
                    json.dumps(feat.get("geometry"), ensure_ascii=False) if feat.get("geometry") is not None else None,
                    json.dumps(feat, ensure_ascii=False), now
                ))
            db.executemany("""INSERT OR IGNORE INTO soil_atlas_features
                (object_id,attributes_json,geometry_json,raw_feature_json,downloaded_at_utc)
                VALUES (?,?,?,?,?)""", rows)
            db.commit()
            new_count += len(rows)
            missing = sorted(set(map(int, batch)) - got)
            if missing:
                failures.append({"first_id": batch[0], "last_id": batch[-1],
                                 "error": f"{len(missing)} IDs absent from response",
                                 "missing_ids_sample": missing[:20]})
            if (pos // BATCH_SIZE + 1) % 10 == 0 or pos + BATCH_SIZE >= len(pending):
                total = db.execute("SELECT COUNT(*) FROM soil_atlas_features").fetchone()[0]
                print(f"Progress: {min(pos+len(batch),len(pending)):,}/{len(pending):,}; stored {total:,}")
            time.sleep(PAUSE)
        except Exception as e:
            failures.append({"first_id": batch[0], "last_id": batch[-1], "error": str(e)})
            print(f"FAILED {batch[0]}-{batch[-1]}: {e}")

    count = db.execute("SELECT COUNT(*) FROM soil_atlas_features").fetchone()[0]
    saved = {r[0] for r in db.execute("SELECT object_id FROM soil_atlas_features")}
    missing_all = sorted(set(map(int, ids)) - saved)
    sample = db.execute("""SELECT json_extract(attributes_json,'$.District'),
        json_extract(attributes_json,'$.Mandal'),json_extract(attributes_json,'$.Village'),
        json_extract(attributes_json,'$.Soil_Type') FROM soil_atlas_features LIMIT 5""").fetchall()
    db.close()

    report = {
        "source_layer": LAYER_URL, "layer_name": meta.get("name"),
        "object_id_field": oid, "field_names": fields,
        "object_ids_returned": len(ids), "minimum_object_id": min(ids),
        "maximum_object_id": max(ids), "stored_feature_count": count,
        "new_features_received_this_run": new_count,
        "missing_object_id_count": len(missing_all),
        "missing_object_ids_sample": missing_all[:100],
        "failed_batches": failures, "sample_locations_and_soil_types": sample,
        "database": str(DB_PATH), "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "geometry_requested_spatial_reference": "EPSG:4326"
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nDOWNLOAD SUMMARY")
    print(f"Expected object IDs : {len(ids):,}")
    print(f"Stored features     : {count:,}")
    print(f"New this run        : {new_count:,}")
    print(f"Missing object IDs  : {len(missing_all):,}")
    print(f"Failed batches      : {len(failures):,}")
    print(f"Database            : {DB_PATH}")
    print(f"Report              : {REPORT_PATH}")
    print("STATUS: COMPLETE" if not missing_all and not failures else "STATUS: PARTIAL — rerun to retry missing IDs.")
    print("Sample rows (District, Mandal, Village, Soil_Type):")
    for row in sample:
        print(" ", row)

if __name__ == "__main__":
    main()
