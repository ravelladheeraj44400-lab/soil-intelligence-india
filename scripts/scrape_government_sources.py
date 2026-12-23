#!/usr/bin/env python3
"""Respectful metadata collector for public Indian government soil/geospatial sources.

- Reads only the curated allow-list below.
- Checks robots.txt before fetching each page.
- One page per source by default; low request rate and bounded response size.
- Extracts page metadata plus links to public PDFs, CSVs, GIS and OGC service candidates.
- Does not bypass logins, CAPTCHAs, anti-bot controls or paywalls.
- Does not download map tiles or protected datasets.
"""
from __future__ import annotations
import json, re, time, urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed" / "government_source_catalog.json"
USER_AGENT = "SoilIntelligenceIndiaResearchBot/1.0 (+public research catalogue)"
MAX_BYTES = 2_000_000
TIMEOUT = 18
DELAY_SECONDS = 2.0

SOURCES = [
    {"agency":"ICAR–NBSS&LUP","name":"BHOOMI Geoportal","theme":"Soil grids, pH, organic carbon, available nutrients, erosion, salinity","url":"https://www.bhoomigeoportal-nbsslup.in/","priority":"critical"},
    {"agency":"ICAR–NBSS&LUP","name":"BHOOMI services overview","theme":"Soil geospatial services and national soil information system","url":"https://bhoomigeoportal-nbsslup.in/BHOOMI_Geoportal/Menu/about_bhoomi_services.html","priority":"critical"},
    {"agency":"ICAR–NBSS&LUP","name":"Indian National Soil Grid","theme":"National and regional digital soil mapping","url":"https://bhoomigeoportal-nbsslup.in/IndianNationalSoilGrid/","priority":"critical"},
    {"agency":"ICAR","name":"ICAR institutional portal","theme":"Agricultural research, institutes, publications","url":"https://icar.org.in/","priority":"high"},
    {"agency":"Ministry of Agriculture & Farmers Welfare","name":"Soil Health Card Portal","theme":"Soil health cards, soil testing and recommendations","url":"https://soilhealth.dac.gov.in/","priority":"critical"},
    {"agency":"NRSC / ISRO","name":"NRSC Soil Applications","theme":"Soil Health Card, erosion, salt affected and waterlogging","url":"https://www.nrsc.gov.in/nrscnew/Apps_Soils_Apps.php","priority":"critical"},
    {"agency":"NRSC / ISRO","name":"NRSC Indian Soil Datasets","theme":"Soil depth, texture and soil carbon products","url":"https://bhuvan-app3.nrsc.gov.in/data/download/index.php?c=p&g=TS&p=isd&s=NICES","priority":"critical"},
    {"agency":"NRSC / ISRO","name":"Bhuvan Thematic Services","theme":"Land use, land degradation and natural resources","url":"https://bhuvan.nrsc.gov.in/","priority":"high"},
    {"agency":"NATMO / DST","name":"NATMO India Soils","theme":"National soil thematic dataset and WMS metadata","url":"https://www.geoportal.natmo.gov.in/dataset/india-soils","priority":"critical"},
    {"agency":"NATMO / DST","name":"NATMO Soil Types","theme":"Soil type thematic reference","url":"https://geoportal.natmo.gov.in/dataset/soil-types","priority":"high"},
    {"agency":"NATMO / DST","name":"NATMO Soil Cover","theme":"Soil cover thematic atlas","url":"https://geoportal.natmo.gov.in/dataset/soil-cover","priority":"high"},
    {"agency":"NATMO / DST","name":"NATMO Soil Texture","theme":"Soil texture reference layer","url":"https://www.geoportal.natmo.gov.in/dataset/soil-texture-2","priority":"high"},
    {"agency":"National Spatial Data Infrastructure","name":"NSDI / National Data Registry","theme":"National geospatial data discovery and standards","url":"https://www.nsdi.gov.in/","priority":"high"},
    {"agency":"NIC","name":"Bharat Maps","theme":"Government GIS service directory and base geography","url":"https://mapservice.gov.in/gismapserviceMVC","priority":"high"},
    {"agency":"Survey of India","name":"Online Maps Portal","theme":"Topographic and geospatial reference data","url":"https://onlinemaps.surveyofindia.gov.in/AboutPortal.aspx","priority":"high"},
    {"agency":"data.gov.in","name":"Open Government Data Platform","theme":"Open datasets and API catalogue","url":"https://www.data.gov.in/","priority":"critical"},
    {"agency":"Andhra Pradesh Government","name":"AP Agriculture Department","theme":"State agriculture programmes and soil-related information","url":"https://apagri.ap.gov.in/","priority":"high"},
    {"agency":"Andhra Pradesh Government","name":"AP State Portal","theme":"Government departments, policies and public resources","url":"https://www.ap.gov.in/","priority":"medium"},
    {"agency":"ANGRAU","name":"Acharya N.G. Ranga Agricultural University","theme":"Soil science research, extension publications and recommendations","url":"https://angrau.ac.in/","priority":"high"},
    {"agency":"ICAR–CRIDA","name":"Central Research Institute for Dryland Agriculture","theme":"Dryland soil, watershed and climate-resilient agriculture research","url":"https://www.icar-crida.res.in/","priority":"high"},
    {"agency":"ICAR–IISS","name":"Indian Institute of Soil Science","theme":"Soil health, fertility, carbon and soil biology research","url":"https://iiss.icar.gov.in/","priority":"high"},
    {"agency":"ICAR–IARI","name":"Indian Agricultural Research Institute","theme":"Soil science research and publications","url":"https://www.iari.res.in/","priority":"medium"},
    {"agency":"Department of Land Resources","name":"Wasteland / land resources","theme":"Land degradation, land resources and watershed programmes","url":"https://dolr.gov.in/","priority":"medium"},
]

RESOURCE_EXTS = (".pdf",".csv",".xlsx",".xls",".zip",".shp",".gpkg",".geojson",".tif",".tiff",".kml",".xml",".json")
RESOURCE_HINTS = ("wms","wfs","wmts","arcgis","feature service","download","dataset","api","catalogue","catalog")

def can_fetch(url: str, session: requests.Session) -> tuple[bool,str]:
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    try:
        resp = session.get(robots_url, timeout=8, headers={"User-Agent":USER_AGENT}, stream=True)
        if resp.status_code == 404:
            return True, "robots.txt not found (404)"
        if resp.status_code >= 400:
            return False, f"robots.txt unavailable ({resp.status_code}); skipped conservatively"
        content = resp.raw.read(256_000, decode_content=True).decode("utf-8","replace")
        rp.parse(content.splitlines())
        return rp.can_fetch(USER_AGENT, url), "robots.txt checked"
    except requests.RequestException as exc:
        return False, f"robots.txt check failed; skipped: {exc.__class__.__name__}"

def scrape_one(item: dict, session: requests.Session) -> dict:
    record = dict(item)
    record.update({
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "status":"pending","page_title":"","description":"","h1":"",
        "resource_count":0,"resources":[],"error":""
    })
    allowed, robots_note = can_fetch(item["url"], session)
    record["robots_status"] = robots_note
    if not allowed:
        record["status"] = "skipped_robots"
        return record
    try:
        with session.get(
            item["url"], timeout=TIMEOUT, stream=True,
            headers={"User-Agent":USER_AGENT, "Accept":"text/html,application/xhtml+xml,application/pdf;q=0.8"}
        ) as response:
            record["http_status"] = response.status_code
            if response.status_code != 200:
                record["status"] = "http_error"
                record["error"] = f"HTTP {response.status_code}"
                return record
            content_type = response.headers.get("content-type","").lower()
            if "html" not in content_type and "xml" not in content_type:
                record["status"] = "non_html_source"
                record["description"] = f"Source returned {content_type or 'unknown content type'}; preserved as a portal resource."
                return record
            chunks, size = [], 0
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk: continue
                remaining = MAX_BYTES - size
                if remaining <= 0: break
                chunks.append(chunk[:remaining]); size += min(len(chunk), remaining)
                if size >= MAX_BYTES: break
            raw = b"".join(chunks)
        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script","style","noscript","svg"]):
            tag.decompose()
        record["page_title"] = (soup.title.get_text(" ",strip=True) if soup.title else "")[:300]
        h1 = soup.find("h1")
        record["h1"] = h1.get_text(" ",strip=True)[:300] if h1 else ""
        desc = soup.find("meta", attrs={"name":re.compile("^description$",re.I)})
        record["description"] = (desc.get("content","") if desc else "")[:1200]
        resources, seen = [], set()
        for a in soup.find_all("a", href=True):
            href = urljoin(response.url, a["href"].strip())
            parsed = urlparse(href)
            if parsed.scheme not in ("http","https") or href in seen:
                continue
            label = a.get_text(" ",strip=True)[:220]
            low = (href + " " + label).lower()
            if href.lower().split("?")[0].endswith(RESOURCE_EXTS) or any(h in low for h in RESOURCE_HINTS):
                seen.add(href)
                resources.append({"label":label,"url":href,"resource_type":"candidate"})
            if len(resources) >= 150:
                break
        record["resources"] = resources
        record["resource_count"] = len(resources)
        record["status"] = "ok"
        # Short visible-text extract for source discovery; no inference of measurements.
        record["page_text_excerpt"] = re.sub(r"\s+"," ",soup.get_text(" ",strip=True))[:1800]
    except requests.RequestException as exc:
        record["status"] = "request_error"
        record["error"] = f"{exc.__class__.__name__}: {exc}"
    except Exception as exc:
        record["status"] = "parse_error"
        record["error"] = f"{exc.__class__.__name__}: {exc}"
    return record

def main():
    session = requests.Session()
    results=[]
    for i,item in enumerate(SOURCES):
        print(f"[{i+1}/{len(SOURCES)}] {item['name']}")
        results.append(scrape_one(item,session))
        time.sleep(DELAY_SECONDS)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    payload={
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "collector":"Soil Intelligence India Government Source Collector 1.0",
        "scope":"Curated public government and research portal metadata; not exhaustive.",
        "sources":results
    }
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"\nSaved {len(results)} source records to {OUT}")
    print("Successful:",sum(x["status"]=="ok" for x in results))
    print("Skipped by robots:",sum(x["status"]=="skipped_robots" for x in results))

if __name__ == "__main__":
    main()
