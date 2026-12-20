
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parent.parent

PDF_DIR = ROOT_DIR / "data" / "raw" / "pdfs"
OUTPUT_DIR = ROOT_DIR / "data" / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PDF_FILE = PDF_DIR / "CEEW_SOIL_REPORT_1.pdf"
OUTPUT_FILE = OUTPUT_DIR / "CEEW_SOIL_REPORT_1_extracted.json"

SOURCE_URL = (
    "https://www.ceew.in/publications/"
    "how-can-india-scale-sustainable-soil-practices-and-health-management-system"
)


def extract_pdf():

    if not PDF_FILE.exists():
        print("PDF file not found:", PDF_FILE)
        return

    print("Opening PDF...")

    reader = PdfReader(str(PDF_FILE))

    pages = []
    complete_text = []

    for page_number, page in enumerate(reader.pages, start=1):

        try:
            text = page.extract_text() or ""
        except Exception as error:
            print(f"Error extracting page {page_number}: {error}")
            text = ""

        page_record = {
            "page_number": page_number,
            "text": text.strip(),
            "character_count": len(text)
        }

        pages.append(page_record)
        complete_text.append(text)

        print(
            f"Extracted page {page_number}/{len(reader.pages)} "
            f"({len(text)} characters)"
        )

    full_text = "\n\n".join(complete_text)

    content_hash = hashlib.sha256(
        full_text.encode("utf-8")
    ).hexdigest()

    result = {
        "source_id": "CEEW_SOIL_001",
        "source_name": "Council on Energy, Environment and Water",
        "source_url": SOURCE_URL,
        "document_name": PDF_FILE.name,
        "document_type": "PDF",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "total_pages": len(reader.pages),
        "content_hash": content_hash,
        "total_characters": len(full_text),
        "pages": pages,
        "full_text": full_text
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=4)

    print("\nPDF EXTRACTION COMPLETED")
    print("------------------------")
    print("Total pages:", len(reader.pages))
    print("Total characters:", len(full_text))
    print("Output:", OUTPUT_FILE)


if __name__ == "__main__":
    extract_pdf()
