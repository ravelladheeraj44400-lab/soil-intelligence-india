
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "CEEW_SOIL_KNOWLEDGE_RECORDS.json"
)

TARGET_TEXT = (
    "Incentivise the private sector to promote healthy soils"
)

def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Knowledge records file not found: {DATA_FILE}"
        )

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    matches = [
        record for record in data.get("records", [])
        if record.get("record_type") == "soil_health_statement"
        and TARGET_TEXT.lower() in
        record.get("source_statement", "").lower()
        and record.get("page_number") == 10
    ]

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one matching record, found {len(matches)}. "
            "No changes were made."
        )

    record = matches[0]

    # Preserve the original file before editing.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = DATA_FILE.with_name(
        f"CEEW_SOIL_KNOWLEDGE_RECORDS_before_review_{timestamp}.json"
    )
    shutil.copy2(DATA_FILE, backup_file)

    # Add reviewed classification without changing source evidence.
    record["evidence_classification"] = "recommendation"

    record["implementation_status"] = (
        "not_established_by_this_source"
    )

    record["review_status"] = "source_text_checked"

    record["review_note"] = (
        "The CEEW 2024 roadmap presents this as a recommendation "
        "to incentivise private-sector investment in low-cost soil "
        "testing, equipment design, research and citizen-science "
        "soil-health mapping. This report does not establish that "
        "the proposed incentives have been implemented."
    )

    record["relevance_to_use_cases"] = [
        "national_soil_health_mapping",
        "nodal_agency_intelligence"
    ]

    record["reviewed_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

    print("\nRECORD REVIEW COMPLETED")
    print("=======================")
    print("Record ID:", record.get("record_id"))
    print("Page:", record.get("page_number"))
    print("Classification:", record["evidence_classification"])
    print("Implementation:", record["implementation_status"])
    print("Review status:", record["review_status"])
    print("\nBackup created:")
    print(backup_file)
    print("\nUpdated file:")
    print(DATA_FILE)


if __name__ == "__main__":
    main()
