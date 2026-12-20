
import json
import time
import hashlib
import logging
import re

from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, urldefrag

import requests
import urllib.robotparser

from bs4 import BeautifulSoup


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

REGISTRY_FILE = ROOT / "config" / "sources.json"

OUTPUT_FILE = (
    ROOT / "data" / "processed" /
    "national_source_discovery.json"
)

LOG_FILE = ROOT / "logs" / "source_discovery.log"

USER_AGENT = "SoilIntelligenceIndiaResearchBot/1.0"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/json,"
              "application/pdf,*/*"
}

TIMEOUT = 25
REQUEST_DELAY = 2

MAX_LINKS_PER_SOURCE = 500

SUPPORTED_EXTENSIONS = {
    ".pdf": "PDF",
    ".csv": "CSV",
    ".xlsx": "Excel",
    ".xls": "Excel",
    ".json": "JSON",
    ".zip": "ZIP",
    ".xml": "XML",
    ".geojson": "GeoJSON",
    ".tif": "GeoTIFF",
    ".tiff": "GeoTIFF",
    ".shp": "Shapefile",
    ".gpkg": "GeoPackage",
    ".kml": "KML",
    ".kmz": "KMZ",
    ".parquet": "Parquet"
}

API_KEYWORDS = [
    "api",
    "dataset",
    "catalog",
    "catalogue",
    "download",
    "data",
    "gis",
    "wms",
    "wfs",
    "arcgis",
    "geoserver",
    "service"
]


# ============================================================
# 2. LOGGING
# ============================================================

LOG_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8"
)


def log(message):
    print(message)
    logging.info(message)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


# ============================================================
# 3. REGISTRY LOADING
# ============================================================

def load_registry():

    if not REGISTRY_FILE.exists():
        raise FileNotFoundError(
            f"Registry not found: {REGISTRY_FILE}"
        )

    with open(
        REGISTRY_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Invalid registry structure.")

    sources = data.get("sources")

    if not isinstance(sources, list):
        raise ValueError(
            "Registry must contain a sources list."
        )

    return sources


# ============================================================
# 4. ROBOTS.TXT ACCESS CHECK
# ============================================================

def check_robots(url):

    parsed = urlparse(url)

    robots_url = (
        f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    )

    parser = urllib.robotparser.RobotFileParser()

    parser.set_url(robots_url)

    try:

        response = requests.get(
            robots_url,
            headers=HEADERS,
            timeout=TIMEOUT
        )

        if response.status_code == 404:

            return (
                True,
                "robots_file_not_found_manual_policy_check"
            )

        if response.status_code == 403:

            return (
                False,
                "robots_inaccessible_403_manual_review_required"
            )

        if response.status_code != 200:

            return (
                False,
                f"robots_check_http_{response.status_code}"
            )

        parser.parse(response.text.splitlines())

        allowed = parser.can_fetch(
            USER_AGENT,
            url
        )

        if not allowed:

            return (
                False,
                "explicitly_disallowed_by_robots"
            )

        return (
            True,
            "robots_checked_allowed"
        )

    except requests.RequestException as error:

        return (
            False,
            f"robots_check_error_manual_review: {error}"
        )


# ============================================================
# 5. FILE FORMAT DETECTION
# ============================================================

def identify_format(url):

    path = urlparse(url).path.lower()

    for extension, label in SUPPORTED_EXTENSIONS.items():

        if path.endswith(extension):
            return label

    return "HTML or unknown"


def detect_api(url):

    url_lower = url.lower()

    return any(
        keyword in url_lower
        for keyword in API_KEYWORDS
    )


def classify_link(url):

    file_format = identify_format(url)

    if file_format != "HTML or unknown":
        return file_format

    if detect_api(url):
        return "Possible API or data service"

    return "HTML page"


# ============================================================
# 6. LINK EXTRACTION
# ============================================================

def extract_links(soup, page_url):

    discovered = {}

    for anchor in soup.find_all("a", href=True):

        raw_url = anchor.get("href", "").strip()

        if not raw_url:
            continue

        absolute_url = urljoin(
            page_url,
            raw_url
        )

        absolute_url, _ = urldefrag(absolute_url)

        parsed = urlparse(absolute_url)

        if parsed.scheme not in ("http", "https"):
            continue

        label = anchor.get_text(
            " ",
            strip=True
        )

        file_format = classify_link(absolute_url)

        discovered[absolute_url] = {
            "url": absolute_url,
            "label": label,
            "format": file_format,
            "is_download_candidate": (
                file_format != "HTML page"
            )
        }

        if len(discovered) >= MAX_LINKS_PER_SOURCE:
            break

    return list(discovered.values())


# ============================================================
# 7. PAGE CONTENT ANALYSIS
# ============================================================

def inspect_html(response):

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    title = None

    if soup.title:
        title = soup.title.get_text(
            " ",
            strip=True
        )

    headings = []

    for heading in soup.find_all(
        ["h1", "h2", "h3"]
    ):

        heading_text = heading.get_text(
            " ",
            strip=True
        )

        if heading_text:
            headings.append(heading_text)

    metadata = {}

    for tag in soup.find_all("meta"):

        key = (
            tag.get("name")
            or tag.get("property")
            or tag.get("itemprop")
        )

        value = tag.get("content")

        if key and value:
            metadata[key] = value

    links = extract_links(
        soup,
        response.url
    )

    text_content = soup.get_text(
        " ",
        strip=True
    )

    return {
        "page_title": title,
        "headings": headings[:100],
        "metadata": metadata,
        "discovered_links": links,
        "text_length": len(text_content),
        "page_hash": hashlib.sha256(
            response.content
        ).hexdigest()
    }


# ============================================================
# 8. SOURCE INSPECTION
# ============================================================

def inspect_source(source):

    url = source.get("url")

    result = {
        "source_id": source.get("source_id"),
        "source_name": source.get("name"),
        "source_url": url,
        "checked_at": utc_now(),

        "status": "not_checked",
        "access_status": "unknown",

        "robots_status": None,
        "http_status": None,

        "page_title": None,
        "content_type": None,

        "headings": [],
        "metadata": {},

        "discovered_links": [],
        "formats_found": [],

        "text_length": 0,
        "page_hash": None,

        "error": None
    }

    if not url:
        result["status"] = "missing_url"
        return result

    # --------------------------------------------------------
    # ROBOTS CHECK
    # --------------------------------------------------------

    allowed, robots_message = check_robots(url)

    result["robots_status"] = robots_message

    if not allowed:

        result["status"] = (
            "not_fetched_robots_or_permission"
        )

        result["access_status"] = (
            "manual_permission_review_required"
        )

        return result

    # --------------------------------------------------------
    # FETCH PAGE
    # --------------------------------------------------------

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT,
            allow_redirects=True
        )

        result["http_status"] = response.status_code

        result["content_type"] = (
            response.headers.get("Content-Type", "")
        )

        result["final_url"] = response.url

        if response.status_code == 401:

            result["status"] = "authentication_required"
            result["access_status"] = "restricted"

            return result

        if response.status_code == 403:

            result["status"] = "http_403_access_denied"
            result["access_status"] = "manual_review_required"

            return result

        if response.status_code == 429:

            result["status"] = "rate_limited"
            result["access_status"] = "retry_later"

            return result

        if response.status_code != 200:

            result["status"] = "http_error"
            result["access_status"] = "not_accessible"

            return result

        content_type = result["content_type"].lower()

        result["access_status"] = "public_response_received"

        # ----------------------------------------------------
        # NON-HTML RESOURCE
        # ----------------------------------------------------

        if "html" not in content_type:

            result["page_hash"] = hashlib.sha256(
                response.content
            ).hexdigest()

            result["formats_found"] = [
                identify_format(response.url)
            ]

            result["status"] = "accessible_non_html_resource"

            return result

        # ----------------------------------------------------
        # HTML INSPECTION
        # ----------------------------------------------------

        page_data = inspect_html(response)

        result.update(page_data)

        result["formats_found"] = sorted({
            link["format"]
            for link in result["discovered_links"]
            if link["format"] != "HTML page"
        })

        result["status"] = "success"

    except requests.Timeout as error:

        result["status"] = "timeout"
        result["error"] = str(error)

    except requests.RequestException as error:

        result["status"] = "request_error"
        result["error"] = str(error)

    except Exception as error:

        result["status"] = "processing_error"
        result["error"] = str(error)

    return result


# ============================================================
# 9. SUMMARY GENERATION
# ============================================================

def generate_summary(results):

    total = len(results)

    successful = sum(
        item["status"] == "success"
        for item in results
    )

    blocked = sum(
        item["status"] == "not_fetched_robots_or_permission"
        for item in results
    )

    errors = sum(
        item["status"] not in (
            "success",
            "accessible_non_html_resource",
            "not_fetched_robots_or_permission"
        )
        for item in results
    )

    downloadable = sum(
        len(item.get("discovered_links", []))
        for item in results
    )

    return {
        "total_sources": total,
        "successful_sources": successful,
        "not_fetched_sources": blocked,
        "other_errors": errors,
        "discovered_links": downloadable
    }


# ============================================================
# 10. MAIN DISCOVERY PROCESS
# ============================================================

def main():

    log("=" * 70)
    log("SOIL INTELLIGENCE INDIA")
    log("NATIONAL SOURCE DISCOVERY ENGINE V2.0")
    log("=" * 70)

    sources = load_registry()

    enabled_sources = [
        source
        for source in sources
        if source.get("collection_enabled", False)
    ]

    log(f"Registered sources: {len(sources)}")
    log(f"Enabled sources: {len(enabled_sources)}")

    results = []

    for index, source in enumerate(
        enabled_sources,
        start=1
    ):

        log("")
        log(
            f"[{index}/{len(enabled_sources)}] "
            f"{source.get('short_name', source.get('name'))}"
        )

        log(f"URL: {source.get('url')}")

        result = inspect_source(source)

        results.append(result)

        log(f"Status: {result['status']}")
        log(f"HTTP: {result['http_status']}")
        log(f"Robots: {result['robots_status']}")

        log(f"Title: {result['page_title']}")

        log(
            "Discovered links: "
            f"{len(result['discovered_links'])}"
        )

        log(
            "Formats: "
            f"{result['formats_found']}"
        )

        if result["error"]:
            log(f"Error: {result['error']}")

        time.sleep(REQUEST_DELAY)

    # --------------------------------------------------------
    # SAVE REPORT
    # --------------------------------------------------------

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    summary = generate_summary(results)

    report = {
        "project": "Soil Intelligence India",
        "engine": "National Source Discovery Engine",
        "version": "2.0",
        "generated_at": utc_now(),
        "summary": summary,
        "results": results
    }

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # FINAL OUTPUT
    # --------------------------------------------------------

    log("")
    log("=" * 70)
    log("DISCOVERY COMPLETED")
    log("=" * 70)

    log(f"Total sources: {summary['total_sources']}")
    log(f"Successful: {summary['successful_sources']}")
    log(f"Not fetched: {summary['not_fetched_sources']}")
    log(f"Other errors: {summary['other_errors']}")
    log(f"Discovered links: {summary['discovered_links']}")

    log(f"Report: {OUTPUT_FILE}")
    log(f"Log: {LOG_FILE}")


# ============================================================
# 11. PROGRAM ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
