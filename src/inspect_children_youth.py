
import json
from pathlib import Path

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

records = data.get("records", [])

matches = []

for record in records:
    statement = record.get("source_statement", "")

    if (
        record.get("record_type") == "soil_health_statement"
        and record.get("page_number") == 10
        and "children" in statement.lower()
        and "youth" in statement.lower()
    ):
        matches.append(record)

print("\nCHILDREN AND YOUTH RECOMMENDATION")
print("=" * 55)

if not matches:
    print("No matching soil-health record found.")
else:
    for record in matches:
        print("Record ID:", record.get("record_id"))
        print("Page:", record.get("page_number"))
        print("Statement:", record.get("source_statement"))
        print("Review status:", record.get("review_status"))
        print("Verification status:", record.get("verification_status"))
        print("-" * 55)
