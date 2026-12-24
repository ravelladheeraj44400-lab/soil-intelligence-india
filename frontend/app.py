
import json
import sqlite3
import textwrap
from pathlib import Path
from datetime import datetime

import streamlit as st
import pandas as pd
import altair as alt
import math

try:
    import folium
    from streamlit_folium import st_folium
except ImportError:
    folium = None
    st_folium = None


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

SOURCE_FILE = ROOT / "config" / "sources.json"
KNOWLEDGE_FILE = (
    ROOT / "data" / "processed" /
    "CEEW_SOIL_KNOWLEDGE_RECORDS.json"
)

SOIL_CARBON_DIR = ROOT / "data" / "processed" / "nrsc_soil_carbon"
SOIL_CARBON_CSV = SOIL_CARBON_DIR / "nrsc_soil_carbon_grid.csv"
SOIL_CARBON_METADATA = SOIL_CARBON_DIR / "nrsc_soil_carbon_metadata.json"

# National LGD administrative village directory
LGD_DB = ROOT / "data" / "processed" / "national_geography" / "lgd_villages.sqlite"
LGD_AP_CSV = ROOT / "data" / "processed" / "national_geography" / "lgd_villages_andhra_pradesh.csv"
LGD_NATIONAL_CSV = ROOT / "data" / "processed" / "national_geography" / "lgd_villages_national.csv"
PARAMETER_KNOWLEDGE_FILE = ROOT / "data" / "processed" / "soil_parameter_knowledge.json"
SOIL_MEASUREMENTS_DB = ROOT / "data" / "processed" / "soil_measurements.sqlite"
PUBLIC_SOIL_DIR = ROOT / "data" / "processed" / "public_soil_intelligence"
MAP_CATALOG_FILE = ROOT / "data" / "processed" / "map_catalog.json"

# Telangana Soil Atlas (Khammam district coverage only)
TELANGANA_ATLAS_DB = (
    ROOT / "data" / "raw" / "telangana_soil_atlas" /
    "telangana_soil_atlas.sqlite"
)

st.set_page_config(
    page_title="Soil Intelligence India",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ============================================================
# HTML RENDERING HELPER
# ============================================================

def render_html(content):
    """Remove Python indentation before rendering HTML."""
    st.markdown(
        textwrap.dedent(content).strip(),
        unsafe_allow_html=True
    )


# ============================================================
# DATA LOADING
# ============================================================

def load_json(path):
    if not path.exists():
        return None

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        return None


def get_records(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ("records", "knowledge_records", "data", "sources"):
            if isinstance(data.get(key), list):
                return data[key]

    return []


@st.cache_data(show_spinner="Loading NRSC soil-carbon grid...")
def load_soil_carbon_csv(path_string):
    return pd.read_csv(path_string)


@st.cache_data(show_spinner=False)
def load_soil_carbon_metadata(path_string):
    with open(path_string, "r", encoding="utf-8") as file:
        return json.load(file)


@st.cache_data(show_spinner="Checking soil classification database...")
def get_classification_metadata(db_path):
    """Read compact metadata only; never load all 10.8 million rows into pandas."""
    db = Path(db_path)
    if not db.exists():
        return {"available": False, "total": 0, "years": [], "nutrients": []}
    try:
        with sqlite3.connect(str(db)) as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                ("soil_nutrient_classification",)
            ).fetchone()
            if not exists:
                return {"available": False, "total": 0, "years": [], "nutrients": []}
            total = conn.execute(
                "SELECT COUNT(*) FROM soil_nutrient_classification"
            ).fetchone()[0]
            years = [
                row[0] for row in conn.execute(
                    """SELECT DISTINCT observation_year
                       FROM soil_nutrient_classification
                       WHERE observation_year IS NOT NULL AND TRIM(observation_year) <> ''
                       ORDER BY observation_year DESC"""
                )
            ]
            nutrients = [
                row[0] for row in conn.execute(
                    """SELECT DISTINCT nutrient_name
                       FROM soil_nutrient_classification
                       WHERE nutrient_name IS NOT NULL AND TRIM(nutrient_name) <> ''
                       ORDER BY nutrient_name"""
                )
            ]
        return {
            "available": True,
            "total": int(total),
            "years": [str(x) for x in years],
            "nutrients": [str(x) for x in nutrients],
        }
    except sqlite3.Error:
        return {"available": False, "total": 0, "years": [], "nutrients": []}


@st.cache_data(show_spinner="Searching soil nutrient classifications...")
def search_classification_records(
    db_path, state_name, district_name, village_query,
    nutrient_name, observation_year, nutrient_level, limit=500
):
    """Return compact SQL summaries and a capped page of source records."""
    empty = {
        "total": 0, "villages": 0,
        "levels": pd.DataFrame(columns=["nutrient_level", "records"]),
        "records": pd.DataFrame(),
    }
    db = Path(db_path)
    if not db.exists():
        return empty

    where = []
    params = []

    if state_name and state_name != "All India":
        where.append("LOWER(COALESCE(state_name, '')) = LOWER(?)")
        params.append(state_name)
    if district_name and district_name != "All districts":
        where.append("LOWER(COALESCE(district_name, '')) = LOWER(?)")
        params.append(district_name)
    if village_query and village_query.strip():
        where.append(
            "(INSTR(LOWER(COALESCE(village_name, '')), LOWER(?)) > 0 "
            "OR INSTR(LOWER(COALESCE(village_code, '')), LOWER(?)) > 0)"
        )
        params.extend([village_query.strip(), village_query.strip()])
    if nutrient_name and nutrient_name != "All parameters":
        where.append("LOWER(COALESCE(nutrient_name, '')) = LOWER(?)")
        params.append(nutrient_name)
    if observation_year and observation_year != "All available years":
        where.append("CAST(observation_year AS TEXT) = ?")
        params.append(observation_year)
    if nutrient_level and nutrient_level != "All classifications":
        where.append("LOWER(COALESCE(nutrient_level, '')) = LOWER(?)")
        params.append(nutrient_level)

    clause = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        with sqlite3.connect(str(db)) as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM soil_nutrient_classification" + clause,
                params
            ).fetchone()[0]
            villages = conn.execute(
                "SELECT COUNT(DISTINCT village_code) "
                "FROM soil_nutrient_classification" + clause,
                params
            ).fetchone()[0]
            levels = pd.read_sql_query(
                """SELECT nutrient_level, COUNT(*) AS records
                   FROM soil_nutrient_classification""" + clause +
                " GROUP BY nutrient_level ORDER BY records DESC",
                conn, params=params
            )
            records = pd.read_sql_query(
                """SELECT observation_year, state_name, district_name,
                          block_name, village_name, village_code,
                          nutrient_name, nutrient_type, nutrient_level,
                          original_value, value_semantics_status, source_url
                   FROM soil_nutrient_classification""" + clause +
                " ORDER BY state_name, district_name, village_name LIMIT ?",
                conn, params=params + [int(limit)]
            )
        return {
            "total": int(total),
            "villages": int(villages or 0),
            "levels": levels,
            "records": records,
        }
    except (sqlite3.Error, pd.errors.DatabaseError):
        return empty


def _normalise_column_name(value):
    return "".join(ch.lower() for ch in str(value) if ch.isalnum())


@st.cache_data(show_spinner="Loading national LGD village directory...")
def load_lgd_villages(db_path, national_csv_path, ap_csv_path):
    """Load the national LGD directory and standardise common field names.

    The database schema is inspected at runtime; no table name is assumed.
    The source rows are administrative records, not soil measurements or
    village boundary polygons.
    """
    raw = None
    source_label = None

    db = Path(db_path)
    if db.exists():
        connection = sqlite3.connect(str(db))
        try:
            tables = pd.read_sql_query(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
                connection
            )["name"].tolist()
            candidates = []
            for table in tables:
                escaped = table.replace('"', '""')
                columns = pd.read_sql_query(f'PRAGMA table_info("{escaped}")', connection)
                col_names = columns["name"].astype(str).tolist()
                normalised = {_normalise_column_name(c) for c in col_names}
                if "villagecode" in normalised:
                    count = pd.read_sql_query(
                        f'SELECT COUNT(*) AS n FROM "{escaped}"', connection
                    )["n"].iloc[0]
                    candidates.append((int(count), table))
            if candidates:
                _, selected_table = max(candidates)
                escaped = selected_table.replace('"', '""')
                raw = pd.read_sql_query(f'SELECT * FROM "{escaped}"', connection)
                source_label = f"SQLite: {selected_table}"
        finally:
            connection.close()

    if raw is None:
        for candidate in (Path(national_csv_path), Path(ap_csv_path)):
            if candidate.exists():
                raw = pd.read_csv(candidate, low_memory=False)
                source_label = str(candidate.name)
                break

    if raw is None or raw.empty:
        return pd.DataFrame(), "Not found"

    aliases = {
        "village_code": ["villagecode", "lgdvillagecode"],
        "village_name": ["villagenameenglish", "villagename", "village"],
        "local_name": ["villagenamelocal"],
        "district_code": ["districtcode", "lgddistrictcode"],
        "district_name": ["districtnameenglish", "districtname", "district"],
        "subdistrict_code": ["subdistrictcode", "talukcode", "blockcode", "mandalcode"],
        "subdistrict_name": ["subdistrictnameenglish", "subdistrictname", "subdistrict", "talukname", "blockname", "mandalname"],
        "state_code": ["statecode", "lgdstatecode"],
        "state_name": ["statenameenglish", "statename", "state"],
        "census_code": ["villagecensus2011code", "censusvillagecode"],
        "updated_on": ["lastupdated", "updatedon", "lastupdateddate", "updateddate"],
    }
    lookup = {_normalise_column_name(c): c for c in raw.columns}
    rename = {}
    for standard, possible in aliases.items():
        for candidate in possible:
            if candidate in lookup:
                rename[lookup[candidate]] = standard
                break
    data = raw.rename(columns=rename).copy()

    for column in ("village_code", "village_name", "district_name", "subdistrict_name", "state_name"):
        if column not in data.columns:
            data[column] = ""
        data[column] = data[column].fillna("").astype(str).str.strip()

    for column in ("state_code", "district_code", "subdistrict_code", "census_code", "local_name", "updated_on"):
        if column not in data.columns:
            data[column] = ""
        data[column] = data[column].fillna("").astype(str).str.strip()

    # Keep one directory row per village code for browsing. Original source
    # records remain untouched in the source database and CSV files.
    data = data[data["village_code"] != ""].drop_duplicates(
        subset=["village_code"], keep="first"
    ).reset_index(drop=True)
    return data, source_label


source_data = load_json(SOURCE_FILE)
knowledge_data = load_json(KNOWLEDGE_FILE)

source_records = get_records(source_data)
knowledge_records = get_records(knowledge_data)
parameter_knowledge_data = load_json(PARAMETER_KNOWLEDGE_FILE)
parameter_knowledge_records = get_records(parameter_knowledge_data)
lgd_df, lgd_source = load_lgd_villages(
    str(LGD_DB), str(LGD_NATIONAL_CSV), str(LGD_AP_CSV)
)

classification_meta = get_classification_metadata(str(SOIL_MEASUREMENTS_DB))



# ============================================================
# TELANGANA_SOIL_ATLAS_INTEGRATION_V1
# TELANGANA SOIL ATLAS DATA ACCESS
# ============================================================

@st.cache_data(show_spinner="Loading Khammam soil-atlas coverage...")
def load_telangana_atlas_options(db_path):
    import sqlite3
    from pathlib import Path
    path = Path(db_path)
    if not path.exists():
        return {"available": False, "districts": [], "mandals": [], "villages": [], "soil_types": [], "count": 0}
    try:
        with sqlite3.connect(str(path)) as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='soil_atlas_features'"
            ).fetchone()
            if not exists:
                return {"available": False, "districts": [], "mandals": [], "villages": [], "soil_types": [], "count": 0}
            count = conn.execute("SELECT COUNT(*) FROM soil_atlas_features").fetchone()[0]
            def distinct_json(expr):
                sql = (
                    "SELECT DISTINCT TRIM(COALESCE(json_extract(attributes_json, '"
                    + expr +
                    "'), '')) FROM soil_atlas_features "
                    "WHERE TRIM(COALESCE(json_extract(attributes_json, '" + expr +
                    "'), '')) <> '' ORDER BY 1"
                )
                return [r[0] for r in conn.execute(sql)]
            return {
                "available": True, "count": int(count),
                "districts": distinct_json("$.District"),
                "mandals": distinct_json("$.Mandal"),
                "villages": distinct_json("$.Village"),
                "soil_types": distinct_json("$.Soil_Type")
            }
    except Exception:
        return {"available": False, "districts": [], "mandals": [], "villages": [], "soil_types": [], "count": 0}


@st.cache_data(show_spinner="Reading selected soil-atlas polygons...")
def load_telangana_atlas_features(db_path, district, mandal, village, soil_type, limit=2500):
    import sqlite3
    import json
    from pathlib import Path
    if not Path(db_path).exists():
        return [], 0
    clauses, params = [], []
    for field, value in (("District", district), ("Mandal", mandal),
                         ("Village", village), ("Soil_Type", soil_type)):
        if value and value != "All":
            clauses.append("TRIM(COALESCE(json_extract(attributes_json, '$." + field + "'), '')) = ?")
            params.append(value)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    try:
        with sqlite3.connect(db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM soil_atlas_features" + where, params).fetchone()[0]
            rows = conn.execute(
                "SELECT fid, attributes_json, geometry_json FROM soil_atlas_features"
                + where + " ORDER BY fid LIMIT ?", params + [int(limit)]
            ).fetchall()
    except Exception:
        return [], 0

    features = []
    for fid, attributes_json, geometry_json in rows:
        try:
            attrs = json.loads(attributes_json or "{}")
            geom = json.loads(geometry_json or "{}")
            rings = geom.get("rings") if isinstance(geom, dict) else None
            if not rings:
                continue
            features.append({
                "type": "Feature", "id": int(fid),
                "properties": {
                    "FID": int(fid), "Village": attrs.get("Village") or "",
                    "Mandal": attrs.get("Mandal") or "", "District": attrs.get("District") or "",
                    "Soil_Type": attrs.get("Soil_Type") or "",
                    "Soil_Descr": attrs.get("Soil_Descr") or "",
                    "Land_capab": attrs.get("Land_capab") or "",
                    "ROCK_TYPE": attrs.get("ROCK_TYPE") or "",
                    "Physiograp": attrs.get("Physiograp") or "",
                    "Area": attrs.get("Area")
                },
                "geometry": {"type": "Polygon", "coordinates": rings}
            })
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return features, int(total)


# ============================================================
# INTERACTIVE VILLAGE STATUS JOIN + LAND-USE ANALYTICS
# ============================================================

@st.cache_data(show_spinner="Joining selected nutrient classifications to atlas villages...")
def load_village_status_join(db_path, district_name, nutrient_name, mandal_name="All", state_name="Telangana"):
    """Aggregate source classifications at village/mandal level for polygon colouring.

    Uses exact administrative context where present. The output is a mode of
    source classification labels and record counts, not a measured soil score.
    """
    if not Path(db_path).exists() or not nutrient_name:
        return {}
    where = [
        "LOWER(TRIM(COALESCE(state_name,''))) = LOWER(?)",
        "LOWER(TRIM(COALESCE(district_name,''))) = LOWER(?)",
        "LOWER(TRIM(COALESCE(nutrient_name,''))) = LOWER(?)",
        "TRIM(COALESCE(village_name,'')) <> ''",
    ]
    params = [state_name, district_name, nutrient_name]
    if mandal_name and mandal_name not in ("All", ""):
        where.append("LOWER(TRIM(COALESCE(block_name,''))) = LOWER(?)")
        params.append(mandal_name)
    try:
        with sqlite3.connect(db_path) as conn:
            rows = conn.execute(
                """SELECT LOWER(TRIM(COALESCE(village_name,''))) AS village_key,
                          LOWER(TRIM(COALESCE(block_name,''))) AS mandal_key,
                          nutrient_level, COUNT(*) AS record_count
                   FROM soil_nutrient_classification WHERE """ + " AND ".join(where) +
                " GROUP BY village_key, mandal_key, nutrient_level",
                params
            ).fetchall()
        grouped = {}
        for village_key, mandal_key, level, count in rows:
            if not village_key:
                continue
            key = (village_key, mandal_key)
            item = grouped.setdefault(key, {"levels": {}, "records": 0})
            label = str(level or "Not specified").strip()
            item["levels"][label] = item["levels"].get(label, 0) + int(count)
            item["records"] += int(count)
        for item in grouped.values():
            item["status"] = max(item["levels"], key=item["levels"].get)
        # Also retain village-only aggregates as a fallback where atlas mandal
        # labels do not match the classification source's block naming.
        by_village = {}
        for (village, _mandal), item in grouped.items():
            target = by_village.setdefault(village, {"levels": {}, "records": 0})
            target["records"] += item["records"]
            for level, count in item["levels"].items():
                target["levels"][level] = target["levels"].get(level, 0) + count
        for item in by_village.values():
            item["status"] = max(item["levels"], key=item["levels"].get)
        return {"by_village_mandal": grouped, "by_village": by_village}
    except Exception:
        return {}


@st.cache_data(show_spinner="Checking whether land-use labels exist in the classification database...")
def inspect_land_use_schema(db_path):
    """Check schema before attempting forest/agriculture comparisons."""
    if not Path(db_path).exists():
        return {"available": False, "columns": [], "table": None}
    try:
        with sqlite3.connect(db_path) as conn:
            cols = conn.execute("PRAGMA table_info(soil_nutrient_classification)").fetchall()
        names = [str(row[1]) for row in cols]
        candidates = [c for c in names if c.lower().replace("_", "") in
                      {"landuse", "landusetype", "landcover", "landcovertype", "landclass"}]
        return {"available": bool(candidates), "columns": candidates, "table": "soil_nutrient_classification"}
    except Exception:
        return {"available": False, "columns": [], "table": None}


@st.cache_data(show_spinner="Comparing forest and agricultural classifications...")
def compare_existing_land_use_records(db_path, nutrient_name, state_name="All India", district_name="All districts", year="All available years"):
    schema = inspect_land_use_schema(db_path)
    if not schema.get("available"):
        return pd.DataFrame(), schema
    col = schema["columns"][0]
    # Column name comes only from PRAGMA schema metadata; quote safely.
    safe_col = '"' + col.replace('"', '""') + '"'
    clauses = ["LOWER(TRIM(COALESCE(nutrient_name,''))) = LOWER(?)"]
    params = [nutrient_name]
    if state_name != "All India":
        clauses.append("LOWER(TRIM(COALESCE(state_name,''))) = LOWER(?)")
        params.append(state_name)
    if district_name != "All districts":
        clauses.append("LOWER(TRIM(COALESCE(district_name,''))) = LOWER(?)")
        params.append(district_name)
    if year != "All available years":
        clauses.append("CAST(observation_year AS TEXT) = ?")
        params.append(year)
    sql = ("SELECT " + safe_col + " AS land_use, nutrient_level, COUNT(*) AS records "
           "FROM soil_nutrient_classification WHERE " + " AND ".join(clauses) +
           " GROUP BY land_use, nutrient_level ORDER BY land_use, records DESC")
    try:
        with sqlite3.connect(db_path) as conn:
            frame = pd.read_sql_query(sql, conn, params=params)
        if not frame.empty:
            frame["land_use_clean"] = frame["land_use"].map(_normalise_land_use)
        return frame, schema
    except Exception:
        return pd.DataFrame(), schema


def _normalise_land_use(value):
    value = str(value or "").strip().lower()
    aliases = {
        "forest land": "Forest", "forest": "Forest", "forests": "Forest",
        "agriculture": "Agricultural", "agricultural land": "Agricultural",
        "cropland": "Agricultural", "crop land": "Agricultural", "cultivated": "Agricultural",
        "fallow": "Fallow", "fallow land": "Fallow", "grassland": "Grassland",
        "plantation": "Plantation", "scrub": "Scrub", "other": "Other"
    }
    return aliases.get(value, str(value).strip().title())


LAND_USE_TEMPLATE = pd.DataFrame([
    {"location_id":"sample-forest-001", "state_name":"Example state", "district_name":"Example district",
     "village_name":"Example village", "land_use":"Forest", "nutrient_name":"Nitrogen",
     "nutrient_level":"High", "value":None, "unit":"kg/ha", "observation_year":"2025",
     "source_name":"Enter source", "source_url":"https://example.gov.in/dataset"},
    {"location_id":"sample-agri-001", "state_name":"Example state", "district_name":"Example district",
     "village_name":"Example village", "land_use":"Agricultural", "nutrient_name":"Nitrogen",
     "nutrient_level":"Low", "value":None, "unit":"kg/ha", "observation_year":"2025",
     "source_name":"Enter source", "source_url":"https://example.gov.in/dataset"}
])


# ============================================================
# DESIGN
# ============================================================

# A consistent dark, calm visual system for charts and Streamlit components.
def _soil_chart_theme():
    return {
        "config": {
            "background": "#171D27",
            "view": {"stroke": "#303B4B", "strokeWidth": 1},
            "title": {"color": "#F3F0E9", "font": "Manrope", "fontSize": 16, "fontWeight": 700, "anchor": "start"},
            "axis": {"labelColor": "#B8C2D0", "titleColor": "#DCE3EB", "gridColor": "#303B4B", "domainColor": "#536174", "tickColor": "#536174", "labelFont": "DM Sans", "titleFont": "DM Sans"},
            "legend": {"labelColor": "#DCE3EB", "titleColor": "#DCE3EB", "labelFont": "DM Sans", "titleFont": "DM Sans"},
        }
    }

try:
    alt.themes.register("soil_night", _soil_chart_theme)
    alt.themes.enable("soil_night")
except Exception:
    pass

render_html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@500;600;700;800&display=swap');
:root {
  --canvas:#11151D; --panel:#1A202B; --panel2:#202938; --panel3:#273344;
  --ink:#F2F0EA; --muted:#AAB4C2; --line:#303B4B; --line2:#3A4657;
  --gold:#E6B96C; --blue:#86AEE0; --coral:#D98D83; --lavender:#B7A0D9; --teal:#83BFC0;
}
html,body,[class*="css"] {font-family:'DM Sans',sans-serif;}
.stApp {background:radial-gradient(ellipse at 88% 0%,rgba(91,112,145,.18),transparent 28%),radial-gradient(ellipse at 8% 44%,rgba(174,126,74,.07),transparent 32%),linear-gradient(145deg,#11151D 0%,#151B25 58%,#11151D 100%);color:var(--ink);}
[data-testid="stHeader"] {background:rgba(17,21,29,.94);}
[data-testid="stAppViewContainer"] {background:transparent;}
.block-container {max-width:1600px;padding-top:2.2rem;padding-bottom:4rem;}
[data-testid="stSidebar"] {background:linear-gradient(180deg,#121821 0%,#171F2B 58%,#1B2532 100%);border-right:1px solid #344052;}
[data-testid="stSidebar"] * {color:#E7ECF2 !important;}
[data-testid="stSidebar"] hr {border-color:#344052;margin:1.1rem 0;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1 {font-family:Manrope,sans-serif;font-size:1.22rem;letter-spacing:-.5px;color:#F5F2EA !important;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {color:#AAB6C5 !important;}
[data-testid="stSidebar"] [data-testid="stRadio"] label {padding:10px 12px;border-radius:11px;margin:3px 0;color:#D6DEE8 !important;transition:all .18s ease;border:1px solid transparent;}
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {background:#263244;border-color:#3C4A5F;}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {background:linear-gradient(100deg,#344357,#29384A);border:1px solid #61748B;box-shadow:inset 3px 0 0 var(--gold);}
h1,h2,h3,h4,[data-testid="stMarkdownContainer"] h1,[data-testid="stMarkdownContainer"] h2,[data-testid="stMarkdownContainer"] h3,[data-testid="stMarkdownContainer"] h4 {color:var(--ink) !important;font-family:Manrope,'DM Sans',sans-serif;letter-spacing:-.45px;}
[data-testid="stMarkdownContainer"] p,[data-testid="stMarkdownContainer"] li,[data-testid="stCaptionContainer"] {color:var(--muted);line-height:1.72;}
[data-testid="stMarkdownContainer"] strong {color:#F4F1E9;}
.page-kicker {color:var(--gold);text-transform:uppercase;letter-spacing:2px;font-size:10px;font-weight:800;margin:0 0 9px;}
.page-heading-panel {position:relative;overflow:hidden;background:linear-gradient(112deg,#202A38 0%,#263447 58%,#303B4B 100%);border:1px solid #46566B;border-radius:22px;padding:31px 36px 29px;margin:0 0 30px;box-shadow:0 18px 44px rgba(0,0,0,.22);}
.page-heading-panel:after {content:'';position:absolute;width:230px;height:230px;right:-65px;top:-120px;border:1px solid rgba(230,185,108,.25);border-radius:50%;box-shadow:0 0 0 24px rgba(230,185,108,.035),0 0 0 52px rgba(230,185,108,.025);}
.page-heading-panel h2 {color:#F7F4ED !important;font-size:clamp(28px,3vw,40px);font-weight:800;margin:0 0 9px;position:relative;z-index:1;}
.page-heading-panel p {color:#C1CBD7 !important;margin:0;max-width:980px;font-size:15px;position:relative;z-index:1;}
.hero {position:relative;overflow:hidden;background:radial-gradient(circle at 86% 18%,rgba(230,185,108,.2),transparent 24%),linear-gradient(116deg,#202B3A 0%,#2A3B50 56%,#354456 100%);padding:48px 48px 44px;border:1px solid #4B5B70;border-radius:24px;color:#fff;margin:0 0 28px;box-shadow:0 22px 50px rgba(0,0,0,.24);}
.hero:after {content:'INDIA';position:absolute;right:30px;bottom:-25px;font-family:Manrope,sans-serif;font-size:clamp(75px,12vw,150px);font-weight:800;letter-spacing:-8px;color:rgba(245,241,231,.045);pointer-events:none;}
.hero h1 {color:#F8F5EF !important;font-size:clamp(32px,4vw,52px);font-weight:800;letter-spacing:-1.8px;margin:0 0 13px;max-width:850px;}
.hero p {color:#D1D9E2 !important;font-size:16px;max-width:820px;margin:0;}
.section-title {color:#F0EEE8 !important;font-size:23px;font-weight:800;margin:34px 0 16px;letter-spacing:-.5px;}
.metric-card,.info-card {background:linear-gradient(145deg,#202A37,#19212C);border:1px solid var(--line2);border-radius:18px;box-shadow:0 8px 24px rgba(0,0,0,.16);}
.metric-card {padding:25px 24px;min-height:138px;}
.metric-label {color:#AEBAC8;font-size:11px;font-weight:800;letter-spacing:1px;text-transform:uppercase;}
.metric-value {color:#F3EFE5;font-size:clamp(25px,2.3vw,34px);font-weight:800;margin-top:14px;font-family:Manrope,sans-serif;letter-spacing:-.8px;}
.info-card {padding:25px;min-height:155px;margin-bottom:12px;}
.info-card h3 {color:#F0EEE8 !important;font-size:17px;font-weight:800;}
.info-card p {color:#AFBAC8 !important;font-size:14px;line-height:1.72;}
.status {display:inline-block;background:#29384A;border:1px solid #52647A;color:#E8D4AC;padding:7px 13px;border-radius:20px;font-size:11px;font-weight:800;letter-spacing:.4px;}
div[data-testid="stMetric"] {background:linear-gradient(145deg,#222D3B,#1A222E);padding:21px 22px;border:1px solid #3B485A;border-radius:17px;box-shadow:0 8px 22px rgba(0,0,0,.14);min-height:116px;}
div[data-testid="stMetricLabel"],div[data-testid="stMetricLabel"] * {color:#AEBAC8 !important;font-weight:650;}
div[data-testid="stMetricValue"],div[data-testid="stMetricValue"] * {color:#F3F0E8 !important;font-family:Manrope,sans-serif;font-size:1.65rem;}
div[data-testid="stMetricDelta"] {color:#9CC8C3 !important;}
[data-testid="stTabs"] [role="tab"] {color:#B8C3D0 !important;font-weight:700;padding:12px 16px;}
[data-testid="stTabs"] [aria-selected="true"] {color:#F3E7CC !important;border-bottom-color:var(--gold) !important;}
[data-testid="stDataFrame"],[data-testid="stTable"] {background:#1A222E;border:1px solid #364254;border-radius:15px;overflow:hidden;}
[data-testid="stDataFrame"] * {color:#DCE3EB;}
[data-testid="stAlert"] {background:#222E3D !important;border:1px solid #46566A !important;border-radius:14px;}
[data-testid="stAlert"] p,[data-testid="stAlert"] li,[data-testid="stAlert"] [data-testid="stMarkdownContainer"] {color:#DCE4EC !important;}
[data-testid="stExpander"] {background:#1B2430;border:1px solid #364254;border-radius:14px;}
[data-testid="stExpander"] summary,[data-testid="stExpander"] summary p {color:#E5EAF0 !important;font-weight:700;}
.stSelectbox label,.stMultiSelect label,.stTextInput label,.stTextArea label,.stNumberInput label,.stDateInput label,.stRadio label,.stCheckbox label,.stSlider label {color:#D2DAE4 !important;font-weight:700 !important;}
div[data-baseweb="select"]>div,div[data-baseweb="input"]>div,input,textarea {background:#202B39 !important;border-color:#46566A !important;color:#F0F2F4 !important;border-radius:10px !important;}
div[data-baseweb="select"] span,div[data-baseweb="popover"] *,ul[role="listbox"] *,input,textarea {color:#F0F2F4 !important;}
[data-baseweb="popover"],[data-baseweb="menu"] {background:#202B39 !important;border:1px solid #46566A !important;}
[data-baseweb="menu"] * {color:#F0F2F4 !important;}
.stButton button,.stDownloadButton button,.stLinkButton a {border-radius:11px !important;font-weight:750 !important;min-height:2.7rem;}
.stButton button[kind="primary"] {background:linear-gradient(110deg,#B88443,#D7A75E) !important;color:#171B22 !important;border:1px solid #E8C17D !important;}
.stButton button[kind="secondary"] {background:#2B394B !important;color:#EEF1F4 !important;border:1px solid #53647A !important;}
.stDownloadButton button {background:#2A3B50 !important;color:#F1F3F5 !important;border:1px solid #61748A !important;}
.stButton button:hover,.stDownloadButton button:hover {filter:brightness(1.13);border-color:#E6B96C !important;}
hr {border-color:#344052 !important;}
[data-testid="stVegaLiteChart"] {background:linear-gradient(145deg,#1D2633,#171D27);border:1px solid #3B485A;border-radius:17px;padding:13px;box-shadow:0 10px 28px rgba(0,0,0,.17);}
.donut-legend-heading {color:#9EADBE;font-size:10px;font-weight:800;letter-spacing:1.6px;margin:18px 0 12px;padding-bottom:10px;border-bottom:1px solid #344052;}
.donut-legend-grid {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 14px;width:100%;}
.donut-legend-item {display:grid;grid-template-columns:12px minmax(0,1fr) auto;align-items:center;column-gap:11px;min-height:58px;padding:12px 15px;background:#202A37;border:1px solid #39485B;border-radius:13px;box-sizing:border-box;width:100%;min-width:0;}
.donut-legend-dot {width:11px;height:11px;border-radius:50%;box-shadow:0 0 0 4px rgba(255,255,255,.045);}
.donut-legend-copy {display:flex;flex-direction:column;gap:3px;min-width:0;}
.donut-legend-name {color:#E3E8EE;font-size:13px;font-weight:650;line-height:1.3;overflow-wrap:anywhere;}
.donut-legend-count {color:#9EADBE;font-size:11px;font-weight:550;font-variant-numeric:tabular-nums;}
.donut-legend-value {color:#E6C58F;font-size:13px;font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap;}
.donut-after-space {height:12px;}
@media (max-width:700px) {.donut-legend-grid{grid-template-columns:1fr}.donut-legend-item{min-height:52px}}

[data-testid="stPlotlyChart"] {background:transparent;border:1px solid #3B485A;border-radius:17px;padding:10px;}
.footer {text-align:center;color:#8F9BAB;font-size:11px;padding:24px 8px;border-top:1px solid #303B4B;margin-top:42px;}
.platform-masthead {display:flex;align-items:center;gap:13px;padding:2px 0 17px;margin-bottom:15px;border-bottom:1px solid #344052;}
.masthead-mark {display:grid;place-items:center;width:39px;height:39px;border-radius:12px;background:linear-gradient(145deg,#D9AB65,#9D7443);color:#18202A;font:800 13px Manrope,sans-serif;letter-spacing:-.5px;box-shadow:0 5px 15px rgba(0,0,0,.22);}
.platform-masthead b {display:block;color:#F3F0E9;font:800 10px Manrope,sans-serif;letter-spacing:1px;}
.platform-masthead small {display:block;color:#AAB6C5;font-size:10px;margin-top:3px;}
@media (max-width:800px) {.block-container{padding:1rem .8rem 2rem}.hero{padding:28px 23px}.page-heading-panel{padding:23px}.metric-card{min-height:110px;padding:18px}}
</style>
""")


# ============================================================
# REUSABLE COMPONENTS
# ============================================================

def metric_card(label, value):
    render_html(f"""
    <div class="metric-card">
        <div class="metric-label">{label}</div>
        <div class="metric-value">{value}</div>
    </div>
    """)


def info_card(title, description):
    render_html(f"""
    <div class="info-card">
        <h3>{title}</h3>
        <p>{description}</p>
    </div>
    """)



def format_source_evidence(value):
    """Turn scraped HTML/Markdown table fragments into readable evidence."""
    import re

    text = str(value or "")
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"<img\b[^>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("\xa0", " ")

    # Crawl4AI sometimes flattens an entire HTML table into one pipe-delimited
    # paragraph. Recover the nutrient/condition rows from that representation.
    if "|" in text:
        tokens = [re.sub(r"\s+", " ", x).strip(" \t\r\n|") for x in text.split("|")]
        tokens = [
            x for x in tokens
            if x and not re.fullmatch(r"[-:\s]+", x)
            and x.lower() not in {"home", "menu", "search", "soil water"}
        ]

        nutrient_symbols = {
            "N": "Nitrogen", "P": "Phosphorus", "K": "Potassium",
            "S": "Sulphur", "Ca": "Calcium", "Mg": "Magnesium",
            "Zn": "Zinc", "Fe": "Iron", "Cu": "Copper",
            "Mn": "Manganese", "B": "Boron", "Mo": "Molybdenum",
            "Cl": "Chlorine", "Ni": "Nickel",
        }
        rows = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if token in nutrient_symbols and i + 1 < len(tokens):
                condition = tokens[i + 1]
                if len(condition) > 12 and condition.lower() not in {
                    "conditions inducing deficiency", "nutrient"
                }:
                    rows.append(f"**{nutrient_symbols[token]} ({token}):** {condition}")
                    i += 2
                    continue
            i += 1

        if rows:
            return "\n\n".join(rows)

        # Fallback: remove table syntax and navigation fragments, retaining text.
        cleaned = [
            x for x in tokens
            if not x.lower().startswith(("plant nutrition ::", "table 1."))
        ]
        return "\n\n".join(cleaned)

    lines = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip(" |")
        if not line or line.lower() in {"home", "menu", "search", "skip to main content"}:
            continue
        lines.append(line)
    return "\n\n".join(lines)


def page_heading(title, description, kicker="SOIL INTELLIGENCE INDIA"):
    render_html(f"""
    <section class="page-heading-panel">
      <div class="page-kicker">{kicker}</div>
      <h2>{title}</h2>
      <p>{description}</p>
    </section>
    """)


def render_donut(frame, category_col, value_col, title, height=340):
    """Render a balanced doughnut with a separate, responsive legend.

    The chart is deliberately moderate in size. The legend uses the full
    available width below it, so labels and values never collide or overflow.
    """
    import html

    if frame.empty or category_col not in frame.columns or value_col not in frame.columns:
        st.info("No summary values are available for this chart.")
        return

    chart_data = frame[[category_col, value_col]].copy()
    chart_data[category_col] = chart_data[category_col].fillna("Not specified").astype(str)
    chart_data[value_col] = pd.to_numeric(chart_data[value_col], errors="coerce")
    chart_data = chart_data.dropna(subset=[value_col])
    chart_data = chart_data[chart_data[value_col] > 0]
    if chart_data.empty:
        st.info("No positive summary values are available for this chart.")
        return

    donut_palette = [
        "#E7B96A", "#7FA6D8", "#D98B83", "#B39AD7", "#D6DCE4",
        "#C78FAE", "#83BFC0", "#D6A56F", "#91A6B8", "#E5C98F",
    ]
    categories = chart_data[category_col].drop_duplicates().tolist()
    color_map = {name: donut_palette[i % len(donut_palette)] for i, name in enumerate(categories)}
    total = float(chart_data[value_col].sum())

    st.markdown(f"### {title}")
    st.caption(f"{len(chart_data):,} categories · {total:,.0f} imported records represented")

    # Moderate canvas and ring dimensions: readable without dominating the page.
    chart = alt.Chart(chart_data).mark_arc(
        innerRadius=78,
        outerRadius=126,
        cornerRadius=4,
        padAngle=0.014,
        stroke="#171D27",
        strokeWidth=2,
    ).encode(
        theta=alt.Theta(field=value_col, type="quantitative", stack=True),
        color=alt.Color(
            field=category_col,
            type="nominal",
            scale=alt.Scale(domain=categories, range=[color_map[x] for x in categories]),
            legend=None,
        ),
        tooltip=[
            alt.Tooltip(category_col, title="Category"),
            alt.Tooltip(value_col, title="Records", format=","),
        ],
    ).properties(
        width=360,
        height=height,
        background="#171D27",
        padding={"left": 6, "right": 6, "top": 6, "bottom": 6},
    )
    st.altair_chart(chart, use_container_width=True)

    # One responsive legend block, not narrow Streamlit columns. Each entry
    # keeps its label, absolute count and share in separate visual positions.
    items = []
    for category in categories:
        count = float(chart_data.loc[chart_data[category_col] == category, value_col].sum())
        share = (count / total * 100) if total else 0
        safe_category = html.escape(category)
        items.append(
            "<div class='donut-legend-item'>"
            f"<span class='donut-legend-dot' style='background:{color_map[category]}'></span>"
            "<span class='donut-legend-copy'>"
            f"<span class='donut-legend-name'>{safe_category}</span>"
            f"<span class='donut-legend-count'>{count:,.0f} records</span>"
            "</span>"
            f"<span class='donut-legend-value'>{share:.1f}%</span>"
            "</div>"
        )
    legend_html = (
        "<div class='donut-legend-heading'>CLASSIFICATION CATEGORIES</div>"
        "<div class='donut-legend-grid'>" + "".join(items) + "</div>"
        "<div class='donut-after-space'></div>"
    )
    st.markdown(legend_html, unsafe_allow_html=True)


# ============================================================
# SIDEBAR
# ============================================================

render_html("""
<div class="platform-masthead">
  <span class="masthead-mark">SI</span>
  <span><b>SOIL INTELLIGENCE INDIA</b><small>National soil research observatory</small></span>
</div>
""")
st.sidebar.markdown("# 🌱 Soil Intelligence India")
st.sidebar.caption("A NATIONAL SOIL KNOWLEDGE PLATFORM")
st.sidebar.markdown("<div style='color:#9eb6a2;font-size:11px;line-height:1.5;margin-top:-4px;'>Explore evidence from national patterns to local soil intelligence.</div>", unsafe_allow_html=True)
st.sidebar.divider()

page = st.sidebar.radio(
    "EXPLORE THE PLATFORM",
    [
        "National Dashboard",
        "Nutrient Intelligence",
        "State Intelligence",
        "District Explorer",
        "Classification Deep Dive",
        "Soil Health Map",
        "Land-use Comparison",
        "Soil Solutions Assistant",
        "Map Library",
        "Government Source Intelligence",
        "Village-level Detail",
        "Evidence Search",
        "Soil Carbon Explorer",
        "Soil Parameters",
        "Agency Directory",
        "Research Explorer",
        "Data Sources",
        "Data Quality & Methodology",
        "About the Project"
    ]
)

st.sidebar.divider()

st.sidebar.markdown("### Platform status")

st.sidebar.markdown(
    '<span class="status">Development Version</span>',
    unsafe_allow_html=True
)

st.sidebar.caption(
    "Evidence, geography and research — brought together."
)
st.sidebar.markdown("---")
st.sidebar.caption("Explore national summaries, state and district analytics, village classifications, carbon resources, research institutions and data methodology in separate workspaces.")


# ============================================================
# NATIONAL SOIL INTELLIGENCE OBSERVATORY
# ============================================================

if page == "National Dashboard":
    summary_path = PUBLIC_SOIL_DIR / "summary.json"
    national_path = PUBLIC_SOIL_DIR / "national_nutrient_distribution.csv"
    state_path = PUBLIC_SOIL_DIR / "state_nutrient_distribution.csv"
    district_path = PUBLIC_SOIL_DIR / "district_nutrient_distribution.csv"

    summary = load_json(summary_path) or {}
    national = pd.read_csv(national_path) if national_path.exists() else pd.DataFrame()
    states = pd.read_csv(state_path) if state_path.exists() else pd.DataFrame()
    districts = pd.read_csv(district_path) if district_path.exists() else pd.DataFrame()

    render_html("""
    <div class="hero">
      <h1>India Soil Intelligence Observatory</h1>
      <p>See the national soil picture. Understand nutrient patterns. Identify geographic priorities.</p>
    </div>
    """)
    st.caption("A national analytical view of available soil classifications, research evidence, geographic coverage and soil-carbon resources.")

    geo = summary.get("geography", {}) if isinstance(summary, dict) else {}
    total_records = summary.get("classification_records", classification_meta.get("total", 0))
    states_n = geo.get("states_or_uts", 32)
    districts_n = geo.get("districts", 735)
    villages_n = geo.get("village_codes", 287325)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Classification records", f"{int(total_records):,}" if total_records else "—")
    k2.metric("States / UTs", f"{int(states_n):,}" if states_n else "—")
    k3.metric("Districts", f"{int(districts_n):,}" if districts_n else "—")
    k4.metric("Village codes", f"{int(villages_n):,}" if villages_n else "—")
    k5.metric("Research records", f"{len(knowledge_records):,}")

    st.warning("Classification data are source-provided and marked unverified. They are not independently verified laboratory measurements or official deficiency rates.")

    def _count_column(frame):
        for candidate in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count"):
            if candidate in frame.columns:
                return candidate
        return None

    count_col = _count_column(national)
    st.markdown("### National nutrient profile")
    if not national.empty and {"nutrient_name", "nutrient_level"}.issubset(national.columns) and count_col:
        nutrient_totals = national.groupby("nutrient_name", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
        level_totals = national.groupby("nutrient_level", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
        left, right = st.columns([1.15, 1])
        with left:
            st.markdown("**Overall analysis — imported classification records by nutrient**")
            st.caption("Each bar is the number of source classification records in the national aggregate, grouped by nutrient. It is not a count of unique farms or laboratory samples.")
            nutrient_chart = alt.Chart(nutrient_totals).mark_bar(cornerRadiusEnd=5).encode(
                x=alt.X(f"{count_col}:Q", title="Classification records"),
                y=alt.Y("nutrient_name:N", sort="-x", title=None),
                color=alt.Color("nutrient_name:N", legend=None, scale=alt.Scale(range=["#E7B96A", "#7FA6D8", "#D98B83", "#B39AD7", "#83BFC0", "#D6DCE4"])),
                tooltip=["nutrient_name", alt.Tooltip(f"{count_col}:Q", format=",")]
            ).properties(height=330)
            st.altair_chart(nutrient_chart, use_container_width=True)
        with right:
            render_donut(level_totals, "nutrient_level", count_col, "National classification mix")
    else:
        st.info("National nutrient summary files are not available in this deployment yet.")

    st.markdown("### Geographic distribution")
    state_count_col = _count_column(states)
    if not states.empty and "state_name" in states.columns and state_count_col:
        state_totals = states.groupby("state_name", as_index=False)[state_count_col].sum().sort_values(state_count_col, ascending=False).head(15)
        st.markdown("**Overall analysis — classification-record coverage by state / UT**")
        st.caption("This chart compares the number of imported records represented in each state aggregate. It does not rank soil quality or deficiency.")
        st.bar_chart(state_totals.set_index("state_name")[[state_count_col]], horizontal=True)
        st.caption("Top 15 states / UTs by imported classification-record volume; coverage only, not a soil-health ranking.")
    else:
        st.info("State-level aggregate data are not available.")

    st.markdown("### Evidence and data coverage")
    a, b, c = st.columns(3)
    a.metric("Registered sources", f"{len(source_records):,}")
    b.metric("Extracted research records", f"{len(knowledge_records):,}")
    b.metric("Parameter knowledge records", f"{len(parameter_knowledge_records):,}")
    c.metric("NRSC carbon grid", "Available locally" if SOIL_CARBON_CSV.exists() else "Source link / pending")
    st.caption("Administrative village directories, source classifications, research excerpts and modelled carbon grids are different evidence types. They are not combined into a single measured-soil indicator.")


# ============================================================
# GEOGRAPHIC INTELLIGENCE
# ============================================================

elif page == "Soil Health Map":
    page_heading(
        "Geographic Intelligence",
        "National-to-local summaries of the available classification dataset and administrative geography."
    )
    state_path = PUBLIC_SOIL_DIR / "state_nutrient_distribution.csv"
    district_path = PUBLIC_SOIL_DIR / "district_nutrient_distribution.csv"
    states = pd.read_csv(state_path) if state_path.exists() else pd.DataFrame()
    districts = pd.read_csv(district_path) if district_path.exists() else pd.DataFrame()

    def _geo_count_col(frame):
        for candidate in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count"):
            if candidate in frame.columns:
                return candidate
        return None

    sc = _geo_count_col(states)
    dc = _geo_count_col(districts)
    if not states.empty and sc and "state_name" in states.columns:
        st.markdown("### India-wide state coverage")
        state_totals = states.groupby("state_name", as_index=False)[sc].sum().sort_values(sc, ascending=False)
        st.bar_chart(state_totals.set_index("state_name")[[sc]], horizontal=True)
        st.caption("Bars show the volume of imported classification records by state / UT, not soil quality.")
        state_choice = st.selectbox("Drill down to a state", sorted(states["state_name"].dropna().astype(str).unique()), key="geo_state_drill")
        state_rows = states[states["state_name"].astype(str) == state_choice].copy()
        if "nutrient_name" in state_rows.columns:
            nutrient_choice = st.selectbox("Nutrient / parameter", ["All parameters"] + sorted(state_rows["nutrient_name"].dropna().astype(str).unique()), key="geo_nutrient_drill")
            if nutrient_choice != "All parameters":
                state_rows = state_rows[state_rows["nutrient_name"].astype(str) == nutrient_choice]
        if not districts.empty and dc and {"state_name", "district_name"}.issubset(districts.columns):
            district_rows = districts[districts["state_name"].astype(str) == state_choice].copy()
            if "nutrient_name" in state_rows.columns and "nutrient_name" in district_rows.columns:
                if nutrient_choice != "All parameters":
                    district_rows = district_rows[district_rows["nutrient_name"].astype(str) == nutrient_choice]
            district_totals = district_rows.groupby("district_name", as_index=False)[dc].sum().sort_values(dc, ascending=False)
            st.markdown(f"### District profile — {state_choice}")
            st.bar_chart(district_totals.set_index("district_name")[[dc]], horizontal=True)
            st.dataframe(district_totals, width="stretch", hide_index=True)
        with st.expander("View state-level nutrient breakdown"):
            st.dataframe(state_rows, width="stretch", hide_index=True)
    else:
        st.info("Published state and district aggregates are not available in this deployment.")

    if not lgd_df.empty:
        st.markdown("### Administrative directory coverage")
        g1, g2, g3 = st.columns(3)
        g1.metric("Unique village codes in loaded directory", f"{lgd_df['village_code'].nunique():,}")
        g2.metric("District names", f"{lgd_df['district_name'].replace('', pd.NA).nunique():,}")
        g3.metric("Sub-district names", f"{lgd_df['subdistrict_name'].replace('', pd.NA).nunique():,}")
        st.caption("LGD is an administrative directory, not soil measurement data or village-boundary geometry.")
    else:
        st.caption("The full LGD directory is not bundled with the public app; geographic classification summaries are shown above.")

# ========================================================
    # TELANGANA_SOIL_ATLAS_INTEGRATION_V1
    # TELANGANA SOIL ATLAS — KHAMMAM (SEPARATE DATA LAYER)
    # ========================================================
    st.divider()
    st.markdown("### Telangana Soil Atlas — Khammam")
    st.caption(
        "Polygon-level soil and land-characteristic mapping. "
        "This downloaded layer covers Khammam district only; it is not a Telangana-wide layer."
    )

    atlas_meta = load_telangana_atlas_options(str(TELANGANA_ATLAS_DB))
    if not atlas_meta.get("available"):
        st.warning("Khammam Soil Atlas database was not found or could not be read.")
        st.code(str(TELANGANA_ATLAS_DB))
    else:
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Atlas features", f"{atlas_meta['count']:,}")
        a2.metric("Districts in this layer", f"{len(atlas_meta['districts']):,}")
        a3.metric("Mandals", f"{len(atlas_meta['mandals']):,}")
        a4.metric("Village names", f"{len(atlas_meta['villages']):,}")

        st.info(
            "Coverage is Khammam district: five district–mandal combinations "
            "and 57 district–mandal–village name combinations in the validated download. "
            "Feature counts are not village counts or land-area totals."
        )

        f1, f2, f3, f4 = st.columns(4)
        with f1:
            atlas_district = st.selectbox(
                "Atlas district", ["All"] + atlas_meta["districts"],
                index=1 if "Khammam" in atlas_meta["districts"] else 0,
                key="atlas_district_v1"
            )
        with f2:
            atlas_mandal = st.selectbox(
                "Atlas mandal", ["All"] + atlas_meta["mandals"], key="atlas_mandal_v1"
            )
        with f3:
            atlas_village = st.selectbox(
                "Atlas village", ["All"] + atlas_meta["villages"], key="atlas_village_v1"
            )
        with f4:
            atlas_soil_type = st.selectbox(
                "Soil classification", ["All"] + atlas_meta["soil_types"],
                key="atlas_soil_type_v1"
            )

        map_nutrient_options = ["No nutrient overlay"] + (classification_meta.get("nutrients", []) if classification_meta.get("available") else [])
        map_nutrient = st.selectbox(
            "Colour polygons by nutrient classification",
            map_nutrient_options,
            help="When available, this joins village-name classifications to the Khammam atlas polygons. The joined labels are source classifications, not verified lab results.",
            key="atlas_nutrient_overlay_v2"
        )
        atlas_features, atlas_total = load_telangana_atlas_features(
            str(TELANGANA_ATLAS_DB), atlas_district, atlas_mandal,
            atlas_village, atlas_soil_type, limit=2500
        )
        village_status = {}
        if map_nutrient != "No nutrient overlay" and atlas_district not in ("All", ""):
            village_status = load_village_status_join(
                str(SOIL_MEASUREMENTS_DB), atlas_district, map_nutrient,
                atlas_mandal, "Telangana"
            )
        status_palette = {
            "sufficient": [83, 174, 145, 190], "high": [83, 174, 145, 190],
            "deficient": [220, 112, 112, 205], "low": [220, 112, 112, 205],
            "medium": [226, 185, 108, 195], "neutral": [126, 164, 211, 190],
            "acidic": [183, 160, 217, 190], "alkaline": [217, 141, 131, 190],
            "not available": [105, 119, 137, 100]
        }
        for feature in atlas_features:
            props = feature.get("properties", {})
            village_key = str(props.get("Village", "")).strip().lower()
            mandal_key = str(props.get("Mandal", "")).strip().lower()
            composite = village_status.get("by_village_mandal", {}).get((village_key, mandal_key))
            joined = composite or village_status.get("by_village", {}).get(village_key)
            if joined:
                props["Nutrient"] = map_nutrient
                props["Classification"] = joined["status"]
                props["Classification records"] = joined["records"]
                props["Classification breakdown"] = " | ".join(
                    f"{k}: {v:,}" for k, v in joined["levels"].items()
                )
                props["fill_color"] = status_palette.get(joined["status"].strip().lower(), [126, 164, 211, 175])
            else:
                props["Nutrient"] = map_nutrient if map_nutrient != "No nutrient overlay" else "Not selected"
                props["Classification"] = "No matching village record"
                props["Classification records"] = 0
                props["Classification breakdown"] = "No joined record"
                props["fill_color"] = status_palette["not available"]
        st.write(f"Matching features: **{atlas_total:,}**")
        if map_nutrient != "No nutrient overlay":
            matched = sum(1 for f in atlas_features if f["properties"].get("Classification records", 0) > 0)
            st.caption(f"{matched:,} of {len(atlas_features):,} displayed atlas polygons matched {map_nutrient} classifications in {atlas_district}. The join prioritises village + mandal and falls back to village within the selected district. These are source classifications, not lab-verified soil tests.")
            status_counts = pd.Series([f["properties"].get("Classification", "No matching village record") for f in atlas_features]).value_counts()
            metric_cols = st.columns(min(4, max(1, len(status_counts))))
            for idx, (label, count) in enumerate(status_counts.head(4).items()):
                metric_cols[idx].metric(str(label), f"{int(count):,} polygons")
        if atlas_total > 2500:
            st.caption("Map displays the first 2,500 matching polygons for performance. Narrow filters to inspect a smaller area.")

        if atlas_features:
            try:
                import pydeck as pdk
                geojson = {"type": "FeatureCollection", "features": atlas_features}
                layer = pdk.Layer(
                    "GeoJsonLayer", data=geojson, opacity=0.72,
                    stroked=True, filled=True, extruded=False,
                    get_fill_color="properties.fill_color",
                    get_line_color=[52, 67, 86, 220],
                    get_line_width=1, line_width_min_pixels=1,
                    pickable=True, auto_highlight=True
                )
                deck = pdk.Deck(
                    layers=[layer],
                    initial_view_state=pdk.ViewState(
                        latitude=17.15, longitude=80.35, zoom=9, pitch=0
                    ),
                    tooltip={
                        "html": (
                            "<b>{Village}</b><br/>Mandal: {Mandal}<br/>"
                            "District: {District}<br/>Soil type: {Soil_Type}<br/>"
                            "Land capability: {Land_capab}<br/>"
                            "Selected nutrient: {Nutrient}<br/>"
                            "Classification: {Classification}<br/>"
                            "Imported classification records: {Classification records}<br/>"
                            "Breakdown: {Classification breakdown}"
                        ),
                        "style": {"backgroundColor": "#173f2b", "color": "white"}
                    },
                    map_style=None
                )
                map_event = st.pydeck_chart(
                    deck, width="stretch", on_select="rerun",
                    selection_mode="single-object"
                )
                try:
                    selected_objects = map_event.selection.get("objects", {})
                    for layer_name, selected_rows in selected_objects.items():
                        if selected_rows:
                            selected_props = selected_rows[0].get("properties", selected_rows[0])
                            st.markdown("#### Selected map feature")
                            st.json({k: selected_props.get(k) for k in (
                                "Village", "Mandal", "District", "Soil_Type", "Soil_Descr",
                                "Land_capab", "Nutrient", "Classification",
                                "Classification records", "Classification breakdown"
                            ) if k in selected_props})
                except Exception:
                    pass
            except ImportError:
                st.warning("PyDeck is required for polygon rendering. Install with: py -m pip install pydeck")
            except Exception as exc:
                st.error(f"Polygon map could not be rendered: {exc}")

            if map_nutrient != "No nutrient overlay":
                st.markdown("**Map legend — selected nutrient classification**")
                st.markdown("<span style='color:#53AE91'>● Sufficient / High</span> &nbsp;&nbsp; <span style='color:#DC7070'>● Deficient / Low</span> &nbsp;&nbsp; <span style='color:#E2B96C'>● Medium</span> &nbsp;&nbsp; <span style='color:#697789'>● No matching record", unsafe_allow_html=True)
            st.caption("Pan and zoom the map, hover for a feature summary, or select a polygon to inspect its attributes. Nutrient labels are joined by village name and remain source-classification evidence, not verified lab measurements.")
            table_rows = [{
                "FID": f["properties"]["FID"],
                "District": f["properties"]["District"],
                "Mandal": f["properties"]["Mandal"],
                "Village": f["properties"]["Village"],
                "Soil_Type": f["properties"]["Soil_Type"],
                "Soil_Descr": f["properties"]["Soil_Descr"],
                "Land_capab": f["properties"]["Land_capab"],
                "ROCK_TYPE": f["properties"]["ROCK_TYPE"],
                "Area": f["properties"]["Area"],
                "Nutrient": f["properties"].get("Nutrient", "Not selected"),
                "Classification": f["properties"].get("Classification", "Not joined"),
                "Classification records": f["properties"].get("Classification records", 0),
                "Classification breakdown": f["properties"].get("Classification breakdown", "")
            } for f in atlas_features]
            atlas_df = pd.DataFrame(table_rows)
            st.markdown("#### Polygon records")
            st.dataframe(atlas_df, width="stretch", hide_index=True)
            st.download_button(
                "Download displayed atlas records (CSV)",
                data=atlas_df.to_csv(index=False).encode("utf-8-sig"),
                file_name="khammam_soil_atlas_filtered_features.csv",
                mime="text/csv", key="download_atlas_csv_v1"
            )
        else:
            st.warning("No polygon features matched the selected filters.")

        with st.expander("Dataset provenance and interpretation"):
            st.markdown(
                "- Source: Telangana Government ArcGIS Soil Atlas service.\n"
                "- Layer: `Khammam_Mudigonda_Chintakani_Bonakal`.\n"
                "- Downloaded features: 34,281; missing IDs: 0; failed batches: 0.\n"
                "- Geometry: ArcGIS polygon rings; coordinates verified against EPSG:4326 extent.\n"
                "- Coverage: Khammam district only.\n"
                "- Attributes describe soil type and land characteristics, not laboratory nutrient concentrations.\n"
                "- Feature counts are not area totals; do not interpret the `Area` field until its units and semantics are confirmed."
            )


# ============================================================
# SOIL INTELLIGENCE SEARCH
# ============================================================

elif page == "Nutrient Intelligence":
    page_heading(
        "Nutrient Intelligence",
        "Graphical summaries of source-provided nutrient classifications across India."
    )
    summary_path = PUBLIC_SOIL_DIR / "summary.json"
    national_path = PUBLIC_SOIL_DIR / "national_nutrient_distribution.csv"
    state_path = PUBLIC_SOIL_DIR / "state_nutrient_distribution.csv"
    district_path = PUBLIC_SOIL_DIR / "district_nutrient_distribution.csv"

    if not all(p.exists() for p in (summary_path, national_path, state_path, district_path)):
        st.warning("The published national nutrient summary package is incomplete.")
    else:
        summary = load_json(summary_path) or {}
        national = pd.read_csv(national_path)
        states = pd.read_csv(state_path)
        districts = pd.read_csv(district_path)

        def _count_column(frame):
            for candidate in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count"):
                if candidate in frame.columns:
                    return candidate
            return None

        count_col = _count_column(national)
        state_count_col = _count_column(states)
        district_count_col = _count_column(districts)

        st.warning("Interpretation: these are source-provided classifications marked unverified. Charts describe imported records only, not verified deficiency prevalence or laboratory results.")

        g = summary.get("geography", {})
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Classification records", f"{summary.get('classification_records', 0):,}")
        c2.metric("States / UTs", f"{g.get('states_or_uts', 0):,}")
        c3.metric("Districts", f"{g.get('districts', 0):,}")
        c4.metric("Village codes", f"{g.get('village_codes', 0):,}")

        nutrients = sorted(national["nutrient_name"].dropna().astype(str).unique()) if "nutrient_name" in national else []
        chosen_nutrient = st.selectbox("Focus nutrient / parameter", ["All nutrients"] + nutrients, key="nutrient_graph_focus")
        nview = national.copy()
        if chosen_nutrient != "All nutrients" and "nutrient_name" in nview:
            nview = nview[nview["nutrient_name"].astype(str) == chosen_nutrient]

        st.markdown("### 1. National classification pattern")
        if count_col and {"nutrient_name", "nutrient_level"}.issubset(nview.columns):
            mix = nview.groupby("nutrient_level", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
            by_nutrient = nview.groupby("nutrient_name", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
            chart_left, chart_right = st.columns([1, 1.25])
            with chart_left:
                render_donut(mix, "nutrient_level", count_col, "Classification mix")
            with chart_right:
                nutrient_chart = alt.Chart(by_nutrient).mark_bar(cornerRadiusEnd=5).encode(
                    x=alt.X(f"{count_col}:Q", title="Classification records"),
                    y=alt.Y("nutrient_name:N", sort="-x", title=None),
                    color=alt.Color("nutrient_name:N", legend=None, scale=alt.Scale(range=["#E7B96A", "#7FA6D8", "#D98B83", "#B39AD7", "#83BFC0", "#D6DCE4"])),
                    tooltip=["nutrient_name", alt.Tooltip(f"{count_col}:Q", format=",")]
                ).properties(height=330, title="Records by nutrient / parameter")
                st.altair_chart(nutrient_chart, use_container_width=True)
        else:
            st.dataframe(nview, width="stretch", hide_index=True)

        st.markdown("### Continue into geographic analysis")
        st.info(
            "State comparisons and district-level exploration have dedicated workspaces in the sidebar. "
            "Use **State Intelligence** for state-by-state coverage and **District Explorer** "
            "for district-level drill-down. This page stays focused on the national nutrient profile."
        )

        with st.expander("View underlying summary tables and download data"):
            st.dataframe(national, width="stretch", hide_index=True)
            st.download_button("Download national summary CSV", national.to_csv(index=False).encode("utf-8"), "national_nutrient_distribution.csv", "text/csv")
            st.download_button("Download state summary CSV", states.to_csv(index=False).encode("utf-8"), "state_nutrient_distribution.csv", "text/csv")
            st.download_button("Download district summary CSV", districts.to_csv(index=False).encode("utf-8"), "district_nutrient_distribution.csv", "text/csv")


elif page == "State Intelligence":
    page_heading("State Intelligence", "Explore the geographic footprint and classification profile of each state and Union Territory.", "GEOGRAPHIC ANALYTICS / STATE VIEW")
    state_path = PUBLIC_SOIL_DIR / "state_nutrient_distribution.csv"
    if not state_path.exists():
        st.warning("State-level summary data are not present in this deployment.")
    else:
        states = pd.read_csv(state_path)
        count_col = next((c for c in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count") if c in states.columns), None)
        if not count_col or "state_name" not in states.columns:
            st.error("The state summary does not contain the expected state and record-count fields.")
        else:
            states[count_col] = pd.to_numeric(states[count_col], errors="coerce").fillna(0)
            totals = states.groupby("state_name", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
            total_records = int(totals[count_col].sum())
            a,b,c = st.columns(3)
            a.metric("States / UTs represented", f"{totals['state_name'].nunique():,}")
            b.metric("Imported classification records", f"{total_records:,}")
            c.metric("Highest record coverage", str(totals.iloc[0]['state_name']) if not totals.empty else "—")
            st.markdown("### National state coverage")
            state_chart = alt.Chart(totals.head(20)).mark_bar(cornerRadiusEnd=5).encode(
                x=alt.X(f"{count_col}:Q", title="Imported classification records"),
                y=alt.Y("state_name:N", sort="-x", title=None),
                color=alt.Color(f"{count_col}:Q", scale=alt.Scale(range=["#E7B96A", "#7FA6D8", "#D98B83", "#B39AD7", "#83BFC0", "#D6DCE4"]), legend=None),
                tooltip=["state_name", alt.Tooltip(f"{count_col}:Q", format=",")]
            ).properties(height=max(360, min(620, len(totals.head(20))*25)), title="Top 20 states / UTs by record coverage")
            st.altair_chart(state_chart, use_container_width=True)
            st.caption("Coverage volume is not a soil-health score. Higher record counts may reflect data availability or source collection intensity.")
            st.markdown("### State-level classification composition")
            selected = st.selectbox("Select a state / UT", totals["state_name"].tolist(), key="state_intel_choice")
            detail = states[states["state_name"].astype(str) == selected].copy()
            if "nutrient_name" in detail:
                nutrient_options = sorted(detail["nutrient_name"].dropna().astype(str).unique())
                nutrient = st.selectbox("Parameter", ["All parameters"] + nutrient_options, key="state_intel_parameter")
                if nutrient != "All parameters": detail = detail[detail["nutrient_name"].astype(str) == nutrient]
            if "nutrient_level" in detail:
                level_mix = detail.groupby("nutrient_level", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
                left,right = st.columns([1,1.25])
                with left: render_donut(level_mix, "nutrient_level", count_col, f"{selected}: classification mix")
                with right:
                    st.dataframe(level_mix, width="stretch", hide_index=True)
            st.markdown("### State summary records")
            st.dataframe(detail, width="stretch", hide_index=True)
            st.download_button("Download selected state summary", detail.to_csv(index=False).encode("utf-8-sig"), "state_intelligence_summary.csv", "text/csv")


elif page == "District Explorer":
    page_heading("District Explorer", "Move from state-level coverage to district-level classification patterns and inspect the available source summaries.", "GEOGRAPHIC ANALYTICS / DISTRICT VIEW")
    district_path = PUBLIC_SOIL_DIR / "district_nutrient_distribution.csv"
    if not district_path.exists():
        st.warning("District-level summary data are not present in this deployment.")
    else:
        districts = pd.read_csv(district_path)
        count_col = next((c for c in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count") if c in districts.columns), None)
        required = {"state_name", "district_name"}
        if not required.issubset(districts.columns) or not count_col:
            st.error("The district summary is missing required state, district or record-count fields.")
        else:
            districts[count_col] = pd.to_numeric(districts[count_col], errors="coerce").fillna(0)
            states = sorted(districts["state_name"].dropna().astype(str).unique())
            state = st.selectbox("State / Union Territory", states, key="district_explorer_state")
            view = districts[districts["state_name"].astype(str) == state].copy()
            if "nutrient_name" in view:
                nutrients = sorted(view["nutrient_name"].dropna().astype(str).unique())
                nutrient = st.selectbox("Nutrient / parameter", ["All parameters"] + nutrients, key="district_explorer_nutrient")
                if nutrient != "All parameters": view = view[view["nutrient_name"].astype(str) == nutrient]
            totals = view.groupby("district_name", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
            a,b,c = st.columns(3)
            a.metric("Districts in selected state", f"{totals['district_name'].nunique():,}")
            b.metric("Classification records", f"{int(totals[count_col].sum()):,}")
            c.metric("District with most records", str(totals.iloc[0]["district_name"]) if not totals.empty else "—")
            st.markdown(f"### District coverage — {state}")
            chart = alt.Chart(totals.head(25)).mark_bar(cornerRadiusEnd=5).encode(
                x=alt.X(f"{count_col}:Q", title="Imported classification records"),
                y=alt.Y("district_name:N", sort="-x", title=None),
                color=alt.Color(f"{count_col}:Q", scale=alt.Scale(range=["#7FA6D8", "#D98B83", "#B39AD7", "#E7B96A", "#83BFC0", "#D6DCE4"]), legend=None),
                tooltip=["district_name", alt.Tooltip(f"{count_col}:Q", format=",")]
            ).properties(height=max(350, min(650, len(totals.head(25))*24)))
            st.altair_chart(chart, use_container_width=True)
            st.caption("District record volumes indicate the distribution of imported records, not relative soil condition or verified deficiency prevalence.")
            if "nutrient_level" in view:
                st.markdown("### Classification mix across selected state's districts")
                mix = view.groupby("nutrient_level", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
                left,right = st.columns([1,1.2])
                with left: render_donut(mix, "nutrient_level", count_col, "Classification composition")
                with right: st.dataframe(mix, width="stretch", hide_index=True)
            with st.expander("View complete district summary table"):
                st.dataframe(view, width="stretch", hide_index=True)
                st.download_button("Download district summary", view.to_csv(index=False).encode("utf-8-sig"), "district_explorer_summary.csv", "text/csv")


elif page == "Classification Deep Dive":
    page_heading("Classification Deep Dive", "Inspect the national source classification dataset by parameter and classification label, with transparent record-level proportions.", "NUTRIENT ANALYTICS / CLASSIFICATION DETAIL")
    national_path = PUBLIC_SOIL_DIR / "national_nutrient_distribution.csv"
    if not national_path.exists():
        st.warning("National classification summary is not available in this deployment.")
    else:
        national = pd.read_csv(national_path)
        count_col = next((c for c in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count") if c in national.columns), None)
        if not count_col or not {"nutrient_name", "nutrient_level"}.issubset(national.columns):
            st.error("The national summary does not contain nutrient, classification and record-count fields.")
        else:
            national[count_col] = pd.to_numeric(national[count_col], errors="coerce").fillna(0)
            nutrients = sorted(national["nutrient_name"].dropna().astype(str).unique())
            selected = st.selectbox("Choose nutrient / parameter", nutrients, key="deep_dive_nutrient")
            view = national[national["nutrient_name"].astype(str) == selected].copy()
            totals = view.groupby("nutrient_level", as_index=False)[count_col].sum().sort_values(count_col, ascending=False)
            total = int(totals[count_col].sum())
            totals["share_of_selected_parameter_records"] = totals[count_col] / total if total else 0
            a,b,c = st.columns(3)
            a.metric("Parameter", selected)
            b.metric("Classification records", f"{total:,}")
            c.metric("Classification labels", f"{len(totals):,}")
            left,right = st.columns([1,1.2])
            with left: render_donut(totals, "nutrient_level", count_col, f"{selected}: record composition")
            with right:
                display = totals.copy()
                display["Share of records"] = display["share_of_selected_parameter_records"].map(lambda x: f"{x:.1%}")
                st.dataframe(display[["nutrient_level", count_col, "Share of records"]], width="stretch", hide_index=True)
            st.caption("Percentages are proportions of imported records for this parameter only. They are not percentages of farms, fields, samples, or verified deficient soils.")
            st.markdown("### Interpretation notes")
            st.info("Classification labels retain the source's terminology (for example, Low / Medium / High, Deficient / Sufficient, or Acidic / Neutral / Alkaline). The underlying value semantics remain unverified; no concentration or unit is inferred here.")
            st.markdown("### Underlying national records")
            st.dataframe(view, width="stretch", hide_index=True)
            st.download_button("Download parameter classification summary", view.to_csv(index=False).encode("utf-8-sig"), f"{selected.lower().replace(' ','_')}_classification_summary.csv", "text/csv")


elif page == "Evidence Search":

    page_heading(
        "National Soil Intelligence Search",
        "Search collected soil measurements, modelled datasets and source-backed research across India."
    )

    st.info(
        "Search results are limited to information already collected into the platform. "
        "A search does not automatically claim that every Indian location has measurements."
    )

    # Read the structured measurement database if it has been initialized.
    measurement_df = pd.DataFrame()
    if SOIL_MEASUREMENTS_DB.exists():
        try:
            with sqlite3.connect(str(SOIL_MEASUREMENTS_DB)) as conn:
                tables = pd.read_sql_query(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='soil_measurements'",
                    conn
                )
                if not tables.empty:
                    measurement_df = pd.read_sql_query(
                        "SELECT * FROM soil_measurements", conn
                    )
        except Exception as exc:
            st.warning(f"Measurement database could not be read: {exc}")

    # Build filters from the actual national LGD directory.
    states = []
    districts = []
    villages = []
    if not lgd_df.empty:
        if "state_name" in lgd_df.columns:
            states = sorted(x for x in lgd_df["state_name"].dropna().astype(str).unique() if x.strip())
        if "district_name" in lgd_df.columns:
            districts = sorted(x for x in lgd_df["district_name"].dropna().astype(str).unique() if x.strip())
        if "village_name" in lgd_df.columns:
            villages = sorted(x for x in lgd_df["village_name"].dropna().astype(str).unique() if x.strip())

    p1, p2, p3 = st.columns(3)
    with p1:
        selected_state = st.selectbox("State / Union Territory", ["All India"] + states, key="sis_state")
    with p2:
        selected_district = st.selectbox("District", ["All districts"] + districts, key="sis_district")
    with p3:
        village_query = st.text_input("Village name or LGD code", placeholder="Optional village / code", key="sis_village")

    p4, p5, p6 = st.columns(3)
    with p4:
        parameter_options = [
            "All parameters", "Nitrogen (N)", "Phosphorus (P)", "Potassium (K)",
            "Sulphur (S)", "Zinc (Zn)", "Iron (Fe)", "Copper (Cu)",
            "Manganese (Mn)", "Boron (B)", "Soil pH",
            "Electrical Conductivity (EC)", "Organic Carbon",
            "Organic Soil Carbon", "Inorganic Soil Carbon",
            "Soil Texture", "Bulk Density", "Microbial Biomass"
        ]
        selected_parameter = st.selectbox("Soil parameter", parameter_options, key="sis_parameter")
    with p5:
        data_kind = st.selectbox(
            "Evidence type",
            ["All available", "Soil nutrient classifications", "Measured values", "Modelled / gridded data", "Research evidence"],
            key="sis_kind"
        )
    with p6:
        year_filter = st.selectbox(
            "Collection / survey year",
            ["Any available year", "2025–2026", "2023–2025", "2020–2023", "Before 2020"],
            key="sis_year"
        )

    st.caption(
        "Location filters use the national LGD administrative directory. "
        "Village names are not proof that a soil measurement exists at that village."
    )

    if st.button("Search national soil database", type="primary", width="stretch"):
        st.session_state["sis_submitted"] = True

    if st.session_state.get("sis_submitted", False):
        st.markdown("### Search results")

        # 1) Source-provided nutrient classifications (not raw concentrations).
        show_classifications = data_kind in ("All available", "Soil nutrient classifications")
        if show_classifications:
            st.markdown("#### Soil nutrient classification dataset")
            if not classification_meta.get("available"):
                st.info("The soil_nutrient_classification table is not available in the connected database.")
            else:
                nutrient_lookup = {
                    "Nitrogen (N)": "Nitrogen",
                    "Phosphorus (P)": "Phosphorus",
                    "Potassium (K)": "Potassium",
                    "Sulphur (S)": "Sulphur",
                    "Zinc (Zn)": "Zinc",
                    "Iron (Fe)": "Iron",
                    "Copper (Cu)": "Copper",
                    "Manganese (Mn)": "Manganese",
                    "Boron (B)": "Boron",
                    "Soil pH": "Soil Ph",
                    "Electrical Conductivity (EC)": "Electrical Conductivity",
                    "Organic Carbon": "Organic Carbon",
                    "Organic Soil Carbon": "Organic Carbon",
                }
                classification_nutrient = nutrient_lookup.get(
                    selected_parameter, selected_parameter
                )
                if selected_parameter in ("All parameters", "Inorganic Soil Carbon",
                                          "Soil Texture", "Bulk Density", "Microbial Biomass"):
                    classification_nutrient = "All parameters"

                c1, c2 = st.columns(2)
                with c1:
                    classification_year = st.selectbox(
                        "Classification observation year",
                        ["All available years"] + classification_meta["years"],
                        key="sis_classification_year"
                    )
                with c2:
                    classification_level = st.selectbox(
                        "Nutrient classification",
                        [
                            "All classifications", "Deficient", "Sufficient",
                            "Low", "Medium", "High", "Acidic", "Neutral",
                            "Alkaline", "Saline", "Non Saline"
                        ],
                        key="sis_classification_level"
                    )

                result = search_classification_records(
                    str(SOIL_MEASUREMENTS_DB),
                    selected_state,
                    selected_district,
                    village_query,
                    classification_nutrient,
                    classification_year,
                    classification_level,
                    500
                )

                a, b, c = st.columns(3)
                a.metric("Matching classification records", f"{result['total']:,}")
                b.metric("Villages represented", f"{result['villages']:,}")
                c.metric("Rows displayed", f"{len(result['records']):,}")

                if not result["levels"].empty:
                    st.markdown("**Classification breakdown**")
                    st.dataframe(result["levels"], width="stretch", hide_index=True)

                if result["records"].empty:
                    st.info("No classification records match these filters.")
                else:
                    st.dataframe(
                        result["records"],
                        width="stretch",
                        hide_index=True
                    )
                    st.download_button(
                        "Download matching classification rows (first 500)",
                        result["records"].to_csv(index=False).encode("utf-8"),
                        "soil_nutrient_classification_results.csv",
                        "text/csv",
                        key="download_classification_results"
                    )

                st.warning(
                    "These are source-provided nutrient classifications (for example, "
                    "Deficient / Sufficient or Low / Medium / High). The source's numeric "
                    "'value' meaning and units are not yet verified. It is not displayed as "
                    "a nutrient concentration, fertilizer quantity, or calculated surplus/deficit."
                )
                st.caption(
                    "The table contains 10.85 million source records. Queries run directly "
                    "against SQLite; the dashboard does not load the entire table into memory. "
                    "Only the first 500 matching rows are displayed or downloadable here."
                )

        # 2) Actual sample / laboratory measurements
        show_measurements = data_kind in ("All available", "Measured values")
        if show_measurements:
            st.markdown("#### Actual measured soil values")
            if measurement_df.empty:
                st.info(
                    "No sample-level measurement records have been imported yet. "
                    "The national measurement database is ready to receive source-backed records."
                )
            else:
                result = measurement_df.copy()
                for col, selected in [
                    ("state_name", selected_state),
                    ("district_name", selected_district),
                ]:
                    if selected not in ("All India", "All districts") and col in result.columns:
                        result = result[result[col].astype(str).str.casefold() == selected.casefold()]
                if village_query.strip():
                    q = village_query.strip().casefold()
                    search_cols = [c for c in ["village_name", "village_code", "sample_id"] if c in result.columns]
                    if search_cols:
                        mask = result[search_cols].astype(str).apply(
                            lambda col: col.str.casefold().str.contains(q, regex=False)
                        ).any(axis=1)
                        result = result[mask]
                if selected_parameter != "All parameters" and "parameter" in result.columns:
                    aliases = {
                        "Organic Carbon": ["organic carbon", "soc"],
                        "Organic Soil Carbon": ["organic carbon"],
                        "Inorganic Soil Carbon": ["inorganic carbon"],
                    }
                    names = aliases.get(selected_parameter, [selected_parameter])
                    result = result[result["parameter"].astype(str).str.casefold().apply(
                        lambda v: any(name.casefold() in v for name in names)
                    )]
                if year_filter != "Any available year" and "sample_date" in result.columns:
                    years = pd.to_datetime(result["sample_date"], errors="coerce").dt.year
                    if year_filter == "2025–2026":
                        result = result[years.between(2025, 2026)]
                    elif year_filter == "2023–2025":
                        result = result[years.between(2023, 2025)]
                    elif year_filter == "2020–2023":
                        result = result[years.between(2020, 2023)]
                    else:
                        result = result[years < 2020]
                st.metric("Matching measured records", f"{len(result):,}")
                if not result.empty:
                    st.dataframe(result, width="stretch", hide_index=True)
                    st.download_button(
                        "Download measured results CSV",
                        result.to_csv(index=False).encode("utf-8"),
                        "soil_measurement_search_results.csv",
                        "text/csv"
                    )

        # 2) Modelled NRSC carbon grid; do not falsely assign it to village boundaries.
        show_modelled = data_kind in ("All available", "Modelled / gridded data")
        carbon_selected = selected_parameter in (
            "All parameters", "Organic Carbon", "Organic Soil Carbon", "Inorganic Soil Carbon"
        )
        if show_modelled and carbon_selected and SOIL_CARBON_CSV.exists():
            st.markdown("#### Modelled NRSC soil-carbon grid")
            try:
                carbon = load_soil_carbon_csv(str(SOIL_CARBON_CSV))
                col = (
                    "inorganic_carbon_raw"
                    if selected_parameter == "Inorganic Soil Carbon"
                    else "organic_carbon_raw"
                )
                if selected_state != "All India" or selected_district != "All districts" or village_query.strip():
                    st.warning(
                        "The available NRSC grid is national and has not yet been spatially joined "
                        "to official state/district/village boundaries. Location-specific filtering is not applied."
                    )
                if col in carbon.columns:
                    vals = pd.to_numeric(carbon[col], errors="coerce").dropna()
                    a, b, c = st.columns(3)
                    a.metric("Valid 5 km grid cells", f"{len(vals):,}")
                    b.metric("Minimum raw value", f"{vals.min():.4f}")
                    c.metric("Maximum raw value", f"{vals.max():.4f}")
                    st.caption(
                        "NRSC 2016 modelled dataset; reference period 2008–2012; "
                        "5 km × 5 km resolution. Values are raw source values because unit/scaling clarification is pending."
                    )
            except Exception as exc:
                st.warning(f"NRSC grid could not be searched: {exc}")

        # 3) Research excerpts
        show_research = data_kind in ("All available", "Research evidence")
        if show_research:
            st.markdown("#### Research evidence and source excerpts")
            research = pd.DataFrame(parameter_knowledge_records)
            if research.empty:
                st.info("No nutrient research evidence has been collected yet.")
            else:
                if selected_parameter != "All parameters":
                    parameter_aliases = {
                        "Organic Carbon": ["organic carbon"],
                        "Organic Soil Carbon": ["organic carbon"],
                        "Inorganic Soil Carbon": ["inorganic carbon"],
                    }
                    names = parameter_aliases.get(selected_parameter, [selected_parameter])
                    if "parameter" in research.columns:
                        research = research[research["parameter"].astype(str).str.casefold().apply(
                            lambda v: any(name.casefold() in v for name in names)
                        )]
                if selected_state != "All India" or selected_district != "All districts" or village_query.strip():
                    st.caption(
                        "Research excerpts are shown as national evidence unless their source record explicitly carries matching location fields."
                    )
                    if selected_state != "All India" and "state_name" in research.columns:
                        research = research[research["state_name"].astype(str).str.casefold() == selected_state.casefold()]
                    if selected_district != "All districts" and "district_name" in research.columns:
                        research = research[research["district_name"].astype(str).str.casefold() == selected_district.casefold()]
                if year_filter != "Any available year" and "publication_date" in research.columns:
                    dates = pd.to_datetime(research["publication_date"], errors="coerce")
                    if year_filter == "2025–2026":
                        research = research[dates.dt.year.between(2025, 2026)]
                    elif year_filter == "2023–2025":
                        research = research[dates.dt.year.between(2023, 2025)]
                    elif year_filter == "2020–2023":
                        research = research[dates.dt.year.between(2020, 2023)]
                    else:
                        research = research[dates.dt.year < 2020]
                st.metric("Matching research excerpts", f"{len(research):,}")
                if not research.empty:
                    for _, record in research.iterrows():
                        heading = str(record.get("parameter") or "Research evidence")
                        source = str(record.get("source_name") or "Source not specified")
                        with st.expander(f"{heading} — {source}"):
                            quote = record.get("evidence_quote")
                            if pd.notna(quote) and str(quote).strip():
                                st.markdown(format_source_evidence(quote))
                            url = record.get("source_url")
                            if pd.notna(url) and str(url).startswith(("http://", "https://")):
                                st.markdown(f"[Open original source]({url})")
                            st.caption(f"Review status: {record.get('review_status', 'not specified')}")

    st.divider()
    st.markdown("### Data availability")
    st.write(
        "The search combines the national administrative directory, source-provided nutrient "
        "classifications, collected research evidence, any separately imported sample-level "
        "measurements, and the NRSC modelled carbon grid. These evidence types are kept distinct. "
        "Missing values remain missing; the search never invents them."
    )


# ============================================================
# OFFICIAL MAP LIBRARY & SCRAPED MAP CATALOGUE
# ============================================================

elif page == "Map Library":
    page_heading(
        "India Soil Atlas",
        "An interactive map workspace built inside Soil Intelligence India. Explore the national classification footprint and available local soil polygons without relying on third-party iframe embeds.",
        "GEOSPATIAL INTELLIGENCE / LIVE MAP"
    )

    # A Leaflet map is rendered by this application, not by embedding another
    # agency's web page. OSM/Carto basemaps provide cartography; project datasets
    # provide the overlays. State markers are record-coverage indicators only.
    if folium is None or st_folium is None:
        st.error("Map dependencies are missing. Install folium and streamlit-folium from requirements.txt.")
    else:
        st.markdown("### Explore the map")
        map_tab, data_tab, sources_tab = st.tabs(
            ["Interactive map", "Map data & coverage", "Official map sources"]
        )

        # Read compact published summaries. Never load the 10.8m-row SQLite
        # classification table into the map renderer.
        state_csv = PUBLIC_SOIL_DIR / "state_nutrient_distribution.csv"
        state_df = pd.read_csv(state_csv) if state_csv.exists() else pd.DataFrame()
        count_col = next((c for c in ("records", "record_count", "classification_records", "classification_record_count", "total_records", "count") if c in state_df.columns), None)

        # Approximate state centroids are used solely to place record-coverage
        # markers. They do not represent soil measurements or boundaries.
        state_centres = {
            "Andhra Pradesh": (15.9129, 79.7400), "Arunachal Pradesh": (28.2180, 94.7278),
            "Assam": (26.2006, 92.9376), "Bihar": (25.0961, 85.3131),
            "Chhattisgarh": (21.2787, 81.8661), "Goa": (15.2993, 74.1240),
            "Gujarat": (22.2587, 71.1924), "Haryana": (29.0588, 76.0856),
            "Himachal Pradesh": (31.1048, 77.1734), "Jharkhand": (23.6102, 85.2799),
            "Karnataka": (15.3173, 75.7139), "Kerala": (10.8505, 76.2711),
            "Madhya Pradesh": (22.9734, 78.6569), "Maharashtra": (19.7515, 75.7139),
            "Manipur": (24.6637, 93.9063), "Meghalaya": (25.4670, 91.3662),
            "Mizoram": (23.1645, 92.9376), "Nagaland": (26.1584, 94.5624),
            "Odisha": (20.9517, 85.0985), "Punjab": (31.1471, 75.3412),
            "Rajasthan": (27.0238, 74.2179), "Sikkim": (27.5330, 88.5122),
            "Tamil Nadu": (11.1271, 78.6569), "Telangana": (18.1124, 79.0193),
            "Tripura": (23.9408, 91.9882), "Uttar Pradesh": (26.8467, 80.9462),
            "Uttarakhand": (30.0668, 79.0193), "West Bengal": (22.9868, 87.8550),
            "Delhi": (28.6139, 77.2090), "Jammu And Kashmir": (33.7782, 76.5762),
            "Ladakh": (34.1526, 77.5771), "Puducherry": (11.9416, 79.8083),
            "Andaman And Nicobar Islands": (11.7401, 92.6586)
        }

        with map_tab:
            m1, m2, m3 = st.columns([1.1, 1.1, 1.2])
            with m1:
                basemap_choice = st.selectbox(
                    "Basemap style",
                    ["OpenStreetMap", "CartoDB Positron", "CartoDB dark_matter"],
                    key="soil_map_basemap"
                )
            with m2:
                show_state_coverage = st.checkbox("Show state record coverage", True, key="soil_map_states")
            with m3:
                show_khammam = st.checkbox("Show available Khammam soil polygons", True, key="soil_map_khammam")

            tiles = {
                "OpenStreetMap": "OpenStreetMap",
                "CartoDB Positron": "CartoDB positron",
                "CartoDB dark_matter": "CartoDB dark_matter"
            }
            fmap = folium.Map(
                location=[22.8, 79.0],
                zoom_start=5,
                tiles=tiles[basemap_choice],
                control_scale=True,
                prefer_canvas=True
            )
            # Fix tuple literal after source generation
            if show_state_coverage and not state_df.empty and count_col and "state_name" in state_df.columns:
                coverage = state_df.groupby("state_name", as_index=False)[count_col].sum()
                maximum = max(pd.to_numeric(coverage[count_col], errors="coerce").fillna(0).max(), 1)
                state_layer = folium.FeatureGroup(name="Classification record coverage (state marker)", show=True)
                for _, row in coverage.iterrows():
                    name = str(row["state_name"])
                    if name not in state_centres:
                        continue
                    value = float(pd.to_numeric(pd.Series([row[count_col]]), errors="coerce").fillna(0).iloc[0])
                    radius = 5 + 15 * math.sqrt(value / maximum)
                    folium.CircleMarker(
                        location=state_centres[name],
                        radius=radius,
                        color="#E7B96A",
                        weight=1.5,
                        fill=True,
                        fill_color="#D98B83",
                        fill_opacity=0.72,
                        tooltip=f"{name}: {value:,.0f} imported classification records",
                        popup=folium.Popup(
                            f"<b>{name}</b><br>{value:,.0f} imported classification records<br><small>Coverage marker only; not a soil-health score.</small>",
                            max_width=280
                        )
                    ).add_to(state_layer)
                state_layer.add_to(fmap)

            if show_khammam:
                try:
                    atlas_features, atlas_total = load_telangana_atlas_features(
                        str(TELANGANA_ATLAS_DB), "All", "All", "All", "All", limit=1800
                    )
                    if atlas_features:
                        polygon_layer = folium.FeatureGroup(name="Khammam soil atlas polygons", show=True)
                        folium.GeoJson(
                            {"type": "FeatureCollection", "features": atlas_features},
                            name="Khammam soil atlas",
                            style_function=lambda feature: {
                                "fillColor": "#7FA6D8", "color": "#E7B96A",
                                "weight": 0.7, "fillOpacity": 0.35
                            },
                            tooltip=folium.GeoJsonTooltip(
                                fields=["Village", "Mandal", "District", "Soil_Type"],
                                aliases=["Village", "Mandal", "District", "Soil type"], sticky=True
                            )
                        ).add_to(polygon_layer)
                        polygon_layer.add_to(fmap)
                        st.caption(f"Khammam local atlas: {atlas_total:,} source features; map renders up to 1,800 polygons for responsiveness.")
                    else:
                        st.caption("Khammam polygon database is not bundled or not available in this deployment. The national basemap and state coverage markers remain available.")
                except Exception as exc:
                    st.caption(f"Khammam polygon overlay unavailable; base map remains available ({type(exc).__name__}).")

            folium.LayerControl(collapsed=False).add_to(fmap)
            st_folium(
                fmap,
                height=690,
                use_container_width=True,
                returned_objects=[],
                key="soil_intelligence_leaflet_map"
            )
            st.caption(
                "The map is rendered inside this application using Leaflet. Basemap tiles are served by the selected tile provider. "
                "State circles represent imported classification-record coverage, not measured soil quality. "
                "The only local soil polygon overlay currently validated in this project is Khammam."
            )

        with data_tab:
            st.markdown("#### What the map currently represents")
            d1, d2, d3 = st.columns(3)
            d1.metric("State / UT coverage markers", f"{state_df['state_name'].nunique():,}" if not state_df.empty and "state_name" in state_df else "—")
            d2.metric("Classification records", f"{int(pd.to_numeric(state_df[count_col], errors='coerce').sum()):,}" if count_col and not state_df.empty else "—")
            d3.metric("Local polygon coverage", "Khammam only")
            st.warning(
                "State markers show the distribution of imported classification records. They are not state-level soil scores, "
                "deficiency rates, or a substitute for administrative boundary choropleths."
            )
            if not state_df.empty:
                st.dataframe(state_df, width="stretch", hide_index=True)
                st.download_button(
                    "Download state map coverage table",
                    state_df.to_csv(index=False).encode("utf-8-sig"),
                    "soil_state_map_coverage.csv",
                    "text/csv"
                )
            st.markdown("#### Map layers planned from verified government services")
            st.markdown(
                "- Soil pH, organic carbon and available nutrient layers from ICAR–NBSS&LUP BHOOMI, subject to published service access and licence.\n"
                "- NRSC/Bhuvan soil, erosion, salt-affected and land-degradation themes where a public OGC service is documented.\n"
                "- NATMO soil type, soil cover and soil texture services where the metadata exposes a usable public endpoint.\n"
                "- Soil Health Card geospatial outputs only where official access and permitted reuse are confirmed."
            )

        with sources_tab:
            st.markdown("#### Official map and data portals")
            official_sources = [
                ("ICAR–NBSS&LUP BHOOMI Geoportal", "https://www.bhoomigeoportal-nbsslup.in/", "National soil grid and thematic soil properties; map viewer and access conditions are controlled by ICAR."),
                ("NRSC Soil Applications", "https://www.nrsc.gov.in/nrscnew/Apps_Soils_Apps.php", "Soil Health Card, erosion, salt-affected and waterlogging mapping applications."),
                ("NRSC / Bhuvan Indian Soil Datasets", "https://bhuvan-app3.nrsc.gov.in/data/download/index.php?c=p&g=TS&p=isd&s=NICES", "Official Indian soil datasets catalogue."),
                ("NATMO India Soils", "https://www.geoportal.natmo.gov.in/dataset/india-soils", "National thematic soil dataset metadata; inspect WMS resource and usage conditions."),
                ("NATMO Soil Types", "https://geoportal.natmo.gov.in/dataset/soil-types", "National soil type thematic reference dataset."),
                ("NATMO Soil Cover", "https://geoportal.natmo.gov.in/dataset/soil-cover", "National soil cover thematic map."),
                ("NATMO Soil Texture", "https://www.geoportal.natmo.gov.in/dataset/soil-texture-2", "Soil texture reference map."),
                ("National Spatial Data Infrastructure", "https://www.nsdi.gov.in/", "National geospatial data registry and policy gateway."),
                ("Bharat Maps / NIC", "https://mapservice.gov.in/gismapserviceMVC", "Government map services and department GIS application directory."),
                ("Survey of India Online Maps", "https://onlinemaps.surveyofindia.gov.in/AboutPortal.aspx", "Official topographic and geospatial data products."),
                ("Soil Health Card Portal", "https://soilhealth.dac.gov.in/", "National Soil Health Card scheme portal; access and data reuse may be restricted.")
            ]
            for title, url, description in official_sources:
                with st.container(border=True):
                    st.markdown(f"**{title}**")
                    st.write(description)
                    st.link_button("Open official source", url)

            st.caption("A source is not treated as a live map layer until its exact public service endpoint, layer name, coordinate reference system and terms have been validated.")


elif page == "Government Source Intelligence":
    page_heading(
        "Government Source Intelligence",
        "A traceable catalogue of official soil, agriculture, land and geospatial information sources across India.",
        "RESEARCH NETWORK / SOURCE MONITOR"
    )
    source_catalog_path = ROOT / "data" / "processed" / "government_source_catalog.json"
    source_payload = load_json(source_catalog_path) or {}
    source_items = source_payload.get("sources", []) if isinstance(source_payload, dict) else []
    if source_items:
        sf = pd.DataFrame(source_items)
        x1, x2, x3 = st.columns(3)
        x1.metric("Registered government portals", f"{len(sf):,}")
        x2.metric("Successfully checked", f"{int((sf.get('status', pd.Series(dtype=str)) == 'ok').sum()):,}")
        x3.metric("Detected document / service links", f"{int(sf.get('resource_count', pd.Series(dtype=int)).fillna(0).sum()):,}")
        search_sources = st.text_input("Search source, agency, theme or extracted text", key="gov_source_search")
        if search_sources:
            mask = sf.astype(str).apply(lambda col: col.str.contains(search_sources, case=False, regex=False, na=False)).any(axis=1)
            sf = sf[mask]
        st.dataframe(sf, width="stretch", hide_index=True)
        st.download_button("Download government source catalogue", sf.to_csv(index=False).encode("utf-8-sig"), "government_source_catalog.csv", "text/csv")
    else:
        st.info("The source catalogue has not been collected yet. Run scripts/scrape_government_sources.py locally and deploy the generated JSON.")
    st.markdown("### Collection policy")
    st.write("The collector checks only curated public government and research portals, respects robots.txt where available, uses a low request rate, and records metadata and document/service links. It does not bypass authentication, anti-bot controls or access restrictions, and it does not claim that a page's links are verified datasets until reviewed.")
    st.markdown("### Priority source families")
    st.markdown("- ICAR and NBSS&LUP: soil resource mapping, soil grids, research publications and regional centres.\n- Ministry of Agriculture & Farmers Welfare: Soil Health Card and scheme information.\n- NRSC / ISRO / Bhuvan: soil, land degradation, erosion, land cover and geospatial services.\n- NATMO / DST / NSDI / Survey of India: thematic maps, geospatial metadata and base geography.\n- State agriculture, soil conservation, land records and agricultural university portals.\n- data.gov.in: open datasets and API catalogues, subject to dataset-specific terms and API access.")

# ============================================================
# SOIL CARBON EXPLORER
# ============================================================

elif page == "Land-use Comparison":
    page_heading(
        "Forest & Agricultural Soil Comparison",
        "Compare Forest and Agricultural nutrient classifications from the database when land-use labels exist, or load a source-traceable land-use dataset."
    )
    st.info("The existing national classification table does not contain a verified forest-versus-agricultural land-use field. This workspace will not infer land use from village names or assume that forest soil is richer. Upload observations with explicit land-use labels and source provenance.")
    st.markdown("### Compare using the existing classification database")
    db_schema = inspect_land_use_schema(str(SOIL_MEASUREMENTS_DB))
    if db_schema.get("available"):
        st.success("An explicit land-use field was found in the classification database. You can compare its Forest and Agricultural records directly.")
        nutrient_options = classification_meta.get("nutrients", []) or ["Nitrogen"]
        db_nutrient = st.selectbox("Database nutrient", nutrient_options, key="db_landuse_nutrient")
        db_state = st.selectbox("State", ["All India"] + sorted(lgd_df["state_name"].dropna().astype(str).unique().tolist()) if not lgd_df.empty else ["All India"], key="db_landuse_state")
        db_district = st.selectbox("District", ["All districts"] + sorted(lgd_df.loc[lgd_df["state_name"].astype(str).str.lower() == db_state.lower(), "district_name"].dropna().astype(str).unique().tolist()) if not lgd_df.empty and db_state != "All India" else ["All districts"], key="db_landuse_district")
        db_compare, _ = compare_existing_land_use_records(str(SOIL_MEASUREMENTS_DB), db_nutrient, db_state, db_district)
        if db_compare.empty:
            st.warning("No matching forest/agricultural classifications were found for this selection.")
        else:
            db_compare = db_compare[db_compare["land_use_clean"].isin(["Forest", "Agricultural"])]
            if db_compare.empty:
                st.warning("The database has a land-use field, but no Forest and Agricultural rows matched the selected nutrient and geography.")
            else:
                st.dataframe(db_compare, width="stretch", hide_index=True)
                st.caption("Counts are imported classification records by land-use label. They are not nutrient concentration measurements or area-weighted prevalence.")
                db_chart = alt.Chart(db_compare).mark_bar(cornerRadiusEnd=4).encode(
                    x=alt.X("land_use_clean:N", title="Land-use class"),
                    y=alt.Y("records:Q", title="Imported classification records"),
                    color=alt.Color("nutrient_level:N", title="Source classification"),
                    xOffset="nutrient_level:N",
                    tooltip=["land_use_clean", "nutrient_level", alt.Tooltip("records:Q", format=",")]
                ).properties(height=320, title=f"{db_nutrient}: forest vs agricultural classifications")
                st.altair_chart(db_chart, use_container_width=True)
    else:
        st.warning("Your current soil_nutrient_classification table has no explicit land-use column. The existing database can answer village/district nutrient-status questions, but it cannot identify which records are forest versus agricultural land. We must add a sourced land-use layer or a land-use-tagged sample table before making that comparison.")
        st.caption("The app will not guess land use from village names, soil type, or nearby forest cover. Once land-use labels are collected, the comparison can use the same nutrient records and show where forest is sufficient while agricultural land is deficient.")

    st.markdown("### 1 · Download the data template")
    st.download_button(
        "Download land-use comparison CSV template",
        LAND_USE_TEMPLATE.to_csv(index=False).encode("utf-8-sig"),
        file_name="soil_land_use_comparison_template.csv", mime="text/csv",
        key="land_use_template_download"
    )
    st.markdown("### 2 · Upload your dataset")
    st.caption("Required columns: land_use, nutrient_name, nutrient_level. Strongly recommended: location_id, state_name, district_name, village_name, observation_year, source_name and source_url. Numeric value and unit are required for comparing actual concentrations; categories alone support classification-record comparisons only.")
    upload = st.file_uploader("Upload CSV with forest / agricultural / other land observations", type=["csv"], key="land_use_compare_upload")
    if upload is not None:
        try:
            land = pd.read_csv(upload, low_memory=False)
            required = {"land_use", "nutrient_name", "nutrient_level"}
            missing = sorted(required - set(land.columns))
            if missing:
                st.error("Missing required columns: " + ", ".join(missing))
            else:
                land = land.copy()
                land["land_use_clean"] = land["land_use"].map(_normalise_land_use)
                land["nutrient_name"] = land["nutrient_name"].astype(str).str.strip()
                land["nutrient_level"] = land["nutrient_level"].astype(str).str.strip()
                if "source_url" not in land.columns:
                    land["source_url"] = ""
                if "observation_year" not in land.columns:
                    land["observation_year"] = ""
                if "value" in land.columns:
                    land["value_numeric"] = pd.to_numeric(land["value"], errors="coerce")
                else:
                    land["value_numeric"] = pd.NA
                p1, p2, p3 = st.columns(3)
                p1.metric("Uploaded rows", f"{len(land):,}")
                p2.metric("Land-use classes", f"{land['land_use_clean'].nunique():,}")
                p3.metric("Nutrients", f"{land['nutrient_name'].nunique():,}")
                nutrients = sorted(land["nutrient_name"].dropna().unique().tolist())
                chosen_nutrient = st.selectbox("Nutrient to compare", nutrients, key="land_use_nutrient_choice")
                chosen = land[land["nutrient_name"] == chosen_nutrient].copy()
                classes = sorted(chosen["land_use_clean"].dropna().unique().tolist())
                if len(classes) < 2:
                    st.warning("At least two land-use classes are required for comparison.")
                else:
                    summary = chosen.groupby(["land_use_clean", "nutrient_level"], dropna=False).size().reset_index(name="classification_records")
                    st.markdown(f"### Classification distribution — {chosen_nutrient}")
                    st.caption("This chart compares uploaded classification-record counts by land-use class. It is not a nutrient concentration comparison and is not area-weighted.")
                    chart = alt.Chart(summary).mark_bar(cornerRadiusEnd=4).encode(
                        x=alt.X("land_use_clean:N", title="Land-use class"),
                        y=alt.Y("classification_records:Q", title="Uploaded classification records"),
                        color=alt.Color("nutrient_level:N", title="Source classification", scale=alt.Scale(range=["#D98D83", "#E6B96C", "#83BFC0", "#86AEE0", "#B7A0D9"])),
                        xOffset="nutrient_level:N",
                        tooltip=["land_use_clean", "nutrient_level", alt.Tooltip("classification_records:Q", format=",")]
                    ).properties(height=390)
                    st.altair_chart(chart, use_container_width=True)
                    st.markdown("### Share of records within each land-use class")
                    pct = summary.copy()
                    pct["class_total"] = pct.groupby("land_use_clean")["classification_records"].transform("sum")
                    pct["share_pct"] = pct["classification_records"] / pct["class_total"] * 100
                    pct_chart = alt.Chart(pct).mark_bar().encode(
                        x=alt.X("land_use_clean:N", title="Land-use class"),
                        y=alt.Y("share_pct:Q", stack="normalize", axis=alt.Axis(format="%"), title="Share within class"),
                        color=alt.Color("nutrient_level:N", title="Source classification", scale=alt.Scale(range=["#D98D83", "#E6B96C", "#83BFC0", "#86AEE0", "#B7A0D9"])),
                        tooltip=["land_use_clean", "nutrient_level", alt.Tooltip("share_pct:Q", format=".1f")]
                    ).properties(height=340)
                    st.altair_chart(pct_chart, use_container_width=True)
                    if chosen["value_numeric"].notna().any():
                        units = chosen["unit"].dropna().astype(str).unique().tolist() if "unit" in chosen.columns else []
                        if len(units) > 1:
                            st.warning("Multiple measurement units found. Filter/convert to one unit before comparing numeric concentrations.")
                        else:
                            numeric_summary = chosen.dropna(subset=["value_numeric"]).groupby("land_use_clean")["value_numeric"].agg(["count", "mean", "median", "std"]).reset_index()
                            st.markdown("### Numeric concentration comparison")
                            st.caption("Descriptive statistics for uploaded numeric values. Interpret only after confirming the same sampling method, depth, season, unit and comparable locations.")
                            st.dataframe(numeric_summary, width="stretch", hide_index=True)
                            if len(units) == 1:
                                st.caption(f"Unit: {units[0]}")
                    else:
                        st.caption("No numeric concentration column is available. Add measured values and a consistent unit to compare abundance rather than category frequencies.")
                    st.markdown("### Evidence quality checks")
                    q1, q2, q3 = st.columns(3)
                    q1.metric("Rows with source URL", f"{chosen['source_url'].astype(str).str.startswith(('http://','https://')).sum():,}")
                    q2.metric("Distinct years", f"{chosen['observation_year'].replace('', pd.NA).nunique():,}")
                    q3.metric("Locations", f"{chosen['location_id'].nunique():,}" if "location_id" in chosen.columns else "Not supplied")
                    st.dataframe(chosen.head(1000), width="stretch", hide_index=True)
                    st.download_button("Download filtered comparison data", chosen.to_csv(index=False).encode("utf-8-sig"), file_name=f"{chosen_nutrient.lower().replace(' ','_')}_land_use_comparison.csv", mime="text/csv", key="land_use_filtered_download")
                    if chosen["source_url"].astype(str).str.startswith(("http://", "https://")).any():
                        with st.expander("Open source references"):
                            for u in sorted(chosen.loc[chosen["source_url"].astype(str).str.startswith(("http://", "https://")), "source_url"].unique())[:50]:
                                st.markdown(f"- {u}")
        except Exception as exc:
            st.error("The uploaded CSV could not be analysed. Check its encoding and column names.")
            st.code(str(exc))
    st.markdown("### Research interpretation to test")
    st.markdown("A forest-versus-agriculture nutrient difference can reflect parent material, soil depth, slope, rainfall, erosion, crop removal, residue management, fertilizer inputs, irrigation, fire history, vegetation type and sampling season. Treat these as candidate explanatory variables—not conclusions—until the dataset contains matched sites and the variables are measured.")


elif page == "Soil Solutions Assistant":
    page_heading(
        "Soil Solutions Assistant",
        "A transparent, evidence-led advisory workspace that turns a selected nutrient issue into practical questions, management options and source references."
    )
    st.info("This first version is a local rule-and-evidence assistant, not a generative AI bot. It does not invent fertilizer doses. For field application rates, use a current soil test and crop-specific Soil Health Card / local agricultural university recommendation.")
    nutrient = st.selectbox("Nutrient or soil issue", ["Nitrogen", "Phosphorus", "Potassium", "Organic Carbon", "Sulphur", "Zinc", "Iron", "Boron", "Copper", "Manganese", "Soil pH", "Electrical Conductivity"], key="advisor_nutrient")
    status = st.selectbox("Observed classification", ["Deficient / Low", "Medium", "Sufficient / High", "Excess / Saline", "Unknown"], key="advisor_status")
    land_type = st.selectbox("Land-use context", ["Agricultural", "Forest", "Fallow", "Grassland", "Plantation", "Other / unknown"], key="advisor_land_use")
    context = st.text_area("Describe the location and what you want to understand", placeholder="Example: nitrogen is classified high in nearby forest observations but low in agricultural plots; same district, different sampling years...", height=110, key="advisor_context")
    ask = st.button("Generate evidence-led assessment", type="primary", key="advisor_generate")
    if ask:
        st.session_state["soil_advisor_result"] = {"nutrient": nutrient, "status": status, "land": land_type, "context": context}
    result = st.session_state.get("soil_advisor_result")
    if result:
        n, stt, land = result["nutrient"], result["status"], result["land"]
        st.markdown("### Assessment")
        if stt == "Unknown":
            st.write("The available information is insufficient to classify this site. Obtain a representative soil sample and confirm the laboratory method, depth, date and units before choosing an intervention.")
        elif stt in ("Deficient / Low", "Excess / Saline"):
            st.write(f"The selected dataset flags **{n}** as **{stt}** for **{land.lower()}** context. First confirm this with a current, site-specific laboratory test; source labels in the platform may be unverified.")
        else:
            st.write(f"The selected status for **{n}** is **{stt}**. Avoid adding inputs solely to increase a nutrient that is already classified sufficient/high. Check crop demand and other limiting factors.")
        st.markdown("### Management options to investigate")
        options = {
            "Nitrogen": ["Use soil-test and crop-demand-based nitrogen planning; avoid blanket application.", "Consider split timing and placement matched to crop uptake; reduce avoidable losses.", "Evaluate compost, green manures, legumes and suitable biofertilizers as components of integrated nutrient management."],
            "Phosphorus": ["Confirm available-P method, pH and fixation context before selecting a P source or rate.", "Use soil-test-based placement and crop-specific recommendations; avoid repeated excess application.", "Assess organic matter and erosion/runoff controls to retain applied nutrients."],
            "Potassium": ["Confirm exchangeable/available K method and crop removal before prescribing K.", "Use balanced, crop-specific nutrient planning and monitor residue removal.", "Check texture, leaching risk and moisture regime when interpreting low/high status."],
            "Organic Carbon": ["Retain suitable crop residues and add locally appropriate compost or farmyard manure.", "Use cover crops, green manures and reduced soil disturbance where agronomically suitable.", "Control erosion and avoid burning residues; monitor organic carbon using consistent sampling methods."],
            "Sulphur": ["Confirm available sulphur with a recognized lab method and account for crop demand.", "Select an S-containing nutrient source only after checking the full NPK-S balance.", "Track organic matter and irrigation/water quality as relevant to sulphur cycling."],
            "Zinc": ["Confirm DTPA-extractable Zn or the locally prescribed test method before treatment.", "Check soil pH and crop sensitivity; use state/SAU recommendations for source, rate and timing.", "Avoid applying micronutrients by guesswork; reassess after treatment."],
            "Iron": ["Confirm extractable iron and soil pH; chlorosis can also be caused by waterlogging or root stress.", "Check drainage, bicarbonate/irrigation water and crop-specific symptoms.", "Use locally validated foliar/soil correction only after diagnosis."],
            "Boron": ["Confirm hot-water-soluble/locally recommended B test and crop sensitivity.", "Boron has a narrow range between deficiency and toxicity; do not apply without a soil test and extension recommendation.", "Check irrigation water and avoid extrapolating a rate from another soil or crop."],
            "Copper": ["Confirm extractable Cu and organic matter/pH context.", "Check for interactions with other micronutrients and crop-specific symptoms.", "Use only a locally recommended correction after lab confirmation."],
            "Manganese": ["Confirm extractable Mn and soil pH/redox conditions.", "Check waterlogging, drainage and crop-specific symptoms before attributing them to Mn.", "Use extension-approved correction only after diagnosis."],
            "Soil pH": ["Confirm pH using a consistent soil:water ratio and lab method.", "For acidic soils, assess lime requirement by buffer/lab method; for alkaline/sodic soils, distinguish salinity from sodicity before amendment.", "Improve organic matter and water management as supporting measures."],
            "Electrical Conductivity": ["Confirm EC method and units (for example, saturated-paste extract) before interpreting salinity.", "Test irrigation water and drainage; manage salt balance rather than adding fertilizer blindly.", "Select salt-tolerant crops and leaching/drainage interventions only where water availability and soil conditions permit."],
        }
        for item in options[n]:
            st.markdown(f"- {item}")
        if land == "Forest":
            st.markdown("**Forest-specific safeguards:** prioritize conservation, native vegetation, litter cycling, erosion control and minimal disturbance. Do not recommend agricultural fertilizer regimes or forest nutrient additions without a forest-soil specialist and ecological assessment.")
        elif land == "Agricultural":
            st.markdown("**Agricultural checks:** identify crop, season, irrigation, yield target, soil depth, sampling date and previous fertilizer/manure history before deciding a dose.")
        st.markdown("### Why might forest soil show higher nitrogen than nearby agricultural soil?")
        st.markdown("Candidate mechanisms to investigate include continuous litter inputs, perennial root turnover, lower harvest removal, different soil organic matter, erosion/topsoil loss, tillage, residue removal or burning, fertilizer history, irrigation and differences in soil depth or sampling season. These are hypotheses; this dataset alone cannot establish the cause.")
        st.markdown("### Evidence base")
        st.markdown("- ICAR recommends soil-test-based balanced and integrated nutrient management, combining inorganic and organic nutrient sources, and location-specific soil and water conservation.")
        st.markdown("- ICAR guidance also discusses split application, placement, slow-release options and neem-coated urea to improve nitrogen-use efficiency and reduce losses.")
        st.markdown("- Soil Health Cards provide nutrient status and crop-specific fertilizer / amendment recommendations; use the relevant card and local extension advice for actual rates.")
        st.markdown("Sources: [PIB / Ministry of Agriculture — ICAR nutrient-management guidance](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2037422), [PIB — Soil Health Card overview](https://www.pib.gov.in/PressNoteDetails.aspx?ModuleId=3&NoteId=155036&lang=1&reg=3), [Soil Health Card portal](https://soilhealth.dac.gov.in/).")
        if result["context"].strip():
            st.markdown("### Your research question")
            st.write(result["context"])
            st.caption("The context is retained for this session only. The assistant does not claim a causal explanation without matched observations.")
    st.markdown("### Ask a follow-up")
    if "soil_advisor_chat" not in st.session_state:
        st.session_state["soil_advisor_chat"] = []
    for chat_item in st.session_state["soil_advisor_chat"][-8:]:
        with st.chat_message(chat_item["role"]):
            st.markdown(chat_item["content"])
    question = st.chat_input("Ask about possible causes, what data to collect, or management options...")
    if question:
        st.session_state["soil_advisor_chat"].append({"role": "user", "content": question})
        q = question.lower()
        if any(word in q for word in ("forest", "agri", "agricultural", "difference", "why")):
            answer = ("To explain a forest–agriculture difference, compare matched sites and record soil depth, slope, parent material, season, texture, pH, organic carbon, rainfall, erosion, crop/residue removal, tillage, fertilizer/manure history and irrigation. "
                      "Litter return and perennial roots may increase organic inputs in some forest soils, while harvest removal and disturbance may reduce stocks in some croplands; neither pattern is universal. The current classification dataset does not by itself establish causation.")
        elif any(word in q for word in ("nitrogen", "urea", "n loss", "leaching")):
            answer = ("For nitrogen, first verify the test method and whether the field is classified using available N or an organic-carbon proxy. Investigate crop demand, timing, irrigation and loss pathways. ICAR guidance supports soil-test-based balanced nutrient management, split application and appropriate placement; actual rates must come from crop- and location-specific recommendations.")
        elif any(word in q for word in ("solution", "treat", "improve", "manage", "remedy")):
            answer = ("Start with a representative soil test and confirm the method, depth, date and units. Then select a crop- or ecosystem-specific intervention: balanced nutrient management, organic inputs where suitable, erosion control, residue/cover management and water/drainage management. For forests, prioritise conservation and avoid agricultural fertilizer prescriptions without an ecological assessment.")
        elif any(word in q for word in ("data", "sample", "compare", "collect", "research")):
            answer = ("For a defensible comparison, collect georeferenced observations with land-use class, nutrient value and unit, nutrient test method, sampling depth, date/season, soil texture, pH, organic carbon, slope, crop/vegetation, management history and source URL. Match forest and agricultural sites by soil type, terrain and sampling period where possible.")
        else:
            answer = (f"For {nutrient} in {land_type.lower()} context with selected status '{status}', first validate the source classification against a current lab result. Please specify the location, crop or vegetation, test method, depth, year and unit so the assessment can be narrowed. I will distinguish measured evidence from possible explanations.")
        st.session_state["soil_advisor_chat"].append({"role": "assistant", "content": answer})
        st.rerun()
    with st.expander("How to turn this into a conversational AI bot"):
        st.markdown("A production bot can be added on top of this evidence layer using your local Ollama model (Qwen / Llama) with retrieval over the CEEW knowledge records, official ICAR / Soil Health Card documents and your validated land-use comparison dataset. It should cite retrieved passages, state uncertainty, and refuse to produce fertilizer doses without crop, soil-test method, units and location-specific recommendations.")


elif page == "Soil Carbon Explorer":

    page_heading(
        "NRSC Soil Carbon Explorer",
        "Explore the processed 5 km national soil-carbon raster grid."
    )

    st.markdown("### Official NRSC Soil Map")
    st.write(
        "View the official Indian Soil Datasets on ISRO-NRSC's Bhuvan geoportal. "
        "The national product includes soil depth, soil texture and mean soil-carbon "
        "density layers at approximately 5 km grid resolution."
    )
    st.link_button(
        "Open Interactive NRSC / Bhuvan Soil Map",
        "https://bhuvan-app3.nrsc.gov.in/data/download/index.php?c=p&g=TS&p=isd&s=NICES",
        use_container_width=True
    )
    st.caption(
        "The interactive map is hosted by NRSC. It opens on the official Bhuvan portal; "
        "it is not a village-level laboratory soil test map."
    )

    st.markdown("### Official NRSC Data Resources")
    st.caption(
        "Access the original soil-carbon datasets, product catalogue "
        "and technical documentation."
    )

    c1, c2, c3 = st.columns(3)

    with c1:
        st.link_button(
            "NRSC Soil Datasets",
            "https://www.nrsc.gov.in/nrscnew/Apps_Earth_terre_More.php?lang_code=en",
            use_container_width=True
        )

    with c2:
        st.link_button(
            "NICES Product Catalogue",
            "https://nices.nrsc.gov.in/products/terrestrial.php",
            use_container_width=True
        )

    with c3:
        st.link_button(
            "Technical Report (PDF)",
            "https://www.nrsc.gov.in/sites/default/files/pdf/landproducts/soil_nices.pdf",
            use_container_width=True
        )

    st.divider()

    if not SOIL_CARBON_CSV.exists():
        st.warning(
            "The processed soil-carbon CSV was not found. "
            "Run src/process_nrsc_soil_carbon.py first."
        )
        st.code(str(SOIL_CARBON_CSV))
    else:
        try:
            carbon_df = load_soil_carbon_csv(str(SOIL_CARBON_CSV))
            metadata = (
                load_soil_carbon_metadata(str(SOIL_CARBON_METADATA))
                if SOIL_CARBON_METADATA.exists() else {}
            )

            required_columns = {
                "latitude", "longitude", "organic_carbon_raw",
                "inorganic_carbon_raw", "combined_carbon_raw"
            }
            missing_columns = required_columns - set(carbon_df.columns)

            if missing_columns:
                st.error(
                    "The soil-carbon CSV is missing required columns: "
                    + ", ".join(sorted(missing_columns))
                )
            else:
                layer_options = {
                    "Organic carbon — raw source values": "organic_carbon_raw",
                    "Inorganic carbon — raw source values": "inorganic_carbon_raw",
                    "Combined organic + inorganic — raw sum": "combined_carbon_raw",
                }

                selected_label = st.selectbox(
                    "Select soil-carbon layer",
                    list(layer_options.keys())
                )
                value_column = layer_options[selected_label]

                valid_df = carbon_df.dropna(
                    subset=["latitude", "longitude", value_column]
                ).copy()

                values = pd.to_numeric(
                    valid_df[value_column], errors="coerce"
                )
                valid_df = valid_df.loc[values.notna()].copy()
                valid_df[value_column] = values.loc[values.notna()]

                if valid_df.empty:
                    st.warning("No valid grid-cell values are available.")
                else:
                    min_value = float(valid_df[value_column].min())
                    max_value = float(valid_df[value_column].max())
                    mean_value = float(valid_df[value_column].mean())
                    median_value = float(valid_df[value_column].median())

                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Valid grid cells", f"{len(valid_df):,}")
                    m2.metric("Minimum raw value", f"{min_value:.4f}")
                    m3.metric("Maximum raw value", f"{max_value:.4f}")
                    m4.metric("Mean raw value", f"{mean_value:.4f}")

                    st.caption(
                        f"Median raw value: {median_value:.4f} | "
                        "Grid resolution: 5 km × 5 km"
                    )

                    st.warning(
                        "Values are displayed as raw source values. "
                        "The NRSC XML and accompanying XLSX specification "
                        "describe units inconsistently. Do not interpret "
                        "these values as confirmed kg/m² until NRSC clarifies "
                        "the unit and scaling. The combined layer is an "
                        "arithmetic sum of raw values, not a verified "
                        "physical carbon-density product."
                    )

                    st.markdown("### Interactive national grid map")
                    st.caption(
                        "For responsiveness, the map displays a deterministic "
                        "sample of up to 20,000 valid 5 km grid cells. "
                        "The complete dataset remains available in the CSV."
                    )

                    max_map_points = min(20000, len(valid_df))
                    if len(valid_df) > max_map_points:
                        map_df = valid_df.sample(
                            n=max_map_points, random_state=42
                        ).copy()
                    else:
                        map_df = valid_df.copy()

                    spread = max_value - min_value
                    if spread == 0:
                        normalized = pd.Series(
                            0.5, index=map_df.index
                        )
                    else:
                        normalized = (
                            (map_df[value_column] - min_value) / spread
                        ).clip(0, 1)

                    # Neutral-to-green ramp; color encodes relative raw value.
                    map_df["point_color"] = normalized.apply(
                        lambda v: [
                            int(235 - 175 * v),
                            int(245 - 65 * v),
                            int(235 - 175 * v),
                            190,
                        ]
                    )

                    try:
                        import pydeck as pdk

                        view_state = pdk.ViewState(
                            latitude=float(map_df["latitude"].median()),
                            longitude=float(map_df["longitude"].median()),
                            zoom=3,
                            pitch=0,
                        )

                        layer = pdk.Layer(
                            "ScatterplotLayer",
                            data=map_df,
                            get_position="[longitude, latitude]",
                            get_fill_color="point_color",
                            get_radius=2200,
                            radius_min_pixels=2,
                            radius_max_pixels=7,
                            pickable=True,
                            auto_highlight=True,
                        )

                        deck = pdk.Deck(
                            layers=[layer],
                            initial_view_state=view_state,
                            tooltip={
                                "html": (
                                    "<b>Grid cell</b><br/>"
                                    "Latitude: {latitude}<br/>"
                                    "Longitude: {longitude}<br/>"
                                    "Raw value: {" + value_column + "}"
                                ),
                                "style": {
                                    "backgroundColor": "#173f2b",
                                    "color": "white",
                                },
                            },
                            map_style=None,
                        )
                        st.pydeck_chart(deck, width="stretch")
                    except ImportError:
                        st.info(
                            "PyDeck is not installed. Install it with "
                            "`py -m pip install pydeck`, then restart Streamlit."
                        )
                        st.map(
                            map_df[["latitude", "longitude"]],
                            latitude="latitude",
                            longitude="longitude",
                        )

                    st.markdown("### Inspect grid-cell records")
                    st.dataframe(
                        valid_df[
                            [
                                "grid_row_from_north",
                                "grid_column_from_west",
                                "latitude",
                                "longitude",
                                "organic_carbon_raw",
                                "inorganic_carbon_raw",
                                "combined_carbon_raw",
                            ]
                        ].head(100),
                        width="stretch",
                        hide_index=True,
                    )

                    st.download_button(
                        "Download complete soil-carbon grid CSV",
                        data=carbon_df.to_csv(index=False).encode("utf-8"),
                        file_name="nrsc_soil_carbon_grid.csv",
                        mime="text/csv",
                    )

                    with st.expander("Dataset provenance and technical metadata"):
                        st.write(
                            "Source: NRSC (2016) Indian Soil Carbon Dataset"
                        )
                        st.write(
                            "Observation period: 1 September 2008 – "
                            "31 May 2012"
                        )
                        st.write("Evidence type: Modelled geospatial dataset")
                        st.write("Spatial resolution: 5 km × 5 km")
                        st.write(
                            "Coordinate reference: Albers Conical Equal Area, "
                            "WGS84 datum"
                        )
                        if metadata:
                            st.json(metadata)
                        else:
                            st.info(
                                "Metadata JSON not found. The map and CSV "
                                "can still be explored."
                            )

        except Exception as error:
            st.error(f"Unable to load the soil-carbon dataset: {error}")
            st.exception(error)


# ============================================================
# SOIL PARAMETERS
# ============================================================

elif page == "Soil Parameters":

    page_heading(
        "Soil Parameter Explorer",
        "Understand essential nutrients and soil properties, then explore evidence collected by the web crawler."
    )

    # Concise educational reference. These are general descriptions, not
    # measured values or crop-specific fertilizer recommendations.
    parameter_catalogue = {
        "Macronutrients": [
            {"name": "Nitrogen (N)", "role": "Supports leafy and vegetative growth and is a core component of proteins and chlorophyll.", "low": "Older leaves may become pale or yellow and plant growth may be stunted.", "note": "Excess nitrogen can encourage excessive vegetative growth and delay maturity in some crops."},
            {"name": "Phosphorus (P)", "role": "Supports energy transfer, root development, flowering and seed formation.", "low": "Plants may show slow growth; some crops develop dark green or purplish foliage.", "note": "Availability is strongly affected by soil pH and phosphorus fixation."},
            {"name": "Potassium (K)", "role": "Helps regulate water balance, enzyme activity, stress tolerance and crop quality.", "low": "Older leaf edges may yellow or scorch; plants can become less resilient to stress.", "note": "High potassium can interfere with magnesium or calcium uptake in some conditions."},
        ],
        "Secondary nutrients": [
            {"name": "Calcium (Ca)", "role": "Important for cell walls, growing points and root development.", "low": "Symptoms often affect young leaves and growing tissues; disorders vary by crop.", "note": "Calcium availability and movement depend on soil conditions and water flow."},
            {"name": "Magnesium (Mg)", "role": "Central component of chlorophyll and involved in enzyme activation.", "low": "Interveinal yellowing commonly begins on older leaves.", "note": "Excess potassium can contribute to magnesium imbalance."},
            {"name": "Sulphur (S)", "role": "Required for certain amino acids, proteins and enzyme functions.", "low": "Young leaves may become uniformly pale; symptoms can resemble nitrogen deficiency.", "note": "Interpret alongside crop, soil texture and organic matter."},
        ],
        "Micronutrients": [
            {"name": "Zinc (Zn)", "role": "Supports enzyme activity, growth regulation and internode development.", "low": "Small leaves, shortened internodes and interveinal chlorosis may occur in susceptible crops.", "note": "Availability often decreases in high-pH or calcareous soils."},
            {"name": "Iron (Fe)", "role": "Needed for chlorophyll formation processes and electron transport.", "low": "Young leaves may show interveinal chlorosis, with veins remaining greener.", "note": "Iron deficiency is often related to soil chemistry and high pH, not simply total iron content."},
            {"name": "Manganese (Mn)", "role": "Involved in photosynthesis and several enzyme systems.", "low": "Interveinal chlorosis and small necrotic spots can occur, depending on crop.", "note": "Availability can rise in acidic or poorly drained soils."},
            {"name": "Copper (Cu)", "role": "Supports enzyme activity, lignification and reproductive growth.", "low": "Young leaves may wilt or distort; reproductive development can be affected.", "note": "The margin between deficiency and toxicity can be relatively narrow."},
            {"name": "Boron (B)", "role": "Important for cell-wall formation, growing points, flowering and reproductive development.", "low": "Growing points may die back; brittle tissues and poor fruit or seed set may occur.", "note": "Boron has a narrow deficiency-to-toxicity range; avoid diagnosis from symptoms alone."},
            {"name": "Molybdenum (Mo)", "role": "Required by enzymes involved in nitrogen metabolism.", "low": "Can cause nitrogen-metabolism symptoms; legumes may show poor nodulation or nitrogen fixation.", "note": "Availability generally increases as soil pH rises."},
            {"name": "Chlorine (Cl)", "role": "Involved in plant water relations and photosynthesis; required in small amounts.", "low": "True deficiency is uncommon in most field conditions.", "note": "Excess chloride or salinity can be harmful to sensitive crops."},
            {"name": "Nickel (Ni)", "role": "Required in trace amounts for the enzyme urease and normal nitrogen metabolism.", "low": "Deficiency is uncommon but can affect seed viability and nitrogen metabolism.", "note": "Routine testing depends on crop and local evidence."},
        ],
        "Chemical indicators": [
            {"name": "Soil pH", "role": "Indicates soil acidity or alkalinity and influences nutrient availability and biological activity.", "low": "Not a nutrient; unusually acidic conditions can restrict roots and alter nutrient availability.", "note": "Always record the test method and soil-to-water or salt ratio."},
            {"name": "Electrical Conductivity (EC)", "role": "Indicates the concentration of soluble salts in a soil extract or saturation paste.", "low": "Low EC generally indicates fewer soluble salts; it is not itself a deficiency diagnosis.", "note": "EC interpretation depends on extraction method, units and crop salt tolerance."},
            {"name": "Cation Exchange Capacity (CEC)", "role": "Describes the soil's capacity to retain and exchange positively charged ions.", "low": "Low CEC soils generally retain fewer exchangeable nutrient cations.", "note": "CEC is a soil property, not a direct nutrient concentration."},
            {"name": "Organic Carbon (SOC)", "role": "A key component of soil organic matter and an indicator used to understand soil condition.", "low": "Low SOC can be associated with weaker aggregation and lower nutrient and water retention.", "note": "Report depth, method, units and whether the value is measured or modelled."},
        ],
        "Physical indicators": [
            {"name": "Soil texture", "role": "Describes the proportions of sand, silt and clay and influences water and nutrient behaviour.", "low": "Not classified as low or high nutrient status.", "note": "Record the classification system and measurement method."},
            {"name": "Bulk density", "role": "Relates dry soil mass to bulk soil volume and helps assess compaction and porosity.", "low": "Interpretation depends on texture, structure, depth and crop rooting conditions.", "note": "Record units, sampling depth and whether coarse fragments were excluded."},
            {"name": "Infiltration rate", "role": "Describes how quickly water enters the soil surface.", "low": "Slow infiltration can increase runoff or waterlogging risk.", "note": "Results depend on moisture conditions, method and land management."},
        ],
        "Biological indicators": [
            {"name": "Microbial biomass carbon", "role": "Estimates carbon held in living soil microorganisms and helps describe biological activity.", "low": "A lower value may indicate reduced microbial biomass, but interpretation needs local context.", "note": "Method, season, moisture and sampling depth strongly affect results."},
            {"name": "Microbial respiration", "role": "Measures carbon dioxide production associated with microbial activity.", "low": "A low rate may reflect limited activity, but can also reflect dry or cold conditions.", "note": "Always retain incubation conditions and method."},
            {"name": "Earthworms", "role": "Can indicate soil biological activity and contribute to soil structure and organic matter cycling.", "low": "Low counts may reflect disturbance or unsuitable moisture, temperature or soil conditions.", "note": "Counts vary seasonally and with sampling method."},
        ],
    }

    category = st.selectbox("Select parameter group", list(parameter_catalogue.keys()))
    st.markdown(f"### {category}")
    st.caption("General educational descriptions. They are not laboratory results or fertilizer recommendations.")

    for item in parameter_catalogue[category]:
        with st.expander(item["name"], expanded=(category == "Macronutrients")):
            st.markdown(f"**Role / importance**\n\n{item['role']}")
            st.markdown(f"**Possible low-status symptoms**\n\n{item['low']}")
            st.markdown(f"**Interpretation note**\n\n{item['note']}")

    st.divider()
    st.markdown("### Research collected by the web scraper")
    st.write(
        "This is where crawler-extracted, source-backed information about each nutrient or soil indicator will appear. "
        "The dashboard reads the structured output file automatically when it exists."
    )

    if parameter_knowledge_records:
        scraped_df = pd.DataFrame(parameter_knowledge_records)
        if "category" in scraped_df.columns:
            category_aliases = {
                "Macronutrients": ["macronutrient", "macro", "primary nutrient"],
                "Secondary nutrients": ["secondary nutrient", "secondary"],
                "Micronutrients": ["micronutrient", "micro", "trace element"],
                "Chemical indicators": ["chemical", "soil chemistry"],
                "Physical indicators": ["physical", "soil physics"],
                "Biological indicators": ["biological", "biology", "soil biology"],
            }
            terms = category_aliases.get(category, [category.lower()])
            selected_rows = scraped_df[
                scraped_df["category"].astype(str).str.lower().apply(
                    lambda value: any(term in value for term in terms)
                )
            ]
        else:
            selected_rows = scraped_df

        st.metric("Scraped records in this category", len(selected_rows))
        display_columns = [
            c for c in ["parameter", "summary", "role_in_soil_or_plant", "deficiency_symptoms", "excess_or_risk", "units", "method", "source_name", "publication_date", "review_status"]
            if c in selected_rows.columns
        ]
        if not selected_rows.empty:
            # Group all excerpts for a nutrient into one expandable profile.
            group_column = "parameter" if "parameter" in selected_rows.columns else None
            grouped_rows = (
                selected_rows.groupby(group_column, dropna=False, sort=False)
                if group_column else [("Extracted soil research", selected_rows)]
            )

            for parameter_name, nutrient_rows in grouped_rows:
                heading = str(parameter_name or "Extracted soil research")
                with st.expander(heading):
                    for record_number, (_, row) in enumerate(nutrient_rows.iterrows(), start=1):
                        if len(nutrient_rows) > 1:
                            st.markdown(f"**Evidence item {record_number}**")

                        for field, label in [
                            ("summary", "Finding"),
                            ("role_in_soil_or_plant", "Role / importance"),
                            ("deficiency_symptoms", "Deficiency information"),
                            ("excess_or_risk", "Excess / risk information"),
                            ("units", "Reported units"),
                            ("method", "Measurement method"),
                            ("evidence_quote", "Source evidence"),
                        ]:
                            value = row.get(field)
                            if pd.notna(value) and str(value).strip():
                                if field == "evidence_quote":
                                    st.markdown(f"**{label}:**")
                                    st.markdown(format_source_evidence(value))
                                else:
                                    st.markdown(f"**{label}:** {value}")

                        source_name = row.get("source_name")
                        source_url = row.get("source_url")
                        publication_date = row.get("publication_date")
                        if pd.notna(source_name) and str(source_name).strip():
                            st.caption(f"Source: {source_name}")
                        if pd.notna(publication_date) and str(publication_date).strip():
                            st.caption(f"Publication date: {publication_date}")
                        if pd.notna(source_url) and str(source_url).startswith(("http://", "https://")):
                            st.markdown(f"[Open original source]({source_url})")
                        if "review_status" in row and pd.notna(row.get("review_status")):
                            st.caption(f"Review status: {row.get('review_status')}")

                        if record_number < len(nutrient_rows):
                            st.divider()
        else:
            st.info("No scraped records are available for this category yet.")

        with st.expander("View extracted records as a table"):
            st.dataframe(selected_rows, width="stretch", hide_index=True)
    else:
        st.info(
            "No structured parameter research has been collected yet. "
            f"Expected crawler output: {PARAMETER_KNOWLEDGE_FILE}"
        )

    st.markdown("### How the web-scraper connects to this page")
    st.markdown("""
    1. Crawl trusted sources such as ICAR, state agricultural universities, soil-testing manuals and peer-reviewed research.
    2. Extract one structured record per nutrient or indicator, keeping its original source URL, publication date, units and method.
    3. Save the records to `data/processed/soil_parameter_knowledge.json`.
    4. Restart or refresh the dashboard; the records will appear above, grouped by parameter category.
    """)
    st.warning(
        "Do not let the scraper turn general descriptions into measured soil values. "
        "A nutrient concentration must retain its location, sampling depth, unit, test method, date and source."
    )


# ============================================================
# AGENCY DIRECTORY
# ============================================================

elif page == "Agency Directory":

    page_heading(
        "Institutional and Agency Directory",
        "Research India's soil and agricultural institutions."
    )

    agency_records = [
        record for record in knowledge_records
        if isinstance(record, dict)
        and record.get("record_type") == "agency_mention"
    ]

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Extracted Agency Mentions", len(agency_records))

    with col2:
        st.metric("Verified Institutional Profiles", "Not yet assessed")

    st.markdown("### Research Categories")

    for category in [
        "Central Government Departments",
        "State Government Departments",
        "ICAR Institutions",
        "Agricultural Universities",
        "Research Institutions",
        "Non-Governmental Organisations",
        "Other Research Organisations"
    ]:
        st.markdown(f"- {category}")

    st.info(
        "Extracted agency mentions are research candidates, "
        "not automatically verified institutional profiles."
    )


# ============================================================
# RESEARCH EXPLORER
# ============================================================

elif page == "Research Explorer":

    page_heading(
        "Research Explorer",
        "Search and inspect the research records currently collected."
    )

    if knowledge_records:

        df = pd.DataFrame(knowledge_records)

        search = st.text_input(
            "Search Research Records",
            placeholder="Search agencies, soil, geography or keywords..."
        )

        record_type = st.selectbox(
            "Filter by Record Type",
            [
                "All Records",
                "agency_mention",
                "soil_health_statement",
                "geography_mention"
            ]
        )

        filtered_df = df.copy()

        if record_type != "All Records" and "record_type" in df.columns:
            filtered_df = filtered_df[
                filtered_df["record_type"] == record_type
            ]

        if search:
            matches = filtered_df.astype(str).apply(
                lambda column: column.str.contains(
                    search,
                    case=False,
                    na=False,
                    regex=False
                )
            ).any(axis=1)

            filtered_df = filtered_df[matches]

        st.markdown("### Search Results")

        st.write(f"Matching records: {len(filtered_df)}")

        st.dataframe(
            filtered_df,
            width="stretch",
            hide_index=True
        )

        st.download_button(
            "Download Research Records CSV",
            data=filtered_df.to_csv(index=False).encode("utf-8"),
            file_name="soil_research_records.csv",
            mime="text/csv"
        )

    else:
        st.warning("No research records found.")


# ============================================================
# DATA SOURCES
# ============================================================

elif page == "Data Sources":

    page_heading(
        "National Data Source Registry",
        "Track websites and publications used for research collection."
    )

    if source_records:

        df = pd.DataFrame(source_records)

        st.success(
            f"{len(source_records)} registered sources loaded."
        )

        st.dataframe(
            df,
            width="stretch",
            hide_index=True
        )

    else:
        st.warning("The source registry is empty or unavailable.")

    st.markdown("### Source Collection Principles")

    for principle in [
        "Preserve original source URLs.",
        "Record publication and collection dates.",
        "Retain document and page references.",
        "Track source reliability and verification.",
        "Respect website access policies and collection limits.",
        "Never convert missing measurements into assumed values."
    ]:
        st.markdown(f"- {principle}")


# ============================================================
# ABOUT THE PROJECT
# ============================================================

elif page == "Data Quality & Methodology":
    page_heading("Data Quality & Methodology", "Understand what each dataset represents, how it is aggregated, and what conclusions can and cannot be drawn.", "GOVERNANCE / METHODS & LIMITATIONS")
    st.markdown("### Evidence layers are kept separate")
    cols = st.columns(3)
    with cols[0]: info_card("Source classifications", "Imported nutrient and soil-parameter labels such as Low, Medium, High, Deficient or Sufficient. These are not treated as independently verified laboratory concentrations.")
    with cols[1]: info_card("Administrative geography", "LGD state, district, sub-district and village identifiers support geographic browsing. A directory entry does not prove that a soil observation exists at that location.")
    with cols[2]: info_card("Modelled / gridded products", "NRSC soil-carbon grid values and soil-atlas polygons are separate geospatial evidence products. They are not silently converted into village-level lab measurements.")
    st.markdown("### Classification dataset: interpretation rules")
    st.markdown("- The classification database contains source-provided records and is marked `unverified_classification_statistic`.\n- Record totals describe imported rows, not unique farms, fields, samples or individual soil tests.\n- A village code count describes represented codes in the dataset, not a count of tested villages.\n- Percentages in charts, where shown, describe shares of imported records within the selected aggregation only.\n- The source's numeric `original_value` semantics and units are not assumed unless independently documented.\n- Missing values remain missing; the platform does not impute soil measurements.")
    st.markdown("### Dataset coverage snapshot")
    summary = load_json(PUBLIC_SOIL_DIR / "summary.json") or {}
    geo = summary.get("geography", {}) if isinstance(summary, dict) else {}
    a,b,c,d = st.columns(4)
    a.metric("Classification rows", f"{int(summary.get('classification_records', classification_meta.get('total',0)) or 0):,}")
    b.metric("States / UTs", f"{int(geo.get('states_or_uts',0) or 0):,}")
    c.metric("Districts", f"{int(geo.get('districts',0) or 0):,}")
    d.metric("Village codes", f"{int(geo.get('village_codes',0) or 0):,}")
    st.markdown("### Source and processing traceability")
    st.markdown("The platform is designed to retain original source URLs, source identifiers, publication / collection dates, geographic resolution, parameter names, source terminology and supporting evidence. Research extraction records are not automatically treated as laboratory observations.")
    st.markdown("### Coverage limitations")
    st.markdown("- The national LGD directory is administrative reference data, not a soil map.\n- The available Telangana Soil Atlas layer covers Khammam district only.\n- The NRSC carbon grid is approximately 5 km and has not been joined to official village boundaries.\n- NRSC raw carbon values are displayed without unit conversion because the source specifications are inconsistent.\n- The sample-level `soil_measurements` table may be empty even when classification records are available.")
    st.markdown("### Responsible interpretation")
    st.success("Use this platform to explore data availability, source classifications and research evidence. Do not use the current unverified classifications alone to make farm-level fertilizer prescriptions or official soil-health claims.")


elif page == "About the Project":

    page_heading(
        "About Soil Intelligence India",
        "A national soil research and institutional intelligence initiative."
    )

    st.markdown("### Vision")

    st.write(
        "Develop a publicly accessible platform that brings together "
        "reliable soil-health information and institutional knowledge "
        "from across India."
    )

    st.markdown("### Core Use Cases")

    st.markdown("""
    **1. National Soil Health Mapping**

    India → State → District → Mandal / Block / Taluk → Village

    **2. Nodal Agency Intelligence**

    Research central and state government departments, ICAR institutions,
    agricultural universities, research bodies and NGOs.
    """)

    st.markdown("### Data Integrity")

    st.markdown("""
    - Original source and URL
    - Publication and collection dates
    - Geographical resolution
    - Measurement unit and testing method
    - Soil depth and context
    - Supporting evidence and provenance

    Missing information remains missing until reliable evidence
    becomes available.
    """)

    st.markdown("### Development Roadmap")

    roadmap = [
        "National source discovery",
        "Automated web research and scraping",
        "Government and research dataset collection",
        "Soil measurement extraction and validation",
        "Geographical data integration",
        "National interactive soil map",
        "Public platform deployment"
    ]

    for index, item in enumerate(roadmap, start=1):
        st.markdown(f"**{index}.** {item}")


# ============================================================
# VILLAGE NUTRIENT EXPLORER — ON-DEMAND STATE FILE
# ============================================================

elif page == "Village-level Detail":

    from huggingface_hub import hf_hub_download

    REPO_ID = "ravella-research26/soil-intelligence-india-villages"
    DATASET_DIR = "village_parquet"
    STATE_NAMES = [
        "Andaman And Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh",
        "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
        "Himachal Pradesh", "Jammu And Kashmir", "Jharkhand", "Karnataka",
        "Kerala", "Ladakh", "Madhya Pradesh", "Maharashtra", "Manipur",
        "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Puducherry",
        "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
        "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal"
    ]

    page_heading(
        "Village-level Nutrient Explorer",
        "Search source-provided nutrient classifications by state, district, block and village."
    )
    st.warning(
        "These are source-provided classification labels marked as unverified; "
        "they are not independently verified laboratory measurements or official deficiency rates."
    )
    selected_state = st.selectbox(
        "Select State / Union Territory", STATE_NAMES,
        index=STATE_NAMES.index("Andhra Pradesh"),
        key="village_explorer_state_v2"
    )

    @st.cache_data(show_spinner="Finding and downloading selected state data...")
    def _load_one_state(state_name):
        from huggingface_hub import HfApi, hf_hub_download
        api = HfApi()
        files = api.list_repo_files(
            repo_id=REPO_ID,
            repo_type="dataset"
        )
        # Resolve the actual uploaded partition path instead of assuming its spelling.
        prefix = f"{DATASET_DIR}/state_name={state_name}/".casefold()
        matches = [
            name for name in files
            if name.casefold().startswith(prefix) and name.lower().endswith(".parquet")
        ]
        if not matches:
            # Give a useful diagnostic if the source uses a slightly different state label.
            from urllib.parse import unquote

            state_key = unquote(state_name).casefold().replace(" ", "").replace("_", "")
            state_matches = [
                name for name in files
                if unquote(name).casefold().startswith(DATASET_DIR.casefold() + "/")
                and state_key in unquote(name).casefold().replace(" ", "").replace("_", "")
                and unquote(name).lower().endswith(".parquet")
            ]
            if state_matches:
                matches = state_matches
            else:
                available = [name for name in files if name.startswith(DATASET_DIR + "/")][:12]
                raise FileNotFoundError(
                    f"No Parquet partition found for {state_name}. "
                    f"Example repository files: {available}"
                )
        local_file = hf_hub_download(
            repo_id=REPO_ID,
            repo_type="dataset",
            filename=matches[0]
        )
        return pd.read_parquet(local_file, engine="pyarrow")

    try:
        data = _load_one_state(selected_state)
        if data.empty:
            st.info("No classification rows are available for this state.")
        else:
            st.success(f"Loaded {len(data):,} source classification rows for {selected_state}.")
            # Use only columns that exist in the uploaded file.
            for col in data.columns:
                if data[col].dtype == "object":
                    data[col] = data[col].fillna("").astype(str)

            def _filter_select(frame, column, label, all_label):
                if column not in frame.columns:
                    return frame
                values = sorted(v for v in frame[column].dropna().astype(str).unique() if v.strip())
                choice = st.selectbox(label, [all_label] + values, key=f"village_{column}_v2")
                return frame if choice == all_label else frame[frame[column].astype(str) == choice]

            view = data
            view = _filter_select(view, "district_name", "District", "All districts")
            view = _filter_select(view, "block_name", "Block / Mandal", "All blocks")
            view = _filter_select(view, "village_name", "Village", "All villages")
            view = _filter_select(view, "nutrient_name", "Nutrient / Parameter", "All nutrients")
            view = _filter_select(view, "nutrient_level", "Classification", "All classifications")

            search_term = st.text_input(
                "Optional village-name or village-code search",
                placeholder="Type part of a village name or code...",
                key="village_free_search_v2"
            ).strip().lower()
            if search_term:
                mask = pd.Series(False, index=view.index)
                for col in ("village_name", "village_code"):
                    if col in view.columns:
                        mask |= view[col].astype(str).str.lower().str.contains(search_term, regex=False)
                view = view[mask]

            st.metric("Matching classification rows", f"{len(view):,}")
            preferred = [
                "state_name", "district_name", "block_name", "village_name",
                "village_code", "nutrient_name", "nutrient_type", "nutrient_level",
                "observation_year", "value_semantics_status", "source_id", "source_url"
            ]
            columns = [c for c in preferred if c in view.columns]
            if not columns:
                columns = list(view.columns)
            st.dataframe(view[columns].head(1000), width="stretch", hide_index=True)
            st.caption("The table displays up to 1,000 matching rows. Narrow the filters to inspect a smaller result set.")
            st.download_button(
                "Download filtered village classifications (CSV)",
                data=view.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"{selected_state.lower().replace(' ', '_')}_village_nutrient_classifications.csv",
                mime="text/csv",
                key="download_village_classifications_v2"
            )
            if "source_url" in view.columns:
                urls = sorted(u for u in view["source_url"].dropna().astype(str).unique() if u.startswith(("http://", "https://")))
                if urls:
                    with st.expander("Source links"):
                        for url in urls[:30]:
                            st.markdown(f"- {url}")
    except Exception as exc:
        st.error("The selected state's data could not be loaded from Hugging Face.")
        st.code(str(exc))
        st.caption("The national dashboard and other pages remain available. Please retry shortly.")

# ============================================================
# FOOTER
# ============================================================

render_html(f"""
<div class="footer">
    Soil Intelligence India |
    National Soil Research Platform |
    Research Preview |
    {datetime.now().strftime("%d %B %Y")}
</div>
""")
