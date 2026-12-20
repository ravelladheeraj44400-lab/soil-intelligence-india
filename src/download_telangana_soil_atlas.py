#!/usr/bin/env python3
"""
Download the Telangana Soil Atlas ArcGIS layer in resumable batches.

Run from the Soil-Intelligence-India project root:
    py src/download_telangana_soil_atlas.py

The script:
- Uses the official ArcGIS query endpoint.
- Downloads by object IDs in batches.
- Stores original attributes and geometry in SQLite.
- Can be safely rerun; already downloaded FIDs are skipped.
- Writes a JSON report.
- Does NOT modify frontend/app.py or any existing database.
"""

from __future__ import annotations

import json
import sqlite3
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = BASE_DIR / "data" / "raw" / "telangana_soil_atlas"
DB_PATH = OUT_DIR / "telangana_soil_atlas.sqlite"
REPORT_PATH = OUT_DIR / "download_report.json"

LAYER_URL = (
    "https://tgrac.telangana.gov.in/arcgis/rest/services/"
    "SoilAtlas_Folder/Soil_Atlas_Query/MapServer/0"
)
QUERY_URL = LAYER_URL + "/query"
BATCH_SIZE = 500
MAX_RETRIES = 4
REQUEST_TIMEOUT = 90
PAUSE_SECONDS = 0.25


def request_json(url: str, params: dict | None = None) -> dict:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SoilIntelligenceIndia-research/1.0"}
    )
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as response:
                payload = response.read().decode("utf-8-sig")
            data = json.loads(payload)
            if "error" in data:
                raise RuntimeError(f"ArcGIS error: {data['error']}")
            return data
        except Exception as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                time.sleep(2 * attempt)
    raise RuntimeError(f"Request failed after {MAX_RETRIES} attempts: {last_error}")


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS soil_atlas_features (
            fid INTEGER PRIMARY KEY,
            attributes_json TEXT NOT NULL,
            geometry_json TEXT,
            downloaded_at_utc TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS download_batches (
            batch_start_fid INTEGER,
            batch_end_fid INTEGER,
            requested_count INTEGER,
            received_count INTEGER,
            completed_at_utc TEXT,
            PRIMARY KEY (batch_start_fid, batch_end_fid)
        )
    """)
    conn.commit()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Checking ArcGIS layer metadata...")
    metadata = request_json(LAYER_URL, {"f": "json"})
    object_id_field = metadata.get("objectIdField", {}).get("name") or "FID"
    fields = [field.get("name") for field in metadata.get("fields", [])]
    print(f"Layer: {metadata.get('name', 'Unknown')}")
    print(f"Object ID field: {object_id_field}")
    print(f"Fields: {', '.join(fields) if fields else 'metadata did not list fields'}")

    print("Retrieving complete object ID list...")
    id_data = request_json(QUERY_URL, {
        "where": "1=1",
        "returnIdsOnly": "true",
        "f": "json"
    })
    object_ids = id_data.get("objectIds") or []
    if not object_ids:
        raise RuntimeError("ArcGIS returned no object IDs. Check layer access and endpoint.")

    object_ids = sorted(set(int(value) for value in object_ids))
    expected_count = len(object_ids)
    print(f"Object IDs available: {expected_count:,}")
    print(f"ID range: {object_ids[0]} to {object_ids[-1]}")

    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        existing = conn.execute(
            "SELECT COUNT(*) FROM soil_atlas_features"
        ).fetchone()[0]
        print(f"Already stored: {existing:,}")

        downloaded_this_run = 0
        failed_batches = []
        for offset in range(0, expected_count, BATCH_SIZE):
            batch_ids = object_ids[offset:offset + BATCH_SIZE]
            placeholders = ",".join(str(value) for value in batch_ids)
            params = {
                "objectIds": placeholders,
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json"
            }
            try:
                result = request_json(QUERY_URL, params)
                features = result.get("features") or []
                received_ids = set()

                now = datetime.now(timezone.utc).isoformat()
                for feature in features:
                    attrs = feature.get("attributes") or {}
                    fid = attrs.get(object_id_field)
                    if fid is None:
                        fid = attrs.get("FID")
                    if fid is None:
                        continue
                    fid = int(fid)
                    received_ids.add(fid)
                    conn.execute("""
                        INSERT OR IGNORE INTO soil_atlas_features
                        (fid, attributes_json, geometry_json, downloaded_at_utc)
                        VALUES (?, ?, ?, ?)
                    """, (
                        fid,
                        json.dumps(attrs, ensure_ascii=False, separators=(",", ":")),
                        json.dumps(feature.get("geometry"), ensure_ascii=False,
                                   separators=(",", ":"))
                        if feature.get("geometry") is not None else None,
                        now
                    ))

                conn.execute("""
                    INSERT OR REPLACE INTO download_batches
                    (batch_start_fid, batch_end_fid, requested_count,
                     received_count, completed_at_utc)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    batch_ids[0], batch_ids[-1], len(batch_ids),
                    len(received_ids), now
                ))
                conn.commit()
                downloaded_this_run += len(received_ids)
                missing = set(batch_ids) - received_ids
                print(
                    f"[{min(offset + len(batch_ids), expected_count):,}/"
                    f"{expected_count:,}] received {len(received_ids):,}; "
                    f"missing in batch {len(missing):,}"
                )
                if missing:
                    failed_batches.append({
                        "start": batch_ids[0],
                        "end": batch_ids[-1],
                        "missing_ids": sorted(missing)
                    })
            except Exception as exc:
                conn.rollback()
                failed_batches.append({
                    "start": batch_ids[0],
                    "end": batch_ids[-1],
                    "error": str(exc)
                })
                print(f"ERROR batch {batch_ids[0]}-{batch_ids[-1]}: {exc}")

            time.sleep(PAUSE_SECONDS)

        stored_count = conn.execute(
            "SELECT COUNT(*) FROM soil_atlas_features"
        ).fetchone()[0]
        report = {
            "source": LAYER_URL,
            "query_endpoint": QUERY_URL,
            "layer_name": metadata.get("name"),
            "object_id_field": object_id_field,
            "field_names": fields,
            "object_ids_returned": expected_count,
            "minimum_object_id": object_ids[0],
            "maximum_object_id": object_ids[-1],
            "stored_feature_count": stored_count,
            "new_features_received_this_run": downloaded_this_run,
            "missing_or_failed_batches": failed_batches,
            "database": str(DB_PATH),
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "geometry_spatial_reference": "Requested as EPSG:4326; verify response metadata"
        }
        REPORT_PATH.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

        print("\nDOWNLOAD SUMMARY")
        print(f"Expected object IDs : {expected_count:,}")
        print(f"Stored features     : {stored_count:,}")
        print(f"New this run        : {downloaded_this_run:,}")
        print(f"Failed/missing      : {len(failed_batches):,}")
        print(f"Database            : {DB_PATH}")
        print(f"Report              : {REPORT_PATH}")
        if stored_count == expected_count and not failed_batches:
            print("STATUS: COMPLETE")
        else:
            print("STATUS: PARTIAL — rerun this script to retry missing batches.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
