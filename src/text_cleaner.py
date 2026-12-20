
import json
import re
import hashlib
import logging

from pathlib import Path
from datetime import datetime, timezone


# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "CEEW_SOIL_REPORT_1_extracted.json"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "CEEW_SOIL_REPORT_1_cleaned.json"
)


# --------------------------------------------------
# LOGGING
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)


# --------------------------------------------------
# TEXT CLEANING FUNCTION
# --------------------------------------------------

def clean_text(text):

    if not isinstance(text, str):
        return ""

    # Preserve the original text separately in the JSON.
    cleaned = text

    # 1. Repair common PDF extraction errors.
    # Examples: /T_his -> This, /T_hrough -> Through
    cleaned = re.sub(
        r"/T_([A-Za-z]+)",
        r"T\1",
        cleaned
    )

    # 2. Repair split words caused by PDF extraction.
    # Examples: Scienti/f_ic -> Scientific
    #           diversi/f_ication -> diversification
    cleaned = re.sub(
        r"/f_([A-Za-z]+)",
        r"f\1",
        cleaned
    )

    # 3. Join incorrectly separated capital T words.
    # Examples: T echnology -> Technology
    #           T hrough -> Through
    cleaned = re.sub(
        r"\bT\s+([a-z])",
        r"T\1",
        cleaned
    )

    # 4. Replace common PDF ligatures.
    ligature_replacements = {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\u00a0": " "
    }

    for old, new in ligature_replacements.items():
        cleaned = cleaned.replace(old, new)

    # 5. Remove unwanted control characters,
    # while preserving newlines and tabs.
    cleaned = re.sub(
        r"[^\S\n\t]+",
        " ",
        cleaned
    )

    # 6. Remove spaces at the beginning and end
    # of individual lines.
    lines = [
        line.strip()
        for line in cleaned.splitlines()
    ]

    cleaned = "\n".join(lines)

    # 7. Reduce excessive blank lines.
    cleaned = re.sub(
        r"\n{3,}",
        "\n\n",
        cleaned
    )

    return cleaned.strip()


# --------------------------------------------------
# LOAD ORIGINAL EXTRACTED JSON
# --------------------------------------------------

def load_extracted_data():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}"
        )

    with open(
        INPUT_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        data = json.load(file)

    return data


# --------------------------------------------------
# CLEAN PAGE RECORDS
# --------------------------------------------------

def process_pages(data):

    if "pages" not in data:
        raise ValueError(
            "The extracted JSON does not contain a 'pages' field."
        )

    pages = data["pages"]

    total_pages = len(pages)
    review_pages = []
    cleaned_pages = []

    for index, page in enumerate(pages):

        # Preserve every existing page field.
        cleaned_page = page.copy()

        original_text = page.get("text", "")

        cleaned_page["original_text"] = original_text
        cleaned_page["text"] = clean_text(original_text)

        character_count = len(
            cleaned_page["text"]
        )

        cleaned_page["character_count"] = character_count

        # Flag short pages for manual review.
        # This does NOT mean the page is necessarily incorrect.
        cleaned_page["needs_review"] = (
            character_count < 100
        )

        if cleaned_page["needs_review"]:
            review_pages.append({
                "page_number": page.get(
                    "page_number",
                    index + 1
                ),
                "character_count": character_count
            })

        cleaned_pages.append(cleaned_page)

    data["pages"] = cleaned_pages

    data["cleaning_metadata"] = {
        "cleaning_completed_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "total_pages": total_pages,
        "pages_flagged_for_review": len(review_pages),
        "cleaning_version": "2.0",
        "input_file": INPUT_FILE.name,
        "output_file": OUTPUT_FILE.name
    }

    return data, review_pages


# --------------------------------------------------
# SAVE CLEANED JSON
# --------------------------------------------------

def save_cleaned_data(data):

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

    # Calculate hash of the cleaned output.
    with open(OUTPUT_FILE, "rb") as file:
        content_hash = hashlib.sha256(
            file.read()
        ).hexdigest()

    return content_hash


# --------------------------------------------------
# VERIFY CLEANING
# --------------------------------------------------

def verify_cleaning(data):

    remaining_errors = {
        "/T_": 0,
        "/f_": 0
    }

    for page in data["pages"]:

        text = page.get("text", "")

        for pattern in remaining_errors:
            remaining_errors[pattern] += len(
                re.findall(
                    re.escape(pattern),
                    text
                )
            )

    return remaining_errors


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

def main():

    print("\n======================================")
    print("       SOIL INTELLIGENCE INDIA")
    print("          TEXT CLEANING")
    print("======================================\n")

    try:

        # Load original extracted data.
        data = load_extracted_data()

        print("Original extracted JSON loaded.")

        # Clean all pages.
        cleaned_data, review_pages = process_pages(
            data
        )

        # Save separate cleaned JSON.
        output_hash = save_cleaned_data(
            cleaned_data
        )

        # Verify common extraction errors.
        remaining_errors = verify_cleaning(
            cleaned_data
        )

        total_pages = len(
            cleaned_data["pages"]
        )

        print("\nTEXT CLEANING COMPLETED")
        print("--------------------------------------")

        print(f"Total pages: {total_pages}")

        print(
            "Pages flagged for review:",
            len(review_pages)
        )

        print("\nVerification results:")

        for pattern, count in remaining_errors.items():

            print(
                f"Remaining {pattern} errors: {count}"
            )

        print("\nPages requiring manual review:")

        if review_pages:

            for page in review_pages:
                print(
                    f"Page {page['page_number']}: "
                    f"{page['character_count']} characters"
                )

        else:
            print("None")

        print("\nOutput file:")
        print(OUTPUT_FILE)

        print("\nSHA-256:")
        print(output_hash)

        print("\n======================================")

    except Exception as error:

        logging.exception(
            "Text cleaning failed: %s",
            error
        )


if __name__ == "__main__":
    main()
