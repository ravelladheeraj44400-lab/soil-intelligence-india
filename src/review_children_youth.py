
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")

target_id = "SOIL_24cab24d6fb172ca"

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

records = data.get("records", [])

matches = [
    record for record in records
    if record.get("record_id") == target_id
]

if len(matches) != 1:
    raise ValueError(
        f"Expected exactly one record with ID {target_id}, "
        f"but found {len(matches)}. No changes made."
    )

record = matches[0]

if record.get("record_type") != "soil_health_statement":
    raise ValueError("Target is not a soil-health statement. No changes made.")

if record.get("page_number") != 10:
    raise ValueError("Unexpected page number. No changes made.")

if "children" not in record.get("source_statement", "").lower():
    raise ValueError("Source statement does not match. No changes made.")

# Create a backup before modifying the dataset.
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_path = file_path.with_name(
    f"{file_path.stem}_backup_before_children_review_{timestamp}.json"
)

shutil.copy2(file_path, backup_path)

# Update review fields only. Preserve the original source statement.
record["evidence_classification"] = "recommendation"
record["implementation_status"] = "not_established_by_this_source"
record["review_status"] = "source_text_checked"
record["review_note"] = (
    "The CEEW 2024 roadmap recommends including healthy-soil "
    "education in school and college curricula, providing practical "
    "exposure through farmer field-school visits and agricultural "
    "courses, and organising awareness campaigns. The report identifies "
    "MoE, schools, colleges and CSOs as proposed stakeholders. "
    "This source presents these activities as recommendations and "
    "does not establish that they have been implemented."
)
record["relevance_to_use_cases"] = [
    "nodal_agency_intelligence"
]
record["reviewed_at"] = datetime.now(timezone.utc).isoformat()

with open(file_path, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=4, ensure_ascii=False)

print("\nCHILDREN AND YOUTH REVIEW COMPLETED")
print("=" * 50)
print("Record ID:", record["record_id"])
print("Page:", record["page_number"])
print("Classification:", record["evidence_classification"])
print("Implementation:", record["implementation_status"])
print("Review status:", record["review_status"])
print("Backup created:", backup_path)
print("Updated file:", file_path)
