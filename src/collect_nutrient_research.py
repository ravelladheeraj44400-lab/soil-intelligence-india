"""
Soil Intelligence India — Nutrient Research Collector
Uses Crawl4AI to collect source-backed soil/nutrient research pages.

Run from project root:
    py src/collect_nutrient_research.py

The collector does NOT invent nutrient values or recommendations. It saves
page text plus keyword-based evidence excerpts for human review.
"""
import asyncio
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = ROOT / "config" / "nutrient_sources.json"
OUTPUT_FILE = ROOT / "data" / "processed" / "soil_parameter_knowledge.json"
RAW_DIR = ROOT / "data" / "raw" / "nutrient_research"
REPORT_FILE = ROOT / "logs" / "nutrient_collection_report.json"

# Keyword groups are for tagging and locating evidence, not for making
# scientific conclusions.
PARAMETERS = {
    "Macronutrients": {
        "Nitrogen (N)": ["nitrogen", "n deficiency", "nitrate", "ammonium"],
        "Phosphorus (P)": ["phosphorus", "phosphate", "p deficiency"],
        "Potassium (K)": ["potassium", "k deficiency"],
    },
    "Secondary Nutrients": {
        "Calcium (Ca)": ["calcium"],
        "Magnesium (Mg)": ["magnesium"],
        "Sulphur (S)": ["sulphur", "sulfur"],
    },
    "Micronutrients": {
        "Zinc (Zn)": ["zinc"],
        "Iron (Fe)": ["iron"],
        "Boron (B)": ["boron"],
        "Manganese (Mn)": ["manganese"],
        "Copper (Cu)": ["copper"],
        "Molybdenum (Mo)": ["molybdenum"],
        "Chlorine (Cl)": ["chlorine", "chloride"],
        "Nickel (Ni)": ["nickel"],
    },
    "Chemical Indicators": {
        "Soil pH": ["soil ph", "ph of soil", "soil reaction"],
        "Electrical Conductivity (EC)": ["electrical conductivity", "soil ec", "salinity"],
        "Cation Exchange Capacity (CEC)": ["cation exchange capacity", "cec"],
        "Soil Organic Carbon": ["soil organic carbon", "organic carbon", "soil organic matter"],
    },
    "Physical Indicators": {
        "Soil Texture": ["soil texture", "sand silt clay"],
        "Bulk Density": ["bulk density"],
        "Infiltration": ["infiltration rate", "water infiltration"],
        "Hydraulic Conductivity": ["hydraulic conductivity"],
    },
    "Biological Indicators": {
        "Microbial Biomass": ["microbial biomass", "microbial biomass carbon"],
        "Soil Respiration": ["soil respiration", "microbial respiration"],
        "Earthworms": ["earthworm", "earthworms"],
        "Mycorrhiza": ["mycorrhiza", "amf colonisation", "amf colonization"],
    },
}

def read_sources():
    if not CONFIG_FILE.exists():
        raise SystemExit(f"Missing source config: {CONFIG_FILE}")
    data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("config/nutrient_sources.json must contain a JSON list.")
    return [x for x in data if x.get("enabled", True) and x.get("url")]

def get_markdown(result):
    value = getattr(result, "markdown", "") or ""
    if isinstance(value, str):
        return value
    # Crawl4AI may return a markdown result object.
    for attr in ("raw_markdown", "fit_markdown"):
        candidate = getattr(value, attr, None)
        if candidate:
            return candidate
    return str(value) if value else ""

def get_title(markdown, fallback):
    for line in markdown.splitlines():
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip()[:300]
    return fallback

def make_evidence(markdown):
    # Keep paragraph-level excerpts containing a parameter keyword.
    paragraphs = [
        re.sub(r"\s+", " ", p).strip()
        for p in re.split(r"\n\s*\n", markdown)
        if len(p.strip()) >= 45
    ]
    evidence = []
    lower_paragraphs = [(p, p.lower()) for p in paragraphs]
    for category, params in PARAMETERS.items():
        for parameter, keywords in params.items():
            hits = []
            for paragraph, lower in lower_paragraphs:
                if any(k in lower for k in keywords):
                    hits.append(paragraph[:1800])
                if len(hits) >= 8:
                    break
            if hits:
                evidence.append({
                    "category": category,
                    "parameter": parameter,
                    "evidence_excerpts": hits
                })
    return evidence

async def main():
    sources = read_sources()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)

    run_config = CrawlerRunConfig(
        cache_mode=CacheMode.ENABLED,
        check_robots_txt=True,
        word_count_threshold=10,
        excluded_tags=["nav", "footer", "aside", "script", "style", "noscript"],
        page_timeout=60000,
        verbose=False,
    )
    browser_config = BrowserConfig(browser_type="chromium", headless=True)

    records = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "collector": "Crawl4AI",
        "sources_attempted": len(sources),
        "successes": 0,
        "failures": [],
        "notes": [
            "Keyword matches are discovery aids, not verified scientific conclusions.",
            "Raw source text and URLs are retained for review.",
            "No nutrient thresholds, deficiency diagnoses or fertilizer doses are inferred."
        ]
    }

    async with AsyncWebCrawler(config=browser_config) as crawler:
        for index, source in enumerate(sources, start=1):
            url = source["url"].strip()
            print(f"[{index}/{len(sources)}] Crawling: {url}")
            try:
                result = await crawler.arun(url=url, config=run_config)
                if not result.success:
                    report["failures"].append({
                        "url": url,
                        "error": getattr(result, "error_message", "Crawl failed")
                    })
                    print("  FAILED:", getattr(result, "error_message", "Crawl failed"))
                    await asyncio.sleep(2)
                    continue

                markdown = get_markdown(result)
                if not markdown.strip():
                    report["failures"].append({"url": url, "error": "No readable markdown"})
                    print("  SKIPPED: no readable markdown")
                    await asyncio.sleep(2)
                    continue

                content_hash = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
                host = urlparse(url).netloc
                safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", host)[:60]
                raw_path = RAW_DIR / f"{index:03d}_{safe_name}_{content_hash[:10]}.md"
                raw_path.write_text(markdown, encoding="utf-8")

                title = get_title(markdown, source.get("title", host))
                parameter_groups = make_evidence(markdown)
                source_rows = 0
                for group in parameter_groups:
                    for excerpt_index, excerpt in enumerate(group["evidence_excerpts"], start=1):
                        record_id = hashlib.sha256(
                            f"{content_hash}|{group['parameter']}|{excerpt_index}".encode("utf-8")
                        ).hexdigest()[:16]
                        records.append({
                            "record_id": record_id,
                            "record_type": "nutrient_research_evidence",
                            "category": group["category"],
                            "parameter": group["parameter"],
                            "summary": "",
                            "role_in_soil_or_plant": "",
                            "deficiency_symptoms": "",
                            "excess_or_risk": "",
                            "units": "",
                            "method": "",
                            "evidence_quote": excerpt,
                            "source_name": source.get("institution", "Not specified"),
                            "source_title": title,
                            "source_url": url,
                            "publication_date": source.get("publication_date"),
                            "collected_at_utc": datetime.now(timezone.utc).isoformat(),
                            "review_status": "pending_review",
                            "evidence_type": "source_text_excerpt",
                            "raw_markdown_file": str(raw_path.relative_to(ROOT)).replace("\\\\", "/"),
                            "content_sha256": content_hash,
                        })
                        source_rows += 1

                report["successes"] += 1
                print(f"  OK: {title} | {len(markdown.split()):,} words | "
                      f"{source_rows} evidence rows")
            except Exception as exc:
                report["failures"].append({"url": url, "error": str(exc)})
                print("  ERROR:", exc)

            # Be polite to source servers; sequential crawling is intentional.
            await asyncio.sleep(2)

    # Merge by content hash so rerunning does not create repeated copies.
    existing = []
    if OUTPUT_FILE.exists():
        try:
            existing = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
            if not isinstance(existing, list):
                existing = []
        except Exception:
            existing = []

    merged = {r.get("record_id"): r for r in existing if r.get("record_id")}
    for record in records:
        merged[record["record_id"]] = record

    OUTPUT_FILE.write_text(
        json.dumps(list(merged.values()), ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    report["new_records"] = len(records)
    report["total_unique_records_in_output"] = len(merged)
    report["output_file"] = str(OUTPUT_FILE.relative_to(ROOT)).replace("\\", "/")
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\nCOLLECTION COMPLETE")
    print("New source records:", len(records))
    print("Total unique records:", len(merged))
    print("Output:", OUTPUT_FILE)
    print("Report:", REPORT_FILE)
    if report["failures"]:
        print("Failures:", len(report["failures"]), "(see report JSON)")

if __name__ == "__main__":
    asyncio.run(main())
