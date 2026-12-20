#!/usr/bin/env python3
from pathlib import Path
from datetime import datetime
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "frontend" / "app.py"
MARKER = "TELANGANA_SOIL_ATLAS_INTEGRATION_V1"
CONFIG_ANCHOR = 'SOIL_MEASUREMENTS_DB = ROOT / "data" / "processed" / "soil_measurements.sqlite"'
DESIGN_ANCHOR = "# ============================================================\n# DESIGN"
MAP_END_ANCHOR = "# ============================================================\n# SOIL INTELLIGENCE SEARCH"

CONFIG_INSERT = '''
# Telangana Soil Atlas (Khammam district coverage only)
TELANGANA_ATLAS_DB = (
    ROOT / "data" / "raw" / "telangana_soil_atlas" /
    "telangana_soil_atlas.sqlite"
)
'''

HELPER_INSERT = r'''
# ============================================================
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
'''

PAGE_INSERT = r'''
    # ========================================================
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

        atlas_features, atlas_total = load_telangana_atlas_features(
            str(TELANGANA_ATLAS_DB), atlas_district, atlas_mandal,
            atlas_village, atlas_soil_type, limit=2500
        )
        st.write(f"Matching features: **{atlas_total:,}**")
        if atlas_total > 2500:
            st.caption("Map displays the first 2,500 matching polygons for performance. Narrow filters to inspect a smaller area.")

        if atlas_features:
            try:
                import pydeck as pdk
                geojson = {"type": "FeatureCollection", "features": atlas_features}
                layer = pdk.Layer(
                    "GeoJsonLayer", data=geojson, opacity=0.72,
                    stroked=True, filled=True, extruded=False,
                    get_fill_color=[75, 145, 92, 150],
                    get_line_color=[27, 77, 48, 220],
                    get_line_width=1, line_width_min_pixels=1,
                    pickable=True, auto_highlight=True
                )
                deck = pdk.Deck(
                    layers=[layer],
                    initial_view_state=pdk.ViewState(
                        latitude=17.08, longitude=80.18, zoom=10, pitch=0
                    ),
                    tooltip={
                        "html": (
                            "<b>{Village}</b><br/>Mandal: {Mandal}<br/>"
                            "District: {District}<br/>Soil type: {Soil_Type}<br/>"
                            "Soil description: {Soil_Descr}<br/>"
                            "Land capability: {Land_capab}<br/>Rock type: {ROCK_TYPE}"
                        ),
                        "style": {"backgroundColor": "#173f2b", "color": "white"}
                    },
                    map_style=None
                )
                st.pydeck_chart(deck, width="stretch")
            except ImportError:
                st.warning("PyDeck is required for polygon rendering. Install with: py -m pip install pydeck")
            except Exception as exc:
                st.error(f"Polygon map could not be rendered: {exc}")

            table_rows = [{
                "FID": f["properties"]["FID"],
                "District": f["properties"]["District"],
                "Mandal": f["properties"]["Mandal"],
                "Village": f["properties"]["Village"],
                "Soil_Type": f["properties"]["Soil_Type"],
                "Soil_Descr": f["properties"]["Soil_Descr"],
                "Land_capab": f["properties"]["Land_capab"],
                "ROCK_TYPE": f["properties"]["ROCK_TYPE"],
                "Area": f["properties"]["Area"]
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
'''

def main():
    if not APP.exists():
        print(f"ERROR: app.py not found: {APP}")
        sys.exit(1)
    original = APP.read_text(encoding="utf-8")
    if MARKER in original:
        print("Integration already present. No changes made.")
        return
    anchors = [(CONFIG_ANCHOR, "configuration"), (DESIGN_ANCHOR, "design section"),
               (MAP_END_ANCHOR, "Soil Health Map end")]
    for anchor, label in anchors:
        if original.count(anchor) != 1:
            print(f"ERROR: Expected exactly one {label} anchor; found {original.count(anchor)}.")
            print("No changes made. Your app.py remains untouched.")
            sys.exit(2)

    helper = HELPER_INSERT.replace(
        "# TELANGANA SOIL ATLAS DATA ACCESS",
        f"# {MARKER}\n# TELANGANA SOIL ATLAS DATA ACCESS", 1
    )
    page = PAGE_INSERT.replace(
        "# TELANGANA SOIL ATLAS — KHAMMAM (SEPARATE DATA LAYER)",
        f"# {MARKER}\n    # TELANGANA SOIL ATLAS — KHAMMAM (SEPARATE DATA LAYER)", 1
    )
    updated = original.replace(CONFIG_ANCHOR, CONFIG_ANCHOR + "\n" + CONFIG_INSERT.rstrip(), 1)
    updated = updated.replace(DESIGN_ANCHOR, helper + "\n\n" + DESIGN_ANCHOR, 1)
    updated = updated.replace(MAP_END_ANCHOR, page + "\n\n" + MAP_END_ANCHOR, 1)
    if updated.count(MARKER) != 2:
        print("ERROR: Internal validation failed. No changes made.")
        sys.exit(3)
    try:
        compile(updated, str(APP), "exec")
    except SyntaxError as exc:
        print(f"ERROR: Generated app code failed syntax validation: {exc}")
        print("No changes made.")
        sys.exit(4)

    backup = APP.with_name("app.py.backup_before_telangana_atlas_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    backup.write_text(original, encoding="utf-8")
    APP.write_text(updated, encoding="utf-8")
    print("INTEGRATION SUCCESS")
    print(f"Updated app: {APP}")
    print(f"Backup: {backup}")
    print("Added Khammam-only polygon explorer inside the existing Soil Health Map page.")
    print("No database files were changed.")

if __name__ == "__main__":
    main()
