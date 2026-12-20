
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_FILE = ROOT / "config" / "sources.json"


NATIONAL_SOURCES = [
    {
        "source_id": "NBSSLUP_BHOOMI_001",
        "name": "ICAR National Bureau of Soil Survey and Land Use Planning",
        "short_name": "NBSS&LUP BHOOMI",
        "source_type": "government_research_institution",
        "category": [
            "soil_maps", "soil_texture", "soil_ph",
            "soil_organic_carbon", "soil_nutrients",
            "geospatial_data", "administrative_boundaries"
        ],
        "url": "https://bhoomigeoportal-nbsslup.in/",
        "country": "India",
        "priority": "critical",
        "collection_enabled": True,
        "update_frequency_days": 90,
        "trust_level": "government_research_source",
        "description": "National soil geospatial information and thematic layers.",
        "collection_method": "portal_inspection",
        "access_status": "to_be_assessed",
        "data_formats": [],
        "geographical_coverage": ["India"],
        "last_checked": None
    },
    {
        "source_id": "ICFRE_FOREST_SOIL_001",
        "name": "Indian Council of Forestry Research and Education",
        "short_name": "ICFRE Forest Soil Health Card",
        "source_type": "government_research_institution",
        "category": [
            "forest_soil_health", "soil_samples",
            "soil_nutrients", "soil_testing"
        ],
        "url": "https://forestsoilhealthcards.icfre.gov.in/",
        "country": "India",
        "priority": "high",
        "collection_enabled": True,
        "update_frequency_days": 90,
        "trust_level": "government_research_source",
        "description": "Forest soil-health cards and forest division soil sample information.",
        "collection_method": "portal_inspection",
        "access_status": "public_portal_access_to_be_assessed",
        "data_formats": [],
        "geographical_coverage": ["India"],
        "last_checked": None
    },
    {
        "source_id": "NRSC_BHUVAN_001",
        "name": "National Remote Sensing Centre",
        "short_name": "ISRO Bhuvan",
        "source_type": "government_geospatial_portal",
        "category": [
            "soil_maps", "geospatial_data",
            "land_resources", "soil_erosion",
            "administrative_boundaries"
        ],
        "url": "https://bhuvan.nrsc.gov.in/bhuvan_links.html",
        "country": "India",
        "priority": "high",
        "collection_enabled": True,
        "update_frequency_days": 90,
        "trust_level": "government_source",
        "description": "Indian geoportal providing thematic maps and geospatial services.",
        "collection_method": "portal_inspection",
        "access_status": "terms_and_permissions_to_be_assessed",
        "data_formats": ["OGC services"],
        "geographical_coverage": ["India"],
        "last_checked": None
    },
    {
        "source_id": "NRSC_THEMATIC_001",
        "name": "National Remote Sensing Centre Thematic Maps",
        "short_name": "NRSC Thematic Maps",
        "source_type": "government_geospatial_dataset",
        "category": [
            "soil_erosion", "salt_affected_soils",
            "waterlogging", "land_degradation",
            "geospatial_data"
        ],
        "url": "https://www.nrsc.gov.in/nrscnew/Dataproducts_Thematic_overview.php?lang_code=en",
        "country": "India",
        "priority": "high",
        "collection_enabled": True,
        "update_frequency_days": 180,
        "trust_level": "government_source",
        "description": "NRSC thematic map products and geospatial services.",
        "collection_method": "portal_inspection",
        "access_status": "terms_and_permissions_to_be_assessed",
        "data_formats": ["OGC services"],
        "geographical_coverage": ["India"],
        "last_checked": None
    },
    {
        "source_id": "DATA_GOV_IN_001",
        "name": "Open Government Data Platform India",
        "short_name": "data.gov.in",
        "source_type": "government_open_data_portal",
        "category": [
            "government_datasets", "soil_health",
            "agriculture", "environment", "geography"
        ],
        "url": "https://data.gov.in/",
        "country": "India",
        "priority": "high",
        "collection_enabled": True,
        "update_frequency_days": 30,
        "trust_level": "government_source",
        "description": "Government datasets and web services/API catalogue.",
        "collection_method": "portal_inspection",
        "access_status": "public_portal_access_to_be_assessed",
        "data_formats": ["CSV", "JSON", "API"],
        "geographical_coverage": ["India"],
        "last_checked": None
    },
    {
        "source_id": "ICAR_KNOWLEDGE_001",
        "name": "Indian Council of Agricultural Research",
        "short_name": "ICAR Knowledge Resources",
        "source_type": "government_research_institution",
        "category": [
            "soil_research", "agricultural_research",
            "publications", "research_institutions"
        ],
        "url": "https://icar.org.in/en/knowledge-resources-2",
        "country": "India",
        "priority": "high",
        "collection_enabled": True,
        "update_frequency_days": 90,
        "trust_level": "government_research_source",
        "description": "ICAR publications, journals, books, reports and digital resources.",
        "collection_method": "portal_inspection",
        "access_status": "public_portal_access_to_be_assessed",
        "data_formats": ["HTML", "PDF"],
        "geographical_coverage": ["India"],
        "last_checked": None
    }
]


def load_registry():
    if not REGISTRY_FILE.exists():
        return {"sources": []}

    with open(REGISTRY_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError("Invalid source registry structure.")

    return data


def save_registry(data):
    REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)

    backup = REGISTRY_FILE.with_name(
        f"sources_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )

    if REGISTRY_FILE.exists():
        backup.write_bytes(REGISTRY_FILE.read_bytes())

    temp_file = REGISTRY_FILE.with_suffix(".tmp")

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

    temp_file.replace(REGISTRY_FILE)


def register_national_sources():
    data = load_registry()
    sources = data["sources"]

    existing_ids = {
        source.get("source_id")
        for source in sources
        if isinstance(source, dict)
    }

    added = 0
    skipped = 0

    for source in NATIONAL_SOURCES:
        if source["source_id"] in existing_ids:
            skipped += 1
            continue

        sources.append(source)
        added += 1

    if added:
        save_registry(data)

    print("=" * 55)
    print("NATIONAL SOURCE REGISTRY")
    print("=" * 55)
    print("New sources added:", added)
    print("Existing sources preserved:", skipped)
    print("Total registered sources:", len(sources))
    print("Registry:", REGISTRY_FILE)


if __name__ == "__main__":
    register_national_sources()
