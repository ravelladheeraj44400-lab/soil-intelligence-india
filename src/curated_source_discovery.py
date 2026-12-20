
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config" / "sources.json"

CURATED_SOURCES = [
    {
        "source_id": "ICFRE_PUBLIC_CARDS_001",
        "name": "ICFRE Forest Soil Health Card Public Portal",
        "short_name": "ICFRE Forest Soil Cards",
        "source_type": "government_data_portal",
        "category": ["soil_health", "forest_soils", "soil_measurements"],
        "url": "https://forestsoilhealthcards.icfre.gov.in/LoginRedirect?action=HealthCardPublic",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 90,
        "trust_level": "government_source",
        "description": "Public lookup portal for forest soil health cards. State and forest-division-based access to soil health information.",
        "collection_method": "manual_portal_review",
        "evidence_type": "measurement_portal",
        "parameters": ["12 soil health parameters; individual parameter names require portal verification"],
        "geographic_resolution": "State and forest division; sampling-site level where displayed",
        "observation_period": "Not yet established",
        "data_access_status": "Public lookup page identified; bulk raw-data access not verified",
        "access_method": "Public web portal",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "ICFRE_PORTAL_INDEX_001",
        "name": "ICFRE Forest Soil Health Card Portal",
        "short_name": "ICFRE Forest Soil Portal",
        "source_type": "government_data_portal",
        "category": ["forest_soils", "soil_sampling", "soil_health"],
        "url": "https://forestsoilhealthcards.icfre.gov.in/index.jsp",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 90,
        "trust_level": "government_source",
        "description": "Portal information about forest soil health card activities, sampling coverage and participating institutions.",
        "collection_method": "manual_portal_review",
        "evidence_type": "measurement_portal",
        "parameters": ["Soil health parameters; exact list to be verified"],
        "geographic_resolution": "State, forest division and sampling site",
        "observation_period": "Not yet established",
        "data_access_status": "Portal page identified; underlying records not yet extracted",
        "access_method": "Web portal",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "NRSC_SOILS_OVERVIEW_001",
        "name": "NRSC Soil Applications Overview",
        "short_name": "NRSC Soil Overview",
        "source_type": "government_research_portal",
        "category": ["soil_mapping", "soil_properties", "geospatial_data"],
        "url": "https://www.nrsc.gov.in/nrscnew/Apps_Soils_Overview.php",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 180,
        "trust_level": "government_source",
        "description": "NRSC information on soil mapping, soil carbon dynamics and selected high-resolution soil mapping projects.",
        "collection_method": "manual_resource_review",
        "evidence_type": "geospatial_dataset",
        "parameters": ["Soil properties", "Soil carbon", "Salt-affected soils", "Waterlogging", "Soil erosion"],
        "geographic_resolution": "Selected project areas; mapping scales vary",
        "observation_period": "Project-specific; to be verified for each dataset",
        "data_access_status": "Dataset descriptions identified; individual data access to be verified",
        "access_method": "NRSC website and linked geospatial services",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "NRSC_SOIL_APPS_001",
        "name": "NRSC Soil Applications and Soil Health Mapping",
        "short_name": "NRSC Soil Applications",
        "source_type": "government_research_portal",
        "category": ["soil_health", "soil_mapping", "nutrient_mapping"],
        "url": "https://www.nrsc.gov.in/nrscnew/Apps_Soils_Apps.php?lang_code=en",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 180,
        "trust_level": "government_source",
        "description": "Information on soil health mapping, land degradation mapping and nutrient maps developed through NRSC projects.",
        "collection_method": "manual_resource_review",
        "evidence_type": "geospatial_dataset",
        "parameters": ["Nutrients", "Soil degradation", "Salt-affected soils", "Waterlogging"],
        "geographic_resolution": "District and project-area products; varies by dataset",
        "observation_period": "Multiple project cycles; individual dates must be captured",
        "data_access_status": "Project descriptions available; downloadable datasets not yet verified",
        "access_method": "NRSC website and linked portals",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "NRSC_SOIL_SENSORS_001",
        "name": "NRSC Soil Mapping Sensors and Methodology",
        "short_name": "NRSC Soil Sensors",
        "source_type": "government_research_portal",
        "category": ["soil_remote_sensing", "soil_mapping", "soil_properties"],
        "url": "https://www.nrsc.gov.in/nrscnew/Apps_Soils_Sensors.php",
        "country": "India",
        "priority": "medium",
        "collection_enabled": False,
        "update_frequency_days": 180,
        "trust_level": "government_source",
        "description": "Information on satellite and remote-sensing inputs used in soil mapping and soil-property estimation.",
        "collection_method": "manual_resource_review",
        "evidence_type": "methodology",
        "parameters": ["Soil texture", "Organic carbon", "Inorganic carbon", "Bulk density", "Nutrient status"],
        "geographic_resolution": "Mapping scales vary from approximately 1:250,000 to 1:12,500 in described projects",
        "observation_period": "Project-specific",
        "data_access_status": "Methodology page identified; underlying datasets to be located",
        "access_method": "NRSC website",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "NRSC_INDIAN_SOIL_DATASETS_001",
        "name": "NRSC Indian Soil Datasets",
        "short_name": "Indian Soil Datasets",
        "source_type": "government_geospatial_dataset",
        "category": ["soil_carbon", "soil_depth", "soil_texture", "geospatial_data"],
        "url": "https://www.nrsc.gov.in/nrscnew/Apps_Earth_terre_More.php?lang_code=en",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 365,
        "trust_level": "government_source",
        "description": "NRSC-described national soil products including soil depth, texture and soil carbon density grids.",
        "collection_method": "manual_dataset_review",
        "evidence_type": "geospatial_dataset",
        "parameters": ["Soil depth", "Soil texture", "Mean soil carbon density"],
        "geographic_resolution": "National gridded products; some described at approximately 5 km resolution",
        "observation_period": "Product-specific historical reference years",
        "data_access_status": "Dataset descriptions identified; direct downloads and service endpoints require verification",
        "access_method": "NRSC and Bhuvan-linked resources",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "BHUVAN_KYR_001",
        "name": "Bhuvan Know Your Resources",
        "short_name": "Bhuvan KYR",
        "source_type": "government_geospatial_portal",
        "category": ["soil_maps", "land_resources", "geospatial_data"],
        "url": "https://bhuvanlite.nrsc.gov.in/kyrdemo/",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 180,
        "trust_level": "government_source",
        "description": "Bhuvan guide to natural-resource layers and thematic applications, including soil maps and land-degradation resources.",
        "collection_method": "manual_resource_review",
        "evidence_type": "geospatial_catalogue",
        "parameters": ["Soil map layers; individual layer attributes require verification"],
        "geographic_resolution": "Layer-dependent",
        "observation_period": "Layer-dependent",
        "data_access_status": "Resource guide identified; individual layer access must be checked",
        "access_method": "Bhuvan web applications and map services",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "BHUVAN_NBSSLUP_SOILMAP_001",
        "name": "Bhuvan NBSS&LUP Soil Map Application",
        "short_name": "Bhuvan Soil Maps",
        "source_type": "government_geospatial_portal",
        "category": ["soil_maps", "soil_classification", "geospatial_data"],
        "url": "https://bhuvan-app1.nrsc.gov.in/jsa/",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 180,
        "trust_level": "government_source",
        "description": "Bhuvan soil-map application referenced by the NRSC Know Your Resources guide.",
        "collection_method": "manual_resource_review",
        "evidence_type": "geospatial_dataset",
        "parameters": ["Soil map attributes to be verified from application layers"],
        "geographic_resolution": "Layer-dependent",
        "observation_period": "Not yet established",
        "data_access_status": "Application URL identified; layer access and download not verified",
        "access_method": "Bhuvan map application",
        "download_verified": False,
        "policy_review": "Required before automated collection"
    },
    {
        "source_id": "ICAR_ANNUAL_REPORT_2025_26_001",
        "name": "ICAR Annual Report 2025-26",
        "short_name": "ICAR Annual Report",
        "source_type": "government_research_publication",
        "category": ["soil_spectral_library", "soil_research", "soil_properties"],
        "url": "https://www.icar.gov.in/sites/default/files/2026-11/ICAR%20Annual%20Report%202025-26%20English.pdf",
        "country": "India",
        "priority": "high",
        "collection_enabled": False,
        "update_frequency_days": 365,
        "trust_level": "government_source",
        "description": "ICAR annual report containing evidence about national soil research initiatives, including the National Soil Spectral Library.",
        "collection_method": "pdf_extraction",
        "evidence_type": "research_evidence",
        "parameters": ["Vis-NIR spectra", "MIR spectra", "Soil properties referenced in the report"],
        "geographic_resolution": "National research resource; individual sample locations require verification",
        "observation_period": "Report year 2025-26",
        "data_access_status": "Report URL identified; direct spectral-library portal endpoint not yet verified",
        "access_method": "PDF publication",
        "download_verified": False,
        "policy_review": "Review publication and linked resources before extraction"
    }
]


def main():
    if not REGISTRY.exists():
        raise FileNotFoundError(
            f"Source registry not found: {REGISTRY}"
        )

    with open(REGISTRY, "r", encoding="utf-8") as file:
        data = json.load(file)

    sources = data.get("sources", [])

    existing_ids = {
        source.get("source_id")
        for source in sources
    }

    new_sources = [
        source
        for source in CURATED_SOURCES
        if source["source_id"] not in existing_ids
    ]

    if not new_sources:
        print("No new curated sources to add.")
        print(f"Existing registered sources: {len(sources)}")
        return

    # Create a timestamped backup before modifying the registry.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = REGISTRY.with_name(
        f"sources_backup_{timestamp}.json"
    )
    shutil.copy2(REGISTRY, backup)

    checked_at = datetime.now(timezone.utc).isoformat()

    for source in new_sources:
        source["registered_at"] = checked_at
        sources.append(source)

    data["sources"] = sources

    with open(REGISTRY, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

    print("\nCURATED SOURCE REGISTRY UPDATED")
    print("--------------------------------")
    print(f"New curated sources added: {len(new_sources)}")
    print(f"Previously registered sources preserved: {len(existing_ids)}")
    print(f"Total registered sources: {len(sources)}")
    print(f"Backup created: {backup}")

    print("\nADDED SOURCES:")
    for source in new_sources:
        print(
            f"{source['source_id']} | "
            f"{source['short_name']} | "
            f"{source['evidence_type']}"
        )

    print("\nNote: Automated collection is disabled for these entries")
    print("until access methods and collection permissions are reviewed.")


if __name__ == "__main__":
    main()
