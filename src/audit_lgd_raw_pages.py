import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "national_geography" / "lgd_villages_pages"
EXPECTED = 720758

if not RAW.exists():
    raise SystemExit(f"Raw page folder not found: {RAW}")

files = sorted(RAW.glob("page_*.json"))
if not files:
    raise SystemExit("No page_*.json files found.")

total_records = 0
missing_code = 0
codes = Counter()
bad_pages = []
states = Counter()

for i, path in enumerate(files, 1):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        records = data.get("records", [])
        total_records += len(records)
        for row in records:
            code = row.get("villageCode")
            if code is None or str(code).strip() == "":
                missing_code += 1
            else:
                codes[str(code).strip()] += 1
            state = str(row.get("stateNameEnglish") or "").strip()
            states[state or "[MISSING STATE]"] += 1
    except Exception as exc:
        bad_pages.append((path.name, str(exc)))

duplicate_codes = {k: v for k, v in codes.items() if v > 1}
duplicate_extra = sum(v - 1 for v in duplicate_codes.values())

print("=" * 68)
print("RAW LGD PAGE AUDIT — READ ONLY")
print("=" * 68)
print(f"Raw page files found:              {len(files):,}")
print(f"Records across raw pages:          {total_records:,}")
print(f"API reported total:                {EXPECTED:,}")
print(f"Difference from API total:         {EXPECTED-total_records:,}")
print(f"Records missing villageCode:       {missing_code:,}")
print(f"Distinct nonblank village codes:   {len(codes):,}")
print(f"Duplicate village-code groups:     {len(duplicate_codes):,}")
print(f"Extra duplicate records:           {duplicate_extra:,}")
print(f"Unreadable/malformed pages:         {len(bad_pages):,}")

print("\nSTATE COUNTS FROM RAW PAGES")
for state, count in sorted(states.items()):
    print(f"{state:<38} {count:>10,}")

if duplicate_codes:
    print("\nEXAMPLE DUPLICATE CODES")
    for code, count in list(sorted(duplicate_codes.items(), key=lambda x: -x[1]))[:20]:
        print(f"{code}: {count} occurrences")

if bad_pages:
    print("\nBAD PAGES")
    for name, error in bad_pages[:20]:
        print(name, error)

print("\nNo files or database records were modified.")
