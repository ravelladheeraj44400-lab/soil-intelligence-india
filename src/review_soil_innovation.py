
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "SOIL_2130477c87aaf7a3"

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

original = record.get("source_statement", "")

footer_start = "Indian soils need our attention."

if footer_start not in original:
    raise ValueError("Expected footer text not found. No changes made.")

# Keep the original source statement untouched.
cleaned_statement = original.split(footer_start)[0].strip()

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_path = file_path.with_name(
    f"{file_path.stem}_backup_before_innovation_review_{timestamp}.json"
)

shutil.copy2(file_path, backup_path)

record["reviewed_statement"] = cleaned_statement
record["evidence_classification"] = "proposal"
record["implementation_status"] = "not_established_by_this_source"
record["review_status"] = "source_text_checked"

record["review_note"] = (
    "The CEEW 2024 roadmap proposes supporting soil-health innovation "
    "and entrepreneurship through incubation funding, start-ups, "
    "context-relevant inputs, equipment, services and research and "
    "development. Proposed stakeholders include investors, start-ups, "
    "private-sector agencies and agribusinesses. Unrelated PDF footer "
    "text was excluded from reviewed_statement. The original "
    "source_statement was preserved unchanged. This is supporting "
    "context rather than direct evidence for the two current core "
    "use cases. Implementation is not established by this source."
)

record["relevance_to_use_cases"] = []
record["quality_flags"] = list(record.get("quality_flags", []))

if "pdf_footer_contamination" not in record["quality_flags"]:
    record["quality_flags"].append("pdf_footer_contamination")

record["reviewed_at"] = datetime.now(timezone.utc).isoformat()

with open(file_path, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=4, ensure_ascii=False)

print("\nSOIL INNOVATION REVIEW COMPLETED")
print("=" * 55)
print("Record ID:", target_id)
print("Classification:", record["evidence_classification"])
print("Implementation:", record["implementation_status"])
print("Review:", record["review_status"])
print("Footer flagged:", "pdf_footer_contamination" in record["quality_flags"])
print("Original statement preserved:", record["source_statement"] == original)
print("Cleaned statement:", record["reviewed_statement"])
print("Backup:", backup_path)
