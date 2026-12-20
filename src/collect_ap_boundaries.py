"""
Discover and download Andhra Pradesh administrative boundary layers from APSAC.
Uses the verified global GeoServer OWS endpoint (WFS 2.0).
"""

from __future__ import annotations
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import requests
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "administrative_boundaries" / "andhra_pradesh"
OUT.mkdir(parents=True, exist_ok=True)

OWS = "https://www.apsac.ap.gov.in/geoserver/ows"
HEADERS = {"User-Agent": "SoilIntelligenceIndia/0.1 (research boundary integration)"}
TIMEOUT = 90
PAGE_SIZE = 2000

def get_xml(params):
    r = requests.get(OWS, params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.text

def local(tag):
    return tag.split("}")[-1].lower()

def discover_wfs():
    xml = get_xml({"service": "WFS", "version": "2.0.0", "request": "GetCapabilities"})
    root = ET.fromstring(xml)
    layers = []
    for node in root.iter():
        if local(node.tag) == "featuretype":
            item = {}
            for child in list(node):
                key = local(child.tag)
                if key in ("name", "title", "abstract"):
                    item[key] = (child.text or "").strip()
            if item.get("name"):
                layers.append(item)
    return layers

def classify(layer):
    text = " ".join(layer.get(k, "") for k in ("name", "title", "abstract")).lower()
    # Avoid matching unrelated administrative mentions where possible.
    if "village" in text:
        return "village"
    if "mandal" in text or "tehsil" in text or "taluk" in text or "subdistrict" in text:
        return "mandal"
    if "district" in text:
        return "district"
    if "state" in text:
        return "state"
    return None

def download_geojson(type_name):
    all_features = []
    start = 0
    while True:
        params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": type_name,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": PAGE_SIZE,
            "startIndex": start,
        }
        r = requests.get(OWS, params=params, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        payload = r.json()
        if payload.get("type") != "FeatureCollection":
            raise RuntimeError(f"Unexpected response for {type_name}: {str(payload)[:300]}")
        batch = payload.get("features", [])
        all_features.extend(batch)
        print(f"    Page: {len(batch):,}; total: {len(all_features):,}")
        if len(batch) < PAGE_SIZE:
            break
        start += len(batch)
        time.sleep(0.2)
    return {"type": "FeatureCollection", "name": type_name, "features": all_features}

def main():
    print("APSAC OFFICIAL WFS DISCOVERY")
    print("-" * 45)
    print("Endpoint:", OWS)
    layers = discover_wfs()
    if not layers:
        raise RuntimeError("WFS returned no feature types.")

    for item in layers:
        item["admin_level"] = classify(item)

    catalogue = {
        "source": "Andhra Pradesh Space Applications Centre (APSAC)",
        "endpoint": OWS,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "layers": layers,
        "disclaimer": "APSAC layers are for planning purposes and are not legally valid.",
    }
    cat_path = OUT / "apsac_wfs_layer_catalogue.json"
    cat_path.write_text(json.dumps(catalogue, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nPublished WFS feature types: {len(layers)}")
    for item in layers:
        if item["admin_level"]:
            print(f"[{item['admin_level'].upper():8}] {item['name']} | {item.get('title','')}")

    # Download every clearly classified candidate. This avoids silently picking
    # the wrong similarly named layer; user can later choose the right one.
    candidates = {}
    for level in ("state", "district", "mandal", "village"):
        candidates[level] = [x for x in layers if x["admin_level"] == level]

    report = {
        "source": "APSAC",
        "endpoint": OWS,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "Planning purposes only; not legally valid.",
        "results": [],
    }

    for level, items in candidates.items():
        if not items:
            print(f"\nNo obvious {level} layer identified.")
            continue
        for item in items:
            name = item["name"]
            print(f"\nDownloading {level}: {name}")
            try:
                data = download_geojson(name)
                filename = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)[:100] + ".geojson"
                path = OUT / filename
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                report["results"].append({
                    "level": level, "layer": name,
                    "title": item.get("title", ""),
                    "feature_count": len(data["features"]),
                    "file": str(path.relative_to(ROOT)),
                    "status": "downloaded",
                })
            except Exception as exc:
                report["results"].append({
                    "level": level, "layer": name,
                    "title": item.get("title", ""),
                    "status": "failed", "error": str(exc),
                })
                print("    FAILED:", exc)

    report_path = OUT / "boundary_collection_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nSUMMARY")
    print("-" * 45)
    for result in report["results"]:
        print(
            f"{result['level']:8} | {result['status']:10} | "
            f"{result.get('feature_count', 0):>7,} | {result['layer']}"
        )
    print("\nCatalogue:", cat_path)
    print("Report:", report_path)
    print("Output:", OUT)
    print("\nBoundary coverage is not evidence of soil-measurement coverage.")

if __name__ == "__main__":
    try:
        main()
    except requests.HTTPError as exc:
        print("HTTP ERROR:", exc)
        sys.exit(1)
    except Exception as exc:
        print("ERROR:", exc)
        sys.exit(1)
