import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config" / "sources.json"
STAMP = datetime.now(timezone.utc).isoformat()

NEW_SOURCES = [
    {
        "source_id": "SHC_DASHBOARD_001",
        "name": "Soil Health Card Official Dashboard",
        "short_name": "SHC Dashboard",
        "source_type": "government_dashboard",
        "category": ["soil_health", "soil_statistics", "agriculture"],
        "url": "https://soilhealth.dac.gov.in/dashboard",
        "country": "India", "priority": "high", "collection_enabled": False,
        "update_frequency_days": 90, "trust_level": "government_source",
        "description": "Official SHC dashboard; statistics, filters, definitions and exports must be inspected before use.",
        "collection_method": "manual_review_or_authorised_export_only",
        "evidence_type": "dashboard_statistics",
        "geographic_resolution": "To be verified",
        "observation_period": "To be verified",
        "data_access_status": "URL registered; content and export/API access not verified",
        "access_method": "Manual review; authorised export/API only",
        "download_verified": False,
        "policy_review": "Required before automated access or reuse",
        "registered_at": STAMP
    },
    {
        "source_id": "SHC_SCHOOL_LIBRARY_001",
        "name": "Soil Health Card School Library",
        "short_name": "SHC School Library",
        "source_type": "government_educational_resource",
        "category": ["soil_education", "soil_health", "learning_resources"],
        "url": "https://soilhealth.dac.gov.in/SchoolLibrary",
        "country": "India", "priority": "medium", "collection_enabled": False,
        "update_frequency_days": 180, "trust_level": "government_source",
        "description": "Official SHC School Library; resource titles, formats, authorship and reuse permissions require inspection.",
        "collection_method": "manual_resource_review",
        "evidence_type": "educational_material",
        "geographic_resolution": "India-wide educational resource",
        "observation_period": "Not applicable; publication dates to be captured per item",
        "data_access_status": "URL registered; library contents not verified",
        "access_method": "Manual review of public resources",
        "download_verified": False,
        "policy_review": "Check copyright and reuse terms for each item",
        "registered_at": STAMP
    },
    {
        "source_id": "SHC_CARD_REFERENCE_IMAGE_001",
        "name": "Official Soil Health Card Reference Image",
        "short_name": "SHC Card Image",
        "source_type": "government_reference_image",
        "category": ["soil_health_card", "reference_image", "soil_education"],
        "url": "https://soilhealth.dac.gov.in/files/images/shccard.jpeg",
        "country": "India", "priority": "medium", "collection_enabled": False,
        "update_frequency_days": 365, "trust_level": "government_source",
        "description": "Official SHC image for visual reference; verify contents, attribution and reuse permission before publishing.",
        "collection_method": "manual_image_review",
        "evidence_type": "reference_image",
        "geographic_resolution": "Not applicable",
        "observation_period": "Not applicable",
        "data_access_status": "Image URL registered; file and reuse rights not verified",
        "access_method": "Direct public image URL, subject to access and reuse terms",
        "download_verified": False,
        "policy_review": "Check copyright and reuse terms before redistribution",
        "registered_at": STAMP
    },
    {
        "source_id": "SHC_LEGACY_MAP_TELANGANA_CYCLE_II_001",
        "name": "Soil Health Card Legacy Map - Telangana Cycle II",
        "short_name": "Telangana Cycle II Legacy Map",
        "source_type": "government_legacy_soil_map",
        "category": ["soil_mapping", "soil_nutrients", "historical_soil_data", "geospatial_data"],
        "url": "https://soilhealth.dac.gov.in/legacy-maps/Cycle_II/TELANGANA/36?view=STATE",
        "country": "India", "priority": "high", "collection_enabled": False,
        "update_frequency_days": 365, "trust_level": "government_source",
        "description": "Official Telangana Cycle II legacy map; layers, legend, nutrient classes, resolution, survey period and export availability require inspection.",
        "collection_method": "manual_map_review_or_authorised_export_only",
        "evidence_type": "historical_geospatial_classification",
        "geographic_resolution": "State map view; underlying resolution to be verified",
        "observation_period": "Cycle II; exact survey period to be verified",
        "data_access_status": "URL registered; map layers and export not verified",
        "access_method": "Manual map review; authorised GIS export/API only",
        "download_verified": False,
        "policy_review": "Required before automated access, extraction or redistribution",
        "registered_at": STAMP
    }
]

def main():
    if not REGISTRY.exists():
        raise SystemExit(f"Registry not found: {REGISTRY}")
    with REGISTRY.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise SystemExit("Invalid registry structure: expected an object with a 'sources' list.")
    existing = {x.get("source_id") for x in data["sources"] if isinstance(x, dict)}
    additions = [x for x in NEW_SOURCES if x["source_id"] not in existing]
    if not additions:
        print("No changes needed. All four resources are already registered.")
        print("Total sources:", len(data["sources"]))
        return
    backup = REGISTRY.with_name(f"sources.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    shutil.copy2(REGISTRY, backup)
    data["sources"].extend(additions)
    temp = REGISTRY.with_suffix(".json.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
        f.write("\n")
    temp.replace(REGISTRY)
    with REGISTRY.open("r", encoding="utf-8") as f:
        verified = json.load(f)
    print("SOIL HEALTH CARD RESOURCES REGISTERED SUCCESSFULLY")
    print("Added:", len(additions))
    for item in additions:
        print("-", item["source_id"], item["short_name"])
    print("Total sources:", len(verified["sources"]))
    print("Backup:", backup)
    print("Automated collection remains DISABLED.")

if __name__ == "__main__":
    main()
