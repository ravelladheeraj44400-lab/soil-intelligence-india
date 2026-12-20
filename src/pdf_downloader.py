
import json
import requests
from pathlib import Path
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"
PDF_DIR = RAW_DIR / "pdfs"

PDF_DIR.mkdir(parents=True, exist_ok=True)

RECORD_FILE = RAW_DIR / "CEEW_SOIL_001.json"


def download_pdfs():
    if not RECORD_FILE.exists():
        print("Source JSON not found.")
        return

    with open(RECORD_FILE, "r", encoding="utf-8") as file:
        record = json.load(file)

    links = record.get("document_links", [])

    # Remove duplicate PDF URLs
    unique_urls = list(dict.fromkeys(
        item["url"] for item in links
        if item.get("type") == "PDF"
    ))

    if not unique_urls:
        print("No PDF links found.")
        return

    for index, url in enumerate(unique_urls, start=1):
        try:
            filename = f"CEEW_SOIL_REPORT_{index}.pdf"
            output_path = PDF_DIR / filename

            if output_path.exists():
                print(f"Already downloaded: {filename}")
                continue

            print(f"Downloading: {url}")

            response = requests.get(
                url,
                timeout=60,
                headers={"User-Agent": "SoilIntelligenceIndia/1.0"}
            )
            response.raise_for_status()

            if not response.content.startswith(b"%PDF"):
                print("Skipped: response is not a valid PDF.")
                continue

            output_path.write_bytes(response.content)

            print(f"Downloaded successfully: {output_path}")
            print(f"File size: {len(response.content) / 1024:.2f} KB")

        except Exception as error:
            print(f"Download failed: {error}")


if __name__ == "__main__":
    download_pdfs()
