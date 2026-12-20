
import json
import hashlib
import logging
import re

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import trafilatura

from bs4 import BeautifulSoup

from source_registry import get_active_sources, load_sources, save_sources


ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

RAW_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "SoilIntelligenceIndia/1.0 (research and educational project)"
}

TIMEOUT = 30

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


def safe_filename(value):
    """Convert source ID into a safe filename."""

    return re.sub(r"[^a-zA-Z0-9_-]", "_", value)


def extract_tables(soup):
    """Extract HTML tables into structured records."""

    tables = []

    for table_index, table in enumerate(soup.find_all("table"), start=1):

        rows = []

        for tr in table.find_all("tr"):
            cells = tr.find_all(["th", "td"])

            row = [
                cell.get_text(" ", strip=True)
                for cell in cells
            ]

            if row:
                rows.append(row)

        if rows:
            tables.append({
                "table_number": table_index,
                "rows": rows
            })

    return tables


def extract_headings(soup):
    """Extract webpage headings."""

    headings = []

    for tag in soup.find_all(["h1", "h2", "h3", "h4"]):
        text = tag.get_text(" ", strip=True)

        if text:
            headings.append({
                "level": tag.name,
                "text": text
            })

    return headings


def extract_document_links(soup, page_url):
    """Identify linked PDF and document files."""

    documents = []

    for link in soup.find_all("a", href=True):

        url = urljoin(page_url, link["href"])

        if urlparse(url).scheme not in ("http", "https"):
            continue

        label = link.get_text(" ", strip=True)

        if url.lower().split("?")[0].endswith(".pdf"):
            documents.append({
                "name": label,
                "url": url,
                "type": "PDF"
            })

    return documents


def scrape_source(source):
    """Scrape one registered research website."""

    source_id = source["source_id"]
    source_url = source["url"]

    logging.info("Collecting: %s", source["name"])

    response = requests.get(
        source_url,
        headers=HEADERS,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    if "text/html" not in response.headers.get(
        "Content-Type", ""
    ).lower():
        raise ValueError("The source did not return an HTML page.")

    soup = BeautifulSoup(response.text, "lxml")

    # Extract readable text
    extracted_text = trafilatura.extract(
        response.text,
        url=response.url,
        include_tables=True,
        include_links=False,
        favor_precision=True
    )

    if not extracted_text:
        raise ValueError("No readable content could be extracted.")

    # Extract metadata
    metadata = trafilatura.extract_metadata(response.text)

    page_title = (
        metadata.title
        if metadata and metadata.title
        else soup.title.get_text(strip=True)
        if soup.title
        else source["name"]
    )

    tables = extract_tables(soup)
    headings = extract_headings(soup)

    document_links = extract_document_links(
        soup,
        response.url
    )

    collected_at = datetime.now(timezone.utc).isoformat()

    content_hash = hashlib.sha256(
        extracted_text.encode("utf-8")
    ).hexdigest()

    record = {
        "source_id": source_id,
        "source_name": source["name"],
        "source_url": source_url,
        "final_url": response.url,
        "page_title": page_title,
        "source_type": source.get("source_type"),
        "categories": source.get("category", []),
        "collected_at": collected_at,
        "http_status": response.status_code,
        "content_hash": content_hash,
        "headings": headings,
        "tables": tables,
        "document_links": document_links,
        "content": extracted_text
    }

    filename = safe_filename(source_id) + ".json"

    output_path = RAW_DIR / filename

    # Preserve previous collection if content changes
    if output_path.exists():

        with open(output_path, "r", encoding="utf-8") as file:
            previous = json.load(file)

        if previous.get("content_hash") == content_hash:
            logging.info("No content changes detected.")
        else:
            version_path = RAW_DIR / (
                safe_filename(source_id)
                + "_"
                + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                + ".json"
            )

            with open(version_path, "w", encoding="utf-8") as file:
                json.dump(previous, file, indent=4, ensure_ascii=False)

            logging.info("Previous version preserved.")

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(record, file, indent=4, ensure_ascii=False)

    # Update last checked date in registry
    registry = load_sources()

    for item in registry["sources"]:
        if item["source_id"] == source_id:
            item["last_checked"] = collected_at

    save_sources(registry)

    logging.info("Saved: %s", output_path)

    return record


def run_scraper():

    sources = get_active_sources()

    if not sources:
        logging.warning("No active sources registered.")
        return

    for source in sources:

        try:
            record = scrape_source(source)

            print("\nCOLLECTION SUCCESSFUL")
            print("Source:", record["source_name"])
            print("Title:", record["page_title"])
            print("Characters:", len(record["content"]))
            print("Tables:", len(record["tables"]))
            print("PDF links:", len(record["document_links"]))

        except Exception as error:

            logging.exception(
                "Failed to collect %s: %s",
                source["name"],
                error
            )


if __name__ == "__main__":
    run_scraper()
