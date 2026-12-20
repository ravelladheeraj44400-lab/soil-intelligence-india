
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "AGENCY_2c4eb43b7c84023b"

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

matches = [
    record for record in data.get("records", [])
    if record.get("record_id") == target_id
]

if len(matches) != 1:
    raise ValueError(f"Expected one record, found {len(matches)}.")

record = matches[0]

if record.get("record_type") != "agency_mention":
    raise ValueError("Unexpected record type. No changes made.")

if record.get("page_number") != 10:
    raise ValueError("Unexpected page. No changes made.")

if "Strengthen local governance" not in record.get("source_statement", ""):
    raise ValueError("Source statement mismatch. No changes made.")

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_path = file_path.with_name(
    f"{file_path.stem}_backup_before_governance_review_{timestamp}.json"
)

shutil.copy2(file_path, backup_path)

record["evidence_classification"] = "proposal"
record["implementation_status"] = "not_established_by_this_source"
record["review_status"] = "source_text_checked"
record["review_note"] = (
    "The CEEW 2024 roadmap proposes strengthening local governance "
    "by embedding healthy soil into local governance bodies and plans, "
    "including GPDP and Water Security Planning. The listed agencies "
    "and organisations are proposed stakeholders. This report does "
    "not establish that these proposed responsibilities have been "
    "formally assigned or implemented. Agency role remains unverified."
)
record["relevance_to_use_cases"] = [
    "national_soil_health_mapping",
    "nodal_agency_intelligence"
]
record["role_is_verified"] = False
record["verification_status"] = "requires_manual_verification"
record["reviewed_at"] = datetime.now(timezone.utc).isoformat()

with open(file_path, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=4, ensure_ascii=False)

print("\nLOCAL GOVERNANCE REVIEW COMPLETED")
print("Record ID:", target_id)
print("Classification:", record["evidence_classification"])
print("Implementation:", record["implementation_status"])
print("Review:", record["review_status"])
print("Role verified:", record["role_is_verified"])
print("Verification:", record["verification_status"])
print("Backup:", backup_path)
