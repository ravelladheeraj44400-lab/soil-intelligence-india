#!/usr/bin/env python3
"""Resumable importer for the official data.gov.in LGD Villages API."""
import csv, json, sqlite3, sys, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
RESOURCE_ID = "c967fe8f-69c4-42df-8afc-8a2c98057437"
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
PAGE_SIZE = 1000
OUT = ROOT / "data" / "processed" / "national_geography"
RAW = ROOT / "data" / "raw" / "national_geography" / "lgd_villages_pages"
DB = OUT / "lgd_villages.sqlite"
CHECKPOINT = OUT / "lgd_villages_checkpoint.json"
NATIONAL_CSV = OUT / "lgd_villages_national.csv"
AP_CSV = OUT / "lgd_villages_andhra_pradesh.csv"
META = OUT / "lgd_villages_import_metadata.json"
COLS = [
    "villageCode","villageNameEnglish","villageNameLocal","villageCensus2011Code",
    "subdistrictCode","subdistrictNameEnglish","subdistrictNameLocal",
    "subdistrictCensus2011Code","districtCode","districtNameEnglish",
    "districtNameLocal","districtCensus2011Code","stateCode","stateNameEnglish",
    "stateNameLocal","stateCensus2011Code","data_gov_update_date"
]

def get_key():
    env = ROOT / ".env"
    if not env.exists():
        raise RuntimeError(".env not found in project root.")
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("DATA_GOV_IN_API_KEY="):
            key = line.split("=",1)[1].strip().strip('"').strip("'")
            if key:
                return key
    raise RuntimeError("DATA_GOV_IN_API_KEY missing from .env.")

def fetch(key, offset):
    query = urlencode({"api-key":key,"format":"json","limit":PAGE_SIZE,"offset":offset})
    req = Request(API_URL+"?"+query, headers={"User-Agent":"Soil-Intelligence-India/1.0"})
    with urlopen(req, timeout=120) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("status") != "ok" or not isinstance(data.get("records"),list):
        raise RuntimeError(data.get("message") or data.get("error") or "Unexpected API response")
    return data

def save_checkpoint(offset,total):
    tmp = CHECKPOINT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"next_offset":offset,"total":total},indent=2),encoding="utf-8")
    tmp.replace(CHECKPOINT)

def export(conn,path,where="",params=()):
    sql = "SELECT "+",".join('"'+c+'"' for c in COLS)+" FROM villages"
    if where: sql += " WHERE "+where
    sql += ' ORDER BY CAST("stateCode" AS INTEGER),CAST("districtCode" AS INTEGER),CAST("subdistrictCode" AS INTEGER),CAST("villageCode" AS INTEGER)'
    cur=conn.execute(sql,params)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f); w.writerow(COLS)
        while True:
            batch=cur.fetchmany(5000)
            if not batch: break
            w.writerows(batch)

def main():
    OUT.mkdir(parents=True,exist_ok=True); RAW.mkdir(parents=True,exist_ok=True)
    key=get_key()
    conn=sqlite3.connect(DB)
    defs=", ".join(f'"{c}" TEXT' for c in COLS)
    conn.execute(f'CREATE TABLE IF NOT EXISTS villages ({defs}, PRIMARY KEY("villageCode"))')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_villages_state ON villages("stateNameEnglish")')
    conn.commit()
    offset,total=0,0
    if CHECKPOINT.exists():
        cp=json.loads(CHECKPOINT.read_text(encoding="utf-8"))
        offset=int(cp.get("next_offset",0)); total=int(cp.get("total",0))
    print("LGD VILLAGES IMPORT")
    print("Starting offset:",f"{offset:,}","| Page size:",f"{PAGE_SIZE:,}")
    page=offset//PAGE_SIZE+1
    try:
        while True:
            for attempt in range(5):
                try:
                    data=fetch(key,offset); break
                except (HTTPError,URLError,TimeoutError,OSError,ValueError,RuntimeError) as e:
                    if attempt==4: raise
                    wait=min(5*(attempt+1),20)
                    print(f"Request issue at offset {offset:,}: {e}; retrying in {wait}s")
                    time.sleep(wait)
            records=data["records"]
            if not records: break
            total=int(data.get("total") or total or 0)
            (RAW/f"page_{offset:09d}.json").write_text(
                json.dumps(data,ensure_ascii=False),encoding="utf-8")
            placeholders=",".join("?" for _ in COLS)
            colsql=",".join('"'+c+'"' for c in COLS)
            updates=",".join(f'"{c}"=excluded."{c}"' for c in COLS if c!="villageCode")
            sql=f'INSERT INTO villages ({colsql}) VALUES ({placeholders}) ON CONFLICT("villageCode") DO UPDATE SET {updates}'
            rows=[]
            for rec in records:
                if rec.get("villageCode") is not None:
                    rows.append(tuple("" if rec.get(c) is None else str(rec.get(c)) for c in COLS))
            conn.executemany(sql,rows); conn.commit()
            next_offset=offset+len(records)
            save_checkpoint(next_offset,total)
            print(f"Page {page}: {len(records):,} records | offset {offset:,} â†’ {next_offset:,} | total {total:,}")
            offset=next_offset; page+=1
            if len(records)<PAGE_SIZE or (total and offset>=total): break
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopped safely. Run again to resume."); conn.close(); return 130
    except Exception as e:
        print("\nIMPORT PAUSED:",e)
        print("Saved pages are retained. Fix the issue and rerun to resume.")
        conn.close(); return 1

    national=conn.execute("SELECT COUNT(*) FROM villages").fetchone()[0]
    ap=conn.execute('SELECT COUNT(*) FROM villages WHERE lower(trim("stateNameEnglish"))=?',("andhra pradesh",)).fetchone()[0]
    print("\nExporting CSV files...")
    export(conn,NATIONAL_CSV)
    export(conn,AP_CSV,'lower(trim("stateNameEnglish"))=?',("andhra pradesh",))
    metadata={
        "dataset":"Local Government Directory (LGD) - Villages",
        "publisher":"Ministry of Panchayati Raj","portal":"data.gov.in",
        "resource_id":RESOURCE_ID,"api_endpoint":API_URL,
        "api_total_reported":total,"records_in_database":national,
        "andhra_pradesh_records":ap,"page_size":PAGE_SIZE,
        "database":str(DB.relative_to(ROOT)),
        "national_csv":str(NATIONAL_CSV.relative_to(ROOT)),
        "andhra_pradesh_csv":str(AP_CSV.relative_to(ROOT)),
        "raw_pages_directory":str(RAW.relative_to(ROOT)),
        "note":"Administrative directory data only; not soil measurements or boundary polygons."
    }
    META.write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    conn.close()
    print("\nIMPORT COMPLETE")
    print("National records:",f"{national:,}")
    print("Andhra Pradesh records:",f"{ap:,}")
    print("SQLite:",DB); print("National CSV:",NATIONAL_CSV); print("AP CSV:",AP_CSV)
    print("Note: these are administrative directory records, not soil data or boundary polygons.")
    return 0

if __name__=="__main__":
    sys.exit(main())

