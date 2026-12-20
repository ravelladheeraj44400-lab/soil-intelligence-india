
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "SOIL_042f1a942c5dce8e"

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

matches = [
    r for r in data.get("records", [])
    if r.get("record_id") == target_id
]

if len(matches) != 1:
    raise ValueError(f"Expected one record, found {len(matches)}.")

record = matches[0]

if record.get("record_type") != "soil_health_statement":
    raise ValueError("Unexpected record type.")

if record.get("page_number") != 11:
    raise ValueError("Unexpected page number.")

if "Agroecological Learning Centres" not in record.get("source_statement", ""):
    raise ValueError("Source statement mismatch.")

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_path = file_path.with_name(
    f"{file_path.stem}_backup_before_alc_review_{timestamp}.json"
)

shutil.copy2(file_path, backup_path)

record["evidence_classification"] = "proposal"
record["implementation_status"] = "not_established_by_this_source"
record["review_status"] = "source_text_checked"

record["review_note"] = (
    "The CEEW 2024 roadmap proposes establishing Agroecological "
    "Learning Centres within KVKs to strengthen knowledge exchange "
    "between researchers, extension workers and farmers. The report "
    "identifies MoAFW, extension officers, Farmer Field Schools and "
    "KVKs as proposed stakeholders. This source does not establish "
    "that these centres have been established or implemented."
)

record["relevance_to_use_cases"] = [
    "national_soil_health_mapping",
    "nodal_agency_intelligence"
]

record["reviewed_at"] = datetime.now(timezone.utc).isoformat()

with open(file_path, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=4, ensure_ascii=False)

print("\nAGROECOLOGICAL LEARNING CENTRES REVIEW COMPLETED")
print("=" * 55)
print("Record ID:", target_id)
print("Classification:", record["evidence_classification"])
print("Implementation:", record["implementation_status"])
print("Review:", record["review_status"])
print("Relevance:", record["relevance_to_use_cases"])
print("Backup:", backup_path)
