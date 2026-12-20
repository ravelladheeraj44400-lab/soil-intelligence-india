
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "data" / "processed" / "CEEW_SOIL_KNOWLEDGE_RECORDS.json"

with FILE.open("r", encoding="utf-8") as f:
    data = json.load(f)

records = data if isinstance(data, list) else data.get(
    "records", data.get("knowledge_records", data.get("data", []))
)

print("\nPRIVATE-SECTOR RECORDS — PAGE 10")
print("================================")

count = 0

for record in records:
    if not isinstance(record, dict):
        continue

    statement = str(record.get("source_statement", ""))

    if (
        record.get("page_number") == 10
        and (
            "private sector" in statement.lower()
            or "ESG" in statement
            or "tax incentives" in statement.lower()
        )
    ):
        count += 1
        print(f"\nMATCH {count}")
        print("Record ID:", record.get("record_id"))
        print("Statement:", statement)

print("\nTotal matches:", count)
print("No records were changed.")
