
import json
from pathlib import Path
from pprint import pprint

file_path = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")
target_id = "SOIL_2130477c87aaf7a3"

with open(file_path, "r", encoding="utf-8") as file:
    data = json.load(file)

matches = [
    r for r in data.get("records", [])
    if r.get("record_id") == target_id
]

if len(matches) == 1:
    pprint(matches[0], sort_dicts=False, width=110)
else:
    print("Expected one record. Found:", len(matches))
