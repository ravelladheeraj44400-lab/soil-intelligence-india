#!/usr/bin/env python3
"""Profile nutrient semantics in a large Soil Health CSV without importing it."""
import csv, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timezone

DEFAULT_FILE = Path.home() / "Downloads" / "soil-nutrient-analysis.csv"
OUT_DIR = Path("data") / "processed" / "national_soil_dataset_audit"

def norm(x):
    return re.sub(r"[^a-z0-9]+", "_", str(x or "").strip().lower()).strip("_")

def main():
    src = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_FILE
    if not src.exists():
        raise SystemExit(f"File not found: {src}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    counts = Counter()
    examples = defaultdict(list)
    values = defaultdict(lambda: {
        "count": 0, "invalid": 0, "min": None, "max": None,
        "sum": 0.0, "distinct_sample": set()
    })
    geo_counts = Counter()
    total = 0

    with src.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(65536); f.seek(0)
        try: dialect = csv.Sniffer().sniff(sample, delimiters=",;|\t")
        except csv.Error: dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        required = {
            "year", "state_name", "district_name", "block_name",
            "village_name", "nutrient_type", "nutrient_name",
            "nutrient_level", "value"
        }
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"Missing expected columns: {sorted(missing)}")

        for row in reader:
            total += 1
            year = (row.get("year") or "").strip()
            ntype = (row.get("nutrient_type") or "").strip()
            nutrient = (row.get("nutrient_name") or "").strip()
            level = (row.get("nutrient_level") or "").strip()
            value = (row.get("value") or "").strip()
            key = (nutrient, ntype)
            counts[("nutrient", nutrient, ntype)] += 1
            counts[("level", nutrient, level)] += 1
            counts[("year", year)] += 1
            if len(examples[key]) < 5:
                examples[key].append({
                    "year": year,
                    "state": row.get("state_name"),
                    "district": row.get("district_name"),
                    "block": row.get("block_name"),
                    "village": row.get("village_name"),
                    "village_code": row.get("village_code"),
                    "nutrient_level": level,
                    "value": value
                })
            st = values[key]
            try:
                v = float(value.replace(",", ""))
                if v != v or v in (float("inf"), float("-inf")):
                    raise ValueError
                st["count"] += 1
                st["sum"] += v
                st["min"] = v if st["min"] is None else min(st["min"], v)
                st["max"] = v if st["max"] is None else max(st["max"], v)
                if len(st["distinct_sample"]) < 100:
                    st["distinct_sample"].add(value)
            except ValueError:
                st["invalid"] += 1

            # Count repeated classification rows within a village/year/nutrient.
            # This is a candidate-pattern count, not a definitive duplicate count.
            gkey = (
                year, (row.get("state_code") or "").strip(),
                (row.get("district_code") or "").strip(),
                (row.get("block_code") or "").strip(),
                (row.get("village_code") or "").strip(), nutrient, level
            )
            geo_counts[gkey] += 1

            if total % 1000000 == 0:
                print(f"Profiled {total:,} rows...")

    nutrient_summary = []
    for (nutrient, ntype), st in sorted(values.items()):
        nutrient_summary.append({
            "nutrient_name": nutrient,
            "nutrient_type": ntype,
            "rows": counts[("nutrient", nutrient, ntype)],
            "level_counts": {
                level: count for (kind, n, level), count in counts.items()
                if kind == "level" and n == nutrient
            },
            "numeric_value_count": st["count"],
            "non_numeric_value_count": st["invalid"],
            "min": st["min"],
            "max": st["max"],
            "mean": (st["sum"] / st["count"]) if st["count"] else None,
            "first_distinct_values_sample": sorted(st["distinct_sample"])[:100],
            "example_rows": examples[(nutrient, ntype)]
        })

    repeated_groups = [
        {"year": k[0], "state_code": k[1], "district_code": k[2],
         "block_code": k[3], "village_code": k[4],
         "nutrient_name": k[5], "nutrient_level": k[6], "row_count": n}
        for k, n in geo_counts.items() if n > 1
    ]

    report = {
        "source_file": str(src.resolve()),
        "total_rows_profiled": total,
        "nutrient_summary": nutrient_summary,
        "year_counts": {k[1]: v for k, v in counts.items() if k[0] == "year"},
        "repeated_same_village_year_nutrient_level_groups": {
            "group_count": len(repeated_groups),
            "examples_first_100": repeated_groups[:100],
            "meaning": "Repeated keys need investigation; not automatically duplicates."
        },
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "warning": (
            "This is a structural/statistical profile, not a data dictionary. "
            "Do not infer measurement units or semantics of value from this report alone."
        )
    }
    out = OUT_DIR / "nutrient_profile_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nPROFILE COMPLETE")
    print(f"Rows: {total:,}")
    print(f"Distinct nutrient/type combinations: {len(nutrient_summary)}")
    for item in nutrient_summary:
        print(f"- {item['nutrient_name']} [{item['nutrient_type']}]: "
              f"{item['rows']:,} rows; levels={item['level_counts']}; "
              f"value range={item['min']}..{item['max']}")
    print(f"Repeated village/year/nutrient/level groups: {len(repeated_groups):,}")
    print(f"Report: {out.resolve()}")

if __name__ == "__main__":
    main()
