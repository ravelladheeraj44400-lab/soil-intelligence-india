
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "SOIL_ac124d56cd1628a2"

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

if "Biolabs" not in record.get("source_statement", ""):
    raise ValueError("Source statement mismatch.")

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_path = file_path.with_name(
    f"{file_path.stem}_backup_before_biolabs_review_{timestamp}.json"
)

shutil.copy2(file_path, backup_path)

record["evidence_classification"] = "proposal"
record["implementation_status"] = "not_established_by_this_source"
record["review_status"] = "source_text_checked"

record["review_note"] = (
    "The CEEW 2024 roadmap proposes decentralised soil-testing "
    "laboratories or Biolabs to provide farmers with tests covering "
    "soil, seeds, pest control and water. It also proposes capacity "
    "building and farmer training in soil self-assessment. Proposed "
    "stakeholders include ICAR, MoAFW, investors, research institutions, "
    "soil scientists, CSOs, lead farmers and extension officers. "
    "This source does not establish that the proposed infrastructure "
    "has been implemented."
)

record["relevance_to_use_cases"] = [
    "national_soil_health_mapping",
    "nodal_agency_intelligence"
]

record["reviewed_at"] = datetime.now(timezone.utc).isoformat()

with open(file_path, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=4, ensure_ascii=False)

print("\nBIOLABS REVIEW COMPLETED")
print("=" * 50)
print("Record ID:", target_id)
print("Classification:", record["evidence_classification"])
print("Implementation:", record["implementation_status"])
print("Review:", record["review_status"])
print("Relevance:", record["relevance_to_use_cases"])
print("Backup:", backup_path)

