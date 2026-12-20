
import json
from pathlib import Path
from pprint import pprint

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "SOIL_51d5538a669da24e"

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

matches = [
    record for record in data.get("records", [])
    if record.get("record_id") == target_id
]

if len(matches) != 1:
    print("Expected one record. Found:", len(matches))
else:
    print("\nNATIONAL SOIL DATABASE — COMPLETE RECORD")
    print("=" * 65)
    pprint(matches[0], sort_dicts=False, width=110)
