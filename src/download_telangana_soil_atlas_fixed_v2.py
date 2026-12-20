#!/usr/bin/env python3
"""Resumable Telangana Soil Atlas downloader; compatible with the existing fid schema."""
import json
import sqlite3
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYER_URL = "https://tgrac.telangana.gov.in/arcgis/rest/services/SoilAtlas_Folder/Soil_Atlas/MapServer/1"
OUT_DIR = ROOT / "data" / "raw" / "telangana_soil_atlas"
DB_PATH = OUT_DIR / "telangana_soil_atlas.sqlite"
REPORT_PATH = OUT_DIR / "download_report.json"
BATCH_SIZE = 200
RETRIES = 4
PAUSE = 0.35

def get_json(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "SoilIntelligenceIndia-research/1.0"})
    last_error = None
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=90) as response:
                data = json.loads(response.read().decode("utf-8"))
            if "error" in data:
                raise RuntimeError(json.dumps(data["error"], ensure_ascii=False))
            return data
        except Exception as exc:
            last_error = exc
            if attempt < RETRIES:
                time.sleep(attempt * 1.5)
    raise RuntimeError(f"Request failed after {RETRIES} attempts: {last_error}")

def table_columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}

def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Checking corrected Telangana Soil Atlas layer...")
    metadata = get_json(LAYER_URL, {"f": "pjson"})
    oid_field = metadata.get("objectIdField") or metadata.get("objectIdFieldName")
    if not oid_field:
        oid_field = next((f["name"] for f in metadata.get("fields", [])
                          if f.get("type") == "esriFieldTypeOID"), None)
    if not oid_field:
        raise RuntimeError("Could not identify Object ID field.")
    query_url = LAYER_URL + "/query"
    ids_result = get_json(query_url, {"where": "1=1", "returnIdsOnly": "true", "f": "json"})
    object_ids = sorted(set(ids_result.get("objectIds") or []))
    if not object_ids:
        raise RuntimeError("Corrected layer returned no object IDs.")
    print(f"Layer: {metadata.get('name')}")
    print(f"Object ID field: {oid_field}")
    print(f"Available IDs: {len(object_ids):,}")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS soil_atlas_features (
        fid INTEGER PRIMARY KEY,
        attributes_json TEXT NOT NULL,
        geometry_json TEXT,
        downloaded_at_utc TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS download_batches (
        batch_start_fid INTEGER NOT NULL,
        batch_end_fid INTEGER NOT NULL,
        requested_count INTEGER,
        received_count INTEGER,
        completed_at_utc TEXT,
        PRIMARY KEY(batch_start_fid, batch_end_fid)
    )""")
    feature_cols = table_columns(conn, "soil_atlas_features")
    required = {"fid", "attributes_json", "geometry_json", "downloaded_at_utc"}
    if not required.issubset(feature_cols):
        raise RuntimeError(
            "Existing soil_atlas_features table has an unexpected schema. "
            f"Found columns: {sorted(feature_cols)}. No schema changes were made."
        )

    existing_ids = {int(row[0]) for row in conn.execute("SELECT fid FROM soil_atlas_features")}
    pending = [int(x) for x in object_ids if int(x) not in existing_ids]
    print(f"Already stored: {len(existing_ids):,}")
    print(f"Remaining to download: {len(pending):,}")
    failures = []
    new_this_run = 0

    for pos in range(0, len(pending), BATCH_SIZE):
        batch = pending[pos:pos + BATCH_SIZE]
        start_fid, end_fid = int(batch[0]), int(batch[-1])
        try:
            result = get_json(query_url, {
                "objectIds": ",".join(map(str, batch)),
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json"
            })
            features = result.get("features", [])
            rows = []
            received_ids = set()
            now = datetime.now(timezone.utc).isoformat()
            for feature in features:
                attrs = feature.get("attributes") or {}
                raw_id = attrs.get(oid_field)
                if raw_id is None:
                    continue
                fid = int(raw_id)
                received_ids.add(fid)
                rows.append((
                    fid,
                    json.dumps(attrs, ensure_ascii=False),
                    json.dumps(feature.get("geometry"), ensure_ascii=False)
                        if feature.get("geometry") is not None else None,
                    now
                ))
            conn.executemany("""INSERT OR IGNORE INTO soil_atlas_features
                (fid, attributes_json, geometry_json, downloaded_at_utc)
                VALUES (?, ?, ?, ?)""", rows)
            conn.execute("""INSERT OR REPLACE INTO download_batches
                (batch_start_fid, batch_end_fid, requested_count, received_count, completed_at_utc)
                VALUES (?, ?, ?, ?, ?)""",
                (start_fid, end_fid, len(batch), len(received_ids), now))
            conn.commit()
            new_this_run += len(rows)
            missing = sorted(set(batch) - received_ids)
            if missing:
                failures.append({
                    "first_id": start_fid, "last_id": end_fid,
                    "error": f"{len(missing)} requested IDs absent from response",
                    "missing_ids_sample": missing[:20]
                })
            if (pos // BATCH_SIZE + 1) % 10 == 0 or pos + BATCH_SIZE >= len(pending):
                total = conn.execute("SELECT COUNT(*) FROM soil_atlas_features").fetchone()[0]
                print(f"Progress: {min(pos + len(batch), len(pending)):,}/{len(pending):,} pending processed; stored {total:,}")
            time.sleep(PAUSE)
        except Exception as exc:
            failures.append({"first_id": start_fid, "last_id": end_fid, "error": str(exc)})
            print(f"FAILED {start_fid}-{end_fid}: {exc}")

    stored_count = conn.execute("SELECT COUNT(*) FROM soil_atlas_features").fetchone()[0]
    stored_ids = {int(row[0]) for row in conn.execute("SELECT fid FROM soil_atlas_features")}
    missing_all = sorted(set(map(int, object_ids)) - stored_ids)
    sample = conn.execute("""SELECT
        json_extract(attributes_json, '$.District'),
        json_extract(attributes_json, '$.Mandal'),
        json_extract(attributes_json, '$.Village'),
        json_extract(attributes_json, '$.Soil_Type')
        FROM soil_atlas_features ORDER BY fid LIMIT 5""").fetchall()
    conn.close()

    report = {
        "source_layer": LAYER_URL,
        "layer_name": metadata.get("name"),
        "object_id_field": oid_field,
        "field_names": [f["name"] for f in metadata.get("fields", [])],
        "object_ids_returned": len(object_ids),
        "minimum_object_id": min(object_ids),
        "maximum_object_id": max(object_ids),
        "stored_feature_count": stored_count,
        "new_features_received_this_run": new_this_run,
        "missing_object_id_count": len(missing_all),
        "missing_object_ids_sample": missing_all[:100],
        "failed_batches": failures,
        "sample_locations_and_soil_types": sample,
        "database": str(DB_PATH),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "geometry_requested_spatial_reference": "EPSG:4326"
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nDOWNLOAD SUMMARY")
    print(f"Expected object IDs : {len(object_ids):,}")
    print(f"Stored features     : {stored_count:,}")
    print(f"New this run        : {new_this_run:,}")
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
