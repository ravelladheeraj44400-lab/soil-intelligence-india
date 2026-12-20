import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "national_geography" / "lgd_villages.sqlite"
if not DB.exists():
    raise SystemExit(f"Database not found: {DB}")

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
total = con.execute("SELECT COUNT(*) FROM villages").fetchone()[0]
distinct_codes = con.execute('SELECT COUNT(DISTINCT "villageCode") FROM villages').fetchone()[0]
blank_codes = con.execute("""SELECT COUNT(*) FROM villages WHERE "villageCode" IS NULL OR TRIM("villageCode") = ''""").fetchone()[0]
duplicate_groups = con.execute("""SELECT COUNT(*) FROM (SELECT "villageCode" FROM villages WHERE "villageCode" IS NOT NULL AND TRIM("villageCode") <> '' GROUP BY "villageCode" HAVING COUNT(*) > 1)""").fetchone()[0]
print("=" * 60)
print("LGD IMPORT VERIFICATION (READ ONLY)")
print("=" * 60)
print(f"Rows in SQLite: {total:,}")
print(f"Distinct village codes: {distinct_codes:,}")
print(f"Blank village codes: {blank_codes:,}")
print(f"Duplicate code groups: {duplicate_groups:,}")
print(f"API-reported total: 720,758")
print(f"API total minus database rows: {720758-total:,}")

print("\nSTATE-WISE COUNTS")
for r in con.execute("""SELECT "stateCode", "stateNameEnglish", COUNT(*) AS n FROM villages GROUP BY "stateCode", "stateNameEnglish" ORDER BY CAST("stateCode" AS INTEGER)"""):
    print(f'{r["stateCode"]:>5} | {r["stateNameEnglish"]:<35} | {r["n"]:>8,}')

print("\nANDHRA PRADESH DISTRICT COUNTS")
ap = con.execute("""SELECT "districtCode", "districtNameEnglish", COUNT(*) AS n FROM villages WHERE lower(trim("stateNameEnglish"))='andhra pradesh' GROUP BY "districtCode", "districtNameEnglish" ORDER BY CAST("districtCode" AS INTEGER)""").fetchall()
print("Districts represented:", len(ap))
for r in ap:
    print(f'{r["districtCode"]:>5} | {r["districtNameEnglish"]:<35} | {r["n"]:>7,}')

print("\nSAMPLE DUPLICATE CODES")
dups = con.execute("""SELECT "villageCode", COUNT(*) AS n, GROUP_CONCAT(DISTINCT "villageNameEnglish") AS names, GROUP_CONCAT(DISTINCT "stateNameEnglish") AS states FROM villages WHERE "villageCode" IS NOT NULL AND TRIM("villageCode")<>'' GROUP BY "villageCode" HAVING COUNT(*)>1 ORDER BY n DESC LIMIT 20""").fetchall()
if not dups:
    print("No duplicate codes in stored table.")
for r in dups:
    print(f'Code {r["villageCode"]} | rows {r["n"]} | names {r["names"]} | states {r["states"]}')
con.close()
print("\nNo data was modified.")
