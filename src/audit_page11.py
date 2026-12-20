
import json
from pathlib import Path

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

records = data.get("records", [])

# 1. Verify the local governance review
target_id = "AGENCY_2c4eb43b7c84023b"

print("\nLOCAL GOVERNANCE VERIFICATION")
print("=" * 60)

for record in records:
    if record.get("record_id") == target_id:
        print("Record ID:", record.get("record_id"))
        print("Classification:", record.get("evidence_classification"))
        print("Implementation:", record.get("implementation_status"))
        print("Review status:", record.get("review_status"))
        print("Role verified:", record.get("role_is_verified"))
        print("Verification:", record.get("verification_status"))
        break
else:
    print("Record not found!")

# 2. Inspect every record on page 11
page_records = [
    record for record in records
    if record.get("page_number") == 11
]

print("\n\nPAGE 11 RECORD AUDIT")
print("=" * 60)
print("Total records:", len(page_records))

for index, record in enumerate(page_records, start=1):
    print(f"\nRECORD {index}")
    print("ID:", record.get("record_id"))
    print("Type:", record.get("record_type"))
    print("Statement:", record.get("source_statement"))
    print("Evidence type:", record.get("evidence_type"))
    print("Review status:", record.get("review_status"))
    print("-" * 60)
