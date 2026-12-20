
import json
from pathlib import Path
from collections import Counter, defaultdict

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

FILE_PATH = Path("data/processed/CEEW_SOIL_KNOWLEDGE_RECORDS.json")

CORE_USE_CASES = {
    "national_soil_health_mapping",
    "nodal_agency_intelligence"
}

# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

if not FILE_PATH.exists():
    raise FileNotFoundError(f"Dataset not found: {FILE_PATH}")

with open(FILE_PATH, "r", encoding="utf-8") as file:
    data = json.load(file)

records = data.get("records", [])

if not isinstance(records, list):
    raise ValueError("Invalid dataset: 'records' must be a list.")

# --------------------------------------------------
# INITIALISE AUDIT COUNTERS
# --------------------------------------------------

record_types = Counter()
review_statuses = Counter()
evidence_types = Counter()
implementation_statuses = Counter()
page_counts = Counter()
page_review_counts = defaultdict(Counter)
quality_flags = Counter()

reviewed = 0
unreviewed = 0
manual_verification = 0
footer_contamination = 0
core_relevant = 0
supporting_only = 0

duplicate_groups = defaultdict(list)
record_ids = Counter()

# --------------------------------------------------
# AUDIT EACH RECORD
# --------------------------------------------------

for record in records:

    record_id = record.get("record_id", "MISSING_ID")
    record_type = record.get("record_type", "unknown")
    page = record.get("page_number", "unknown")

    record_types[record_type] += 1
    page_counts[page] += 1
    record_ids[record_id] += 1

    review_status = record.get("review_status") or "unreviewed"
    review_statuses[review_status] += 1

    evidence = (
        record.get("evidence_classification")
        or record.get("evidence_type")
        or "unclassified"
    )
    evidence_types[evidence] += 1

    implementation = record.get(
        "implementation_status", "not_assessed"
    )
    implementation_statuses[implementation] += 1

    page_review_counts[page][review_status] += 1

    if review_status == "source_text_checked":
        reviewed += 1
    else:
        unreviewed += 1

    if record.get("verification_status") in {
        "requires_manual_verification",
        "unreviewed"
    }:
        manual_verification += 1

    flags = record.get("quality_flags", [])

    for flag in flags:
        quality_flags[flag] += 1

    if "pdf_footer_contamination" in flags:
        footer_contamination += 1

    relevance = set(record.get("relevance_to_use_cases", []))

    if relevance.intersection(CORE_USE_CASES):
        core_relevant += 1
    elif "relevance_to_use_cases" in record:
        supporting_only += 1

    # Duplicate detection using normalised source statements.
    statement = record.get("reviewed_statement") or record.get(
        "source_statement", ""
    )

    normalised = " ".join(statement.lower().split())

    if normalised:
        duplicate_groups[normalised].append(record_id)

# --------------------------------------------------
# DUPLICATE SUMMARY
# --------------------------------------------------

duplicate_groups = {
    statement: ids
    for statement, ids in duplicate_groups.items()
    if len(ids) > 1
}

duplicate_record_count = sum(
    len(ids) for ids in duplicate_groups.values()
)

# --------------------------------------------------
# PRINT AUDIT REPORT
# --------------------------------------------------

total = len(records)

print("\n" + "=" * 70)
print("             SOIL INTELLIGENCE INDIA")
print("                 CEEW SOURCE AUDIT")
print("=" * 70)

print("\n1. DATASET OVERVIEW")
print("-" * 70)
print("Dataset:", FILE_PATH)
print("Total records:", total)
print("Unique record IDs:", len(record_ids))
print("Duplicate record IDs:", sum(
    count > 1 for count in record_ids.values()
))

print("\n2. RECORD CATEGORIES")
print("-" * 70)

for name, count in record_types.most_common():
    print(f"{name}: {count}")

print("\n3. REVIEW PROGRESS")
print("-" * 70)
print("Reviewed:", reviewed)
print("Unreviewed / other review status:", unreviewed)
print("Manual verification flags:", manual_verification)
print("Footer contamination records:", footer_contamination)

if total:
    print(f"Review completion: {reviewed / total * 100:.2f}%")

print("\n4. EVIDENCE CLASSIFICATION")
print("-" * 70)

for name, count in evidence_types.most_common():
    print(f"{name}: {count}")

print("\n5. IMPLEMENTATION STATUS")
print("-" * 70)

for name, count in implementation_statuses.most_common():
    print(f"{name}: {count}")

print("\n6. USE-CASE RELEVANCE")
print("-" * 70)
print("Relevant to at least one core use case:", core_relevant)
print("Supporting / explicitly non-core records:", supporting_only)

print("\n7. QUALITY FLAGS")
print("-" * 70)

if quality_flags:
    for name, count in quality_flags.most_common():
        print(f"{name}: {count}")
else:
    print("No quality flags recorded.")

print("\n8. DUPLICATE STATEMENTS")
print("-" * 70)
print("Duplicate statement groups:", len(duplicate_groups))
print("Records in duplicate groups:", duplicate_record_count)

for index, (statement, ids) in enumerate(
    duplicate_groups.items(), start=1
):
    print(f"\nDuplicate group {index}")
    print("Record IDs:", ", ".join(ids))
    print("Statement preview:", statement[:250])

    if index >= 15:
        print("\nOnly first 15 duplicate groups displayed.")
        break

print("\n9. PAGE-WISE REVIEW PROGRESS")
print("-" * 70)

for page in sorted(
    page_review_counts,
    key=lambda value: (
        isinstance(value, str),
        str(value)
    )
):
    counts = page_review_counts[page]
    print(
        f"Page {page}: "
        f"Total={sum(counts.values())}, "
        f"Reviewed={counts.get('source_text_checked', 0)}, "
        f"Unreviewed/other={sum(counts.values()) - counts.get('source_text_checked', 0)}"
    )

print("\n10. AUDIT CONCLUSION")
print("-" * 70)

print("This report is read-only.")
print("No records were changed.")
print("Duplicate groups require manual inspection.")
print("Recommendations are not proof of implementation.")
print("Geographical mentions are not proof of soil-data coverage.")

print("\n" + "=" * 70)
print("                 AUDIT COMPLETED")
print("=" * 70)
