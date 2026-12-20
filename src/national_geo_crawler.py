"""
Soil Intelligence India — National Geography Source Discovery Crawler
Version: 0.1.0

Run from project root:
    py .\\src\\national_geo_crawler.py

This first stage uses Crawl4AI to inspect official LGD / OGD pages and
save source text plus candidate download/API links. It does not invent
records or bypass CAPTCHA/login controls.
"""
import asyncio
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "national_geography" / "source_discovery"
PAGES = OUT / "pages"

SOURCES = [
    ("LGD Ministry page", "https://panchayat.gov.in/lgd/", "Ministry of Panchayati Raj"),
    ("OGD LGD catalog", "https://www.data.gov.in/catalog/local-government-directory-lgd", "Open Government Data Platform India"),
    ("LGD States", "https://www.data.gov.in/resource/local-government-directory-lgd-states", "Open Government Data Platform India"),
    ("LGD Districts", "https://www.data.gov.in/resource/local-government-directory-lgd-districts", "Open Government Data Platform India"),
    ("LGD Sub-Districts", "https://www.data.gov.in/resource/local-government-directory-lgd-sub-districts", "Open Government Data Platform India"),
    ("LGD Villages", "https://www.data.gov.in/resource/local-government-directory-lgd-villages", "Open Government Data Platform India"),
]
HINTS = (".csv", ".xlsx", ".xls", ".zip", ".json", ".xml", ".geojson", ".shp", ".kml", ".parquet", "api", "lgdirectory.gov.in")

def md_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    for attr in ("raw_markdown", "fit_markdown"):
        v = getattr(value, attr, None)
        if v:
            return str(v)
    return str(value)

def slug(value):
    return re.sub(r"[^a-z0-9_-]+", "_", value.lower()).strip("_") or "page"

async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    PAGES.mkdir(parents=True, exist_ok=True)

    browser = BrowserConfig(browser_type="chromium", headless=True, verbose=False)
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        page_timeout=60000,
        wait_until="domcontentloaded",
        word_count_threshold=1,
        remove_overlay_elements=True,
    )

    report = {
        "project": "Soil Intelligence India",
        "task": "National LGD source discovery",
        "crawler": "Crawl4AI",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "sources": [],
        "notes": [
            "This is source discovery, not a verified national data import.",
            "CAPTCHA, login and access controls are not bypassed.",
            "Each discovered source URL and crawl time is retained."
        ]
    }
    links_by_url = {}

    async with AsyncWebCrawler(config=browser) as crawler:
        for name, url, authority in SOURCES:
            print(f"\n[CRAWL] {name}\n       {url}")
            row = {
                "name": name, "url": url, "authority": authority,
                "crawled_utc": datetime.now(timezone.utc).isoformat(),
                "success": False, "status_code": None, "error": None,
                "links_found": 0, "markdown_file": None
            }
            try:
                result = await crawler.arun(url=url, config=config)
                row["success"] = bool(result.success)
                row["status_code"] = getattr(result, "status_code", None)
                row["error"] = getattr(result, "error_message", None)
                markdown = md_text(getattr(result, "markdown", None))
                html = getattr(result, "html", "") or ""
                title = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
                row["title"] = re.sub(r"\\s+", " ", title.group(1)).strip() if title else None

                md_path = PAGES / f"{slug(name)}.md"
                md_path.write_text(
                    f"# {name}\n\nSource: {url}\nAuthority: {authority}\n"
                    f"Crawled UTC: {row['crawled_utc']}\n\n{markdown}\n",
                    encoding="utf-8"
                )
                row["markdown_file"] = str(md_path.relative_to(ROOT))

                found = getattr(result, "links", {}) or {}
                collected = 0
                for kind in ("internal", "external"):
                    for link in found.get(kind, []) or []:
                        href = link.get("href", "")
                        label = re.sub(r"\\s+", " ", str(link.get("text", ""))).strip()
                        if not href:
                            continue
                        candidate = any(h in (href + " " + label).lower() for h in HINTS)
                        links_by_url.setdefault(href, {
                            "source_page": url, "source_name": name,
                            "authority": authority, "link_type": kind,
                            "label": label, "url": href,
                            "relevant_candidate": candidate
                        })
                        collected += 1
                row["links_found"] = collected
                print(f"       success={row['success']} status={row['status_code']} links={collected}")
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {exc}"
                print(f"       FAILED: {row['error']}")
            report["sources"].append(row)

    links = list(links_by_url.values())
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    report["unique_links"] = len(links)
    report["relevant_candidates"] = sum(x["relevant_candidate"] for x in links)

    (OUT / "crawl_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (OUT / "discovered_links.csv").open("w", newline="", encoding="utf-8-sig") as f:
        fields = ["source_page", "source_name", "authority", "link_type", "label", "url", "relevant_candidate"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(links)

    print("\n" + "=" * 68)
    print("NATIONAL LGD SOURCE DISCOVERY COMPLETE")
    print("=" * 68)
    print("Pages attempted:", len(SOURCES))
    print("Pages successful:", sum(x["success"] for x in report["sources"]))
    print("Unique links:", len(links))
    print("Relevant candidates:", report["relevant_candidates"])
    print("Report:", OUT / "crawl_report.json")
    print("Links:", OUT / "discovered_links.csv")
    print("\nThis run discovers sources only; no geography records are imported yet.")

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
