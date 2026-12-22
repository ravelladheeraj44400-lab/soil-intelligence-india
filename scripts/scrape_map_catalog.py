"""Refresh the public metadata catalogue for official Indian soil-map portals.

Fetches public HTML landing/metadata pages only. It does not crawl tiles, download
restricted GIS data, authenticate, or bypass anti-bot controls. The curated service
metadata is kept separate from discovered links so an ordinary link is never
misrepresented as a working WMS/WFS endpoint.
"""
from __future__ import annotations
import json, re, time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "processed" / "map_catalog.json"
SOURCES = [
 {"name":"Indian National Soil Grid", "agency":"ICAR-NBSS&LUP", "url":"https://bhoomigeoportal-nbsslup.in/IndianNationalSoilGrid/", "theme":"Soil depth, texture, pH, organic carbon, EC and soil nutrients", "coverage":"India and selected named regions", "map_type":"Interactive portal", "access_note":"Portal states that data access is on payment basis; inspect access terms."},
 {"name":"Bhoomi Geoportal", "agency":"ICAR-NBSS&LUP", "url":"https://www.bhoomigeoportal-nbsslup.in/", "theme":"National and regional soil resource layers", "coverage":"National, state, district, block and selected cadastral scales", "map_type":"Interactive GIS portal", "access_note":"Layer scale and geographic coverage vary; check metadata."},
 {"name":"Bhuvan Soil Maps (NBSS&LUP)", "agency":"ISRO-NRSC / NBSS&LUP", "url":"https://bhuvan-app1.nrsc.gov.in/jsa/", "theme":"Soil maps", "coverage":"Layer-specific", "map_type":"Interactive map", "access_note":"Follow NRSC and data-licensor terms."},
 {"name":"Bhuvan Know Your Resources", "agency":"ISRO-NRSC", "url":"https://bhuvanlite.nrsc.gov.in/kyrdemo/", "theme":"Soil maps and natural-resource themes", "coverage":"India; application-specific", "map_type":"Map discovery portal", "access_note":"Linked applications have separate coverage and terms."},
 {"name":"NATMO India Soils", "agency":"NATMO", "url":"https://www.geoportal.natmo.gov.in/dataset/india-soils", "theme":"National soil thematic vector map; metadata lists WMS resource", "coverage":"India", "map_type":"Dataset metadata / map service", "access_note":"Open the resource record and verify endpoint and licence before use."},
 {"name":"NATMO Soil Types", "agency":"NATMO", "url":"https://geoportal.natmo.gov.in/dataset/soil-types", "theme":"Soil type reference map", "coverage":"India", "map_type":"Dataset metadata / atlas", "access_note":"Confirm scale, date and reuse terms in source metadata."},
 {"name":"NATMO Soil Cover", "agency":"NATMO", "url":"https://geoportal.natmo.gov.in/dataset/soil-cover", "theme":"Soil cover atlas", "coverage":"India", "map_type":"Dataset metadata / atlas", "access_note":"Confirm date and reuse terms in source metadata."},
 {"name":"NATMO Soil Texture", "agency":"NATMO", "url":"https://www.geoportal.natmo.gov.in/dataset/soil-texture-2", "theme":"Soil texture reference map", "coverage":"India", "map_type":"Dataset metadata / atlas", "access_note":"Reference map, not sample-level laboratory texture."},
 {"name":"NRSC Indian Soil Datasets (NICES)", "agency":"ISRO-NRSC", "url":"https://bhuvan-app3.nrsc.gov.in/data/download/index.php?c=p&g=TS&p=isd&s=NICES", "theme":"Indian soil datasets and carbon-related products", "coverage":"Product-specific", "map_type":"Dataset catalogue", "access_note":"Check product documentation, units, resolution, dates and redistribution terms."},
 {"name":"NRSC Soils Overview", "agency":"ISRO-NRSC", "url":"https://www.nrsc.gov.in/nrscnew/Apps_Soils_Overview.php?lang_code=en", "theme":"Soil resource mapping and soil health mapping programmes", "coverage":"National programmes and selected mapping areas", "map_type":"Official documentation", "access_note":"Documentation page; not itself a live map service."},
]
class Parser(HTMLParser):
 def __init__(self):
  super().__init__(); self.in_title=False; self.title=[]; self.description=""; self.links=[]
 def handle_starttag(self, tag, attrs):
  a=dict(attrs)
  if tag.lower()=="title": self.in_title=True
  if tag.lower()=="meta" and a.get("name","").lower() in {"description","dc.description"}: self.description=a.get("content","")[:1000]
  if tag.lower()=="a" and a.get("href"):
   href=a["href"].strip(); label=a.get("title","").strip()
   if re.search(r"wms|wmts|wfs|arcgis|service|mapserver|geoserver|download|dataset", href+" "+label, re.I): self.links.append({"label":label[:160],"href":href[:600]})
 def handle_endtag(self, tag):
  if tag.lower()=="title": self.in_title=False
 def handle_data(self, data):
  if self.in_title:
   x=re.sub(r"\s+"," ",data).strip()
   if x: self.title.append(x)
def scrape(source):
 result=dict(source); result.update({"scraped_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),"http_status":None,"page_title":"","meta_description":"","discovered_service_links":[],"scrape_status":"pending"})
 try:
  req=Request(source["url"],headers={"User-Agent":"SoilIntelligenceIndia-MapCatalogue/2.0 (public metadata collection)"})
  with urlopen(req,timeout=20) as r:
   result["http_status"]=r.status; ct=r.headers.get("Content-Type","")
   if "html" not in ct.lower(): result["scrape_status"]="reachable_non_html"; return result
   raw=r.read(2_000_000); charset=r.headers.get_content_charset() or "utf-8"
  parser=Parser(); parser.feed(raw.decode(charset,errors="replace")); result["page_title"]=" ".join(parser.title)[:300]; result["meta_description"]=parser.description; result["discovered_service_links"]=parser.links[:40]; result["scrape_status"]="ok"
 except HTTPError as e: result.update(http_status=e.code,scrape_status="http_error",error=str(e.reason)[:240])
 except (URLError,TimeoutError,OSError,ValueError) as e: result.update(scrape_status="fetch_error",error=str(e)[:240])
 return result
def main():
 OUTPUT.parent.mkdir(parents=True,exist_ok=True)
 old={}
 if OUTPUT.exists():
  try: old=json.loads(OUTPUT.read_text(encoding="utf-8"))
  except Exception: old={}
 old_by={x.get("url"):x for x in old.get("maps",[]) if isinstance(x,dict)} if isinstance(old,dict) else {}
 records=[]
 for i,src in enumerate(SOURCES,1):
  print(f"[{i}/{len(SOURCES)}] {src['name']}",flush=True); fresh=scrape(src)
  # Keep last successful scrape metadata if a transient error occurs.
  prior=old_by.get(src["url"],{})
  if fresh["scrape_status"] in {"fetch_error","http_error"} and prior.get("scrape_status")=="ok":
   fresh["previous_successful_scrape"]=prior
  records.append(fresh); time.sleep(0.8)
 payload={"generated_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),"purpose":"Public metadata and source-link catalogue only; not a tile mirror or a licence grant.","maps":records}
 OUTPUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
 print(f"Saved {len(records)} source records to {OUTPUT}")
if __name__=="__main__": main()
