#!/usr/bin/env python3
"""Safely add verified soil-data discovery leads to config/sources.json.

This script:
- preserves all existing source entries,
- creates a timestamped backup before writing,
- adds only missing source_id values (safe to rerun),
- keeps collection disabled until access/licensing is verified.
"""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config" / "sources.json"

NEW_SOURCES = [
    {
        "source_id": "SHC_OFFICIAL_PORTAL_001",
        "name": "Soil Health Card Portal",
        "short_name": "Government Soil Health Card",
        "source_type": "government_data_portal",
        "category": [
            "soil_health", "soil_measurements", "soil_nutrients",
            "soil_testing", "agriculture"
        ],
        "url": "https://soilhealth.dac.gov.in/",
        "country": "India",
        "priority": "critical",
        "collection_enabled": False,
        "update_frequency_days": 90,
        "trust_level": "government_source",
        "description": (
            "Ministry of Agriculture and Farmers Welfare Soil Health Card portal. "
            "Potential source of soil sample and nutrient information; bulk export/API "
            "and permitted access method have not been verified."
        ),
        "collection_method": "authorised_export_or_api_only",
        "evidence_type": "measurement_portal",
        "parameters": [
            "pH", "Electrical Conductivity", "Organic Carbon",
            "Nitrogen", "Phosphorus", "Potassium",
            "Sulphur", "Zinc", "Boron", "Iron", "Manganese", "Copper"
        ],
        "geographic_resolution": "Soil sample / location as exposed by authorised records",
        "observation_period": "Record-specific; to be captured per observation",
        "data_access_status": "Portal identified; bulk access not verified",
        "access_method": "Official portal; request authorised bulk export/API",
        "policy_url": "https://support.soilhealth.dac.gov.in/privacy-policy/",
        "policy_review": (
            "Required. Published portal policy prohibits robot/spider/automatic "
            "access; do not scrape. Use only an authorised export or API."
        ),
        "download_verified": False,
        "registered_at": datetime.now(timezone.utc).isoformat()
    },
    {
        "source_id": "DATAFUL_AP_SOIL_HEALTH_001",
        "name": (
            "Soil Health Data: District and Village wise Soil Health "
            "Information for Andhra Pradesh"
        ),
        "short_name": "Dataful AP Soil Health Dataset",
        "source_type": "third_party_dataset_catalogue",
        "category": [
            "soil_health", "soil_measurements", "soil_nutrients",
            "village_level_data", "geospatial_data"
        ],
        "url": "https://dataful.in/datasets/24060/",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 365,
        "trust_level": "third_party_catalogue_requires_source_verification",
        "description": (
            "Dataful catalogue entry attributed to the Ministry of Agriculture and "
            "Farmers Welfare. Catalogue reports 991,074 rows and 22 columns, with "
            "fiscal year, district, village, coordinates and soil parameters. "
            "This is a discovery lead, not yet an imported or independently "
            "verified government source file."
        ),
        "collection_method": "manual_access_and_provenance_review",
        "evidence_type": "candidate_sample_measurements",
        "parameters": [
            "Nitrogen", "Phosphorus", "Potassium", "Sulphur",
            "Organic Carbon", "pH", "Electrical Conductivity",
            "Boron", "Iron", "Zinc", "Copper", "Manganese"
        ],
        "geographic_resolution": "Catalogue claims village and sampling-point coordinates",
        "observation_period": [
            "2015-17", "2017-19", "2019-21",
            "2023-24", "2024-25", "2025-26"
        ],
        "data_access_status": (
            "Catalogue page accessible; dataset marked Exclusive. "
            "Download entitlement, licence and original Ministry file provenance "
            "must be verified."
        ),
        "access_method": "Dataful dataset page; obtain authorised download and provenance",
        "download_verified": False,
        "policy_review": "Required before download, redistribution or automated collection",
        "catalogue_metadata": {
            "reported_rows": 991074,
            "reported_columns": 22,
            "reported_last_updated": "2026-10-27",
            "attributed_organisation": "Ministry of Agriculture and Farmers Welfare"
        },
        "registered_at": datetime.now(timezone.utc).isoformat()
    }
]

def main():
    if not REGISTRY.exists():
        raise SystemExit(f"Registry not found: {REGISTRY}")

    with REGISTRY.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise SystemExit("Invalid registry structure: expected an object with a 'sources' list.")

    existing_ids = {
        item.get("source_id")
        for item in data["sources"]
        if isinstance(item, dict)
    }

    additions = [s for s in NEW_SOURCES if s["source_id"] not in existing_ids]

    if not additions:
        print("No changes needed. Both discovery leads are already registered.")
        print(f"Existing sources: {len(data['sources'])}")
        return

    backup = REGISTRY.with_name(
        f"sources.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    shutil.copy2(REGISTRY, backup)

    data["sources"].extend(additions)

    temp = REGISTRY.with_suffix(".json.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
        f.write("\n")
    temp.replace(REGISTRY)

    # Re-open to validate the written JSON.
    with REGISTRY.open("r", encoding="utf-8") as f:
        verified = json.load(f)

    print("SOURCE REGISTRY UPDATED SUCCESSFULLY")
    print(f"Added: {len(additions)}")
    for item in additions:
        print(f"  - {item['source_id']}: {item['short_name']}")
    print(f"Total sources: {len(verified['sources'])}")
    print(f"Backup: {backup}")

if __name__ == "__main__":
    main()
