"""Collect public metadata for official Indian soil-map portals.

This script fetches only public HTML landing/metadata pages. It does not
crawl map tiles, download GIS datasets, bypass authentication, or scrape
interactive map internals. Review each provider's terms before reuse.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "processed" / "map_catalog.json"

SOURCES = [
    {"name": "Bhoomi Geoportal — ICAR-NBSS&LUP", "agency": "ICAR-NBSS&LUP", "url": "https://www.bhoomigeoportal-nbsslup.in/", "theme": "National soil maps and thematic layers"},
    {"name": "Bhuvan — Soil Maps (NBSS&LUP)", "agency": "ISRO-NRSC", "url": "https://bhuvan-app1.nrsc.gov.in/jsa/", "theme": "Interactive soil map"},
    {"name": "NRSC — Soils Overview", "agency": "ISRO-NRSC", "url": "https://www.nrsc.gov.in/nrscnew/Apps_Soils_Overview.php?lang_code=en", "theme": "Soil resource mapping documentation"},
    {"name": "NRSC / Bhuvan — Indian Soil Datasets", "agency": "ISRO-NRSC", "url": "https://bhuvan-app3.nrsc.gov.in/data/download/index.php?c=p&g=TS&p=isd&s=NICES", "theme": "Indian soil datasets catalogue"},
    {"name": "NATMO — India Soils", "agency": "NATMO", "url": "https://www.geoportal.natmo.gov.in/dataset/india-soils", "theme": "National soil thematic map"},
    {"name": "NATMO — Soil Types", "agency": "NATMO", "url": "https://geoportal.natmo.gov.in/dataset/soil-types", "theme": "Soil type reference map"},
    {"name": "NATMO — Soil Cover", "agency": "NATMO", "url": "https://geoportal.natmo.gov.in/dataset/soil-cover", "theme": "Soil cover atlas"},
    {"name": "NATMO — Soil Texture", "agency": "NATMO", "url": "https://www.geoportal.natmo.gov.in/dataset/soil-texture-2", "theme": "Soil texture reference map"},
    {"name": "Bhuvan — Know Your Resources", "agency": "ISRO-NRSC", "url": "https://bhuvanlite.nrsc.gov.in/kyrdemo/", "theme": "Natural resource map directory"},
]

class MetadataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = False
        self.title_parts = []
        self.description = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "title":
            self.title = True
        if tag.lower() == "meta" and attrs.get("name", "").lower() in {"description", "dc.description"}:
            self.description = attrs.get("content", "").strip()

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self.title = False

    def handle_data(self, data):
        if self.title:
            clean = re.sub(r"\s+", " ", data).strip()
            if clean:
                self.title_parts.append(clean)


def scrape(source):
    checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
    request = Request(
        source["url"],
        headers={"User-Agent": "SoilIntelligenceIndia-MapCatalogue/1.0 (public metadata; contact: project maintainer)"},
    )
    result = dict(source)
    result.update({"scraped_at": checked, "http_status": None, "page_title": "", "meta_description": "", "scrape_status": "pending"})
    try:
        with urlopen(request, timeout=18) as response:
            result["http_status"] = response.status
            content_type = response.headers.get("Content-Type", "")
            if "text/html" not in content_type.lower():
                result["scrape_status"] = "reachable_non_html"
                return result
            raw = response.read(1_500_000)
            charset = response.headers.get_content_charset() or "utf-8"
            html = raw.decode(charset, errors="replace")
        parser = MetadataParser()
        parser.feed(html)
        result["page_title"] = " ".join(parser.title_parts)[:300]
        result["meta_description"] = parser.description[:700]
        result["scrape_status"] = "ok"
    except HTTPError as exc:
        result["http_status"] = exc.code
        result["scrape_status"] = "http_error"
        result["error"] = str(exc.reason)[:200]
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        result["scrape_status"] = "fetch_error"
        result["error"] = str(exc)[:200]
    return result


def main():
    records = []
    for index, source in enumerate(SOURCES):
        print(f"[{index + 1}/{len(SOURCES)}] Checking {source['name']} ...", flush=True)
        records.append(scrape(source))
        time.sleep(1.0)  # polite request spacing
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "purpose": "Public metadata catalogue for official soil-map portals; not a map-tile or dataset mirror.",
        "maps": records,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved {len(records)} map metadata records to: {OUTPUT}")
    print("Review source terms and coverage before embedding, downloading or redistributing any map layer.")

if __name__ == "__main__":
    main()
