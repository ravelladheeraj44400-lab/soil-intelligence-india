
import json
from pathlib import Path

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")

reviewed_ids = {
    "SOIL_bc7e06f6b4617599",  # Farmer incentives
    "SOIL_9e08ac976b3798f7",  # Private-sector incentives
    "SOIL_24cab24d6fb172ca",  # Children and youth
}

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

records = data.get("records", [])

remaining = [
    record for record in records
    if record.get("record_type") == "soil_health_statement"
    and record.get("page_number") == 10
    and record.get("record_id") not in reviewed_ids
]

print("\nREMAINING PAGE 10 SOIL-HEALTH RECORDS")
print("=" * 65)
print("Records found:", len(remaining))

for index, record in enumerate(remaining, start=1):
    print(f"\nRECORD {index}")
    print("Record ID:", record.get("record_id"))
    print("Review status:", record.get("review_status"))
    print("Statement:", record.get("source_statement"))
    print("-" * 65)
