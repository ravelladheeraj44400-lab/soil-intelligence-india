
import json
from pathlib import Path

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "AGENCY_2c4eb43b7c84023b"

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

for record in data.get("records", []):
    if record.get("record_id") == target_id:
        fields = [
            "record_id",
            "record_type",
            "source_statement",
            "agency_name",
            "agency_mentions",
            "agency_relationship",
            "proposed_stakeholders",
            "evidence_type",
            "verification_status",
            "role_is_verified",
            "review_status",
            "review_note",
            "relevance_to_use_cases",
            "page_number",
        ]

        print("\nLOCAL GOVERNANCE RECORD")
        print("=" * 60)

        for field in fields:
            print(f"\n{field}:")
            print(record.get(field, "Not available"))

        break
else:
    print("Record not found.")
