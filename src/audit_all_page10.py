
import json
from pathlib import Path

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

records = data.get("records", [])

page_records = [
    record for record in records
    if record.get("page_number") == 10
]

print("\nCOMPLETE PAGE 10 RECORD AUDIT")
print("=" * 65)
print("Total records:", len(page_records))

for index, record in enumerate(page_records, start=1):
    print(f"\nRECORD {index}")
    print("ID:", record.get("record_id"))
    print("Type:", record.get("record_type"))
    print("Relationship:", record.get("agency_relationship"))
    print("Statement:", record.get("source_statement"))
    print("-" * 65)
