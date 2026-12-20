#!/usr/bin/env python3
"""
Memory-efficient audit for a large Soil Health CSV.
Reads one row at a time; does not modify the original file.
Usage:
  py src/audit_soil_csv.py
  py src/audit_soil_csv.py "C:\\path\\to\\soil-nutrient-analysis.csv"
"""
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_FILE = Path.home() / "Downloads" / "soil-nutrient-analysis.csv"
OUT_DIR = Path("data") / "processed" / "national_soil_dataset_audit"

def norm(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")

def looks_missing(value):
    return str(value or "").strip().lower() in {
        "", "na", "n/a", "null", "none", "nan", "-", "--", "not available"
    }

def choose_encoding(path):
    # UTF-8 first; fall back to common Windows/Indian CSV encodings.
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with path.open("r", encoding=enc, newline="") as f:
                f.read(200_000)
            return enc
        except UnicodeDecodeError:
            continue
    return "utf-8"

def main():
    source = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_FILE
    source = source.resolve()
    if not source.exists():
        raise SystemExit(f"CSV not found: {source}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    encoding = choose_encoding(source)
    print(f"Source: {source}")
    print(f"Size: {source.stat().st_size:,} bytes")
    print(f"Encoding: {encoding}")
    print("Starting streaming audit. The original file will not be changed.")

    with source.open("r", encoding=encoding, newline="") as f:
        sample = f.read(65536)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;|\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(f, dialect)
        try:
            header = next(reader)
        except StopIteration:
            raise SystemExit("The CSV is empty.")

        header = [str(x).strip() for x in header]
        normalized = [norm(x) for x in header]
        if len(set(normalized)) != len(normalized):
            print("WARNING: duplicate/ambiguous column names after normalization.")

        header_path = OUT_DIR / "columns_and_sample.json"
        rows_count = 0
        blank_rows = 0
        malformed_rows = 0
        missing = Counter()
        distinct = {i: set() for i, name in enumerate(normalized)
                    if any(k in name for k in ("state", "district", "village", "block", "mandal", "year"))}
        samples = []
        numeric_stats = {}
        numeric_candidates = {
            i: {"count": 0, "invalid": 0, "min": None, "max": None, "sum": 0.0}
            for i, name in enumerate(normalized)
            if any(k in name for k in (
                "ph", "ec", "electrical_conductivity", "organic_carbon",
                "nitrogen", "phosphorus", "potassium", "sulphur", "sulfur",
                "zinc", "boron", "iron", "manganese", "copper",
                "latitude", "longitude", "lat", "lon", "long"
            ))
        }

        for row in reader:
            if not row or all(not str(v).strip() for v in row):
                blank_rows += 1
                continue
            if len(row) != len(header):
                malformed_rows += 1
                continue
            rows_count += 1
            if len(samples) < 8:
                samples.append({header[i]: row[i] for i in range(len(header))})

            for i, value in enumerate(row):
                if looks_missing(value):
                    missing[header[i]] += 1
                if i in distinct and not looks_missing(value):
                    if len(distinct[i]) < 200000:
                        distinct[i].add(value.strip())
                if i in numeric_candidates and not looks_missing(value):
                    cleaned = value.strip().replace(",", "")
                    try:
                        number = float(cleaned)
                        if number != number or number in (float("inf"), float("-inf")):
                            raise ValueError
                        st = numeric_candidates[i]
                        st["count"] += 1
                        st["sum"] += number
                        st["min"] = number if st["min"] is None else min(st["min"], number)
                        st["max"] = number if st["max"] is None else max(st["max"], number)
                    except ValueError:
                        numeric_candidates[i]["invalid"] += 1

            if rows_count % 1000000 == 0:
                print(f"Scanned {rows_count:,} records...")

    for i, st in numeric_candidates.items():
        if st["count"]:
            st["mean"] = st["sum"] / st["count"]
        st.pop("sum", None)
        numeric_stats[header[i]] = st

    report = {
        "source_file": str(source),
        "file_size_bytes": source.stat().st_size,
        "encoding": encoding,
        "delimiter": repr(dialect.delimiter),
        "column_count": len(header),
        "columns": header,
        "normalized_columns": normalized,
        "data_rows": rows_count,
        "blank_rows": blank_rows,
        "malformed_rows_wrong_column_count": malformed_rows,
        "missing_values_by_column": dict(missing),
        "distinct_geography_counts_capped_at_200000": {
            header[i]: len(values) for i, values in distinct.items()
        },
        "numeric_candidate_stats": numeric_stats,
        "sample_rows": samples,
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Streaming structural audit only; no data imported or modified."
    }

    report_path = OUT_DIR / "audit_report.json"
    with report_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("\nAUDIT COMPLETE")
    print(f"Rows: {rows_count:,}")
    print(f"Columns: {len(header)}")
    print(f"Blank rows: {blank_rows:,}")
    print(f"Malformed rows: {malformed_rows:,}")
    print(f"Report: {report_path.resolve()}")
    print(f"Column/sample file: {header_path.resolve()}")
    with header_path.open("w", encoding="utf-8") as f:
        json.dump({"columns": header, "sample_rows": samples}, f, ensure_ascii=False, indent=2)
    print("\nCOLUMN NAMES:")
    for name in header:
        print(f" - {name}")

if __name__ == "__main__":
    main()
