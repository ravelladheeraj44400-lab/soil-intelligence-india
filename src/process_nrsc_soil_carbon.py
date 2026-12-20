"""
Process the two official NRSC/Bhuvan Indian Soil Carbon ASCII rasters.

Expected input files:
  data/raw/nices_isd_mscd_organic.zip
  data/raw/nices_isd_mscd_inorganic.zip

Outputs:
  data/processed/nrsc_soil_carbon/nrsc_soil_carbon_grid.csv
  data/processed/nrsc_soil_carbon/nrsc_soil_carbon_metadata.json
  data/processed/nrsc_soil_carbon/organic_carbon.tif      (if rasterio is installed)
  data/processed/nrsc_soil_carbon/inorganic_carbon.tif   (if rasterio is installed)

IMPORTANT:
The NRSC XML describes carbon density in kg/m², while each XLSX specification
labels the data units as "Mean Area". This script therefore preserves raw
values and labels their unit as "unresolved_from_source_metadata". It does
not silently convert values or claim the combined raw sum is a verified
carbon-stock measurement.
"""

from __future__ import annotations

import csv
import json
import math
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "nrsc_soil_carbon"

ORGANIC_ZIP = RAW / "nices_isd_mscd_organic.zip"
INORGANIC_ZIP = RAW / "nices_isd_mscd_inorganic.zip"

# Custom Albers Conical Equal Area CRS from the supplied .prj files.
SOURCE_CRS = CRS.from_proj4(
    "+proj=aea +lat_1=28 +lat_2=12 +lat_0=20 +lon_0=78 "
    "+x_0=2000000 +y_0=2000000 +datum=WGS84 +units=m +no_defs"
)
TO_WGS84 = Transformer.from_crs(SOURCE_CRS, CRS.from_epsg(4326), always_xy=True)


def read_ascii_from_zip(zip_path: Path, expected_ascii_name: str):
    if not zip_path.exists():
        raise FileNotFoundError(
            f"Missing input ZIP: {zip_path}\n"
            "Copy both downloaded ZIP files into the project's data/raw folder."
        )

    with zipfile.ZipFile(zip_path) as zf:
        matches = [
            name for name in zf.namelist()
            if Path(name).name.lower() == expected_ascii_name.lower()
        ]
        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one {expected_ascii_name} in {zip_path.name}; "
                f"found {matches}"
            )
        with zf.open(matches[0]) as f:
            header = {}
            for _ in range(6):
                line = f.readline().decode("ascii").strip().split()
                if len(line) < 2:
                    raise ValueError(f"Invalid ASCII grid header in {zip_path.name}")
                header[line[0].lower()] = float(line[1])
            data = np.loadtxt(f, dtype=np.float64)

    required = {"ncols", "nrows", "xllcorner", "yllcorner", "cellsize", "nodata_value"}
    missing = required - set(header)
    if missing:
        raise ValueError(f"Missing ASCII grid header fields: {sorted(missing)}")

    if data.shape != (int(header["nrows"]), int(header["ncols"])):
        raise ValueError(
            f"Raster shape {data.shape} does not match header "
            f"{int(header['nrows'])} x {int(header['ncols'])}"
        )
    return header, data


def stats(array, nodata):
    valid = array != nodata
    values = array[valid]
    return {
        "valid_cells": int(values.size),
        "nodata_cells": int((~valid).sum()),
        "minimum_raw_value": float(values.min()),
        "maximum_raw_value": float(values.max()),
        "mean_raw_value": float(values.mean()),
        "median_raw_value": float(np.median(values)),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    oh, organic = read_ascii_from_zip(ORGANIC_ZIP, "meantocd.asc")
    ih, inorganic = read_ascii_from_zip(INORGANIC_ZIP, "meanticd.asc")

    # Ensure both layers describe exactly the same grid before cell-wise pairing.
    grid_keys = ("ncols", "nrows", "xllcorner", "yllcorner", "cellsize", "nodata_value")
    differences = {
        key: (oh[key], ih[key]) for key in grid_keys if oh[key] != ih[key]
    }
    if differences:
        raise ValueError(f"Organic and inorganic grids do not match: {differences}")
    if organic.shape != inorganic.shape:
        raise ValueError("Organic and inorganic raster array dimensions differ.")

    nodata = oh["nodata_value"]
    valid_o = organic != nodata
    valid_i = inorganic != nodata
    both_valid = valid_o & valid_i

    if not np.array_equal(valid_o, valid_i):
        print("WARNING: NoData masks differ. Combined raw value will be blank unless both cells are valid.")

    nrows, ncols = organic.shape
    cell = oh["cellsize"]
    xll = oh["xllcorner"]
    yll = oh["yllcorner"]

    # ASCII grids are stored north-to-south. Coordinates below are cell centres.
    row_idx, col_idx = np.where(both_valid)
    x = xll + (col_idx + 0.5) * cell
    y = yll + (nrows - row_idx - 0.5) * cell
    lon, lat = TO_WGS84.transform(x, y)

    org_vals = organic[row_idx, col_idx]
    inorg_vals = inorganic[row_idx, col_idx]
    total_raw = org_vals + inorg_vals

    csv_path = OUT / "nrsc_soil_carbon_grid.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "grid_row_from_north", "grid_column_from_west",
            "projected_x_m", "projected_y_m", "longitude", "latitude",
            "organic_carbon_raw", "inorganic_carbon_raw", "combined_carbon_raw",
            "unit_status", "source_dataset",
        ])
        for k in range(len(row_idx)):
            writer.writerow([
                int(row_idx[k]), int(col_idx[k]),
                round(float(x[k]), 3), round(float(y[k]), 3),
                round(float(lon[k]), 8), round(float(lat[k]), 8),
                float(org_vals[k]), float(inorg_vals[k]), float(total_raw[k]),
                "unresolved_from_source_metadata",
                "NRSC (2016) Indian Soil Carbon Dataset",
            ])

    metadata = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "NRSC (2016) Indian Soil Carbon Dataset",
        "citation": "NRSC (2016) Indian Soil Carbon Data set. NICES/DS(L)/SC/2014/Jan2016.",
        "source_observation_period": {
            "start": "2008-09-01",
            "end": "2012-05-31",
        },
        "grid": {
            "columns": int(oh["ncols"]),
            "rows": int(oh["nrows"]),
            "cell_size_m": float(cell),
            "lower_left_x_m": float(xll),
            "lower_left_y_m": float(yll),
            "nodata_value": float(nodata),
            "cell_coordinate_rule": "cell centre",
        },
        "crs": {
            "name": "Albers Conical Equal Area",
            "datum": "WGS84",
            "standard_parallel_1": 28,
            "standard_parallel_2": 12,
            "central_meridian": 78,
            "latitude_of_origin": 20,
            "false_easting_m": 2000000,
            "false_northing_m": 2000000,
            "units": "metres",
            "derived_proj4": SOURCE_CRS.to_proj4(),
        },
        "value_interpretation": {
            "xml_description": "Mean soil organic and inorganic carbon densities (kg/m^2)",
            "xlsx_data_units": "Mean Area",
            "xlsx_data_type": "32 Bit Integer (Maximum value: 10000)",
            "status": "UNRESOLVED: source XML and XLSX use inconsistent unit descriptions.",
            "policy": "Raw raster values are preserved; no scaling or unit conversion is applied.",
            "combined_carbon_raw": "Arithmetic sum of the two raw raster values at cells valid in both layers; not yet a verified physical carbon-density value.",
        },
        "organic_layer": {
            "file_in_zip": "meantocd.asc",
            **stats(organic, nodata),
        },
        "inorganic_layer": {
            "file_in_zip": "meanticd.asc",
            **stats(inorganic, nodata),
        },
        "paired_cells": int(both_valid.sum()),
        "csv_rows": int(both_valid.sum()),
        "limitations": [
            "This is a modelled national geospatial product, not a direct laboratory measurement at every grid cell.",
            "The product has 5 km grid resolution and must not be represented as village-level measured data.",
            "The supplied ZIPs do not contain the companion findia.asc, fwater.asc, furban.asc, latitude.asc or longitude.asc files listed in the XLSX specifications.",
            "Value units/scaling require clarification from NRSC before physical interpretation or carbon-stock calculations.",
        ],
        "input_files": [ORGANIC_ZIP.name, INORGANIC_ZIP.name],
    }

    metadata_path = OUT / "nrsc_soil_carbon_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Optional GeoTIFF exports. The original ASCII files remain untouched.
    tif_status = "not_created_rasterio_not_installed"
    try:
        import rasterio
        from rasterio.transform import from_origin

        transform = from_origin(
            xll, yll + nrows * cell, cell, cell
        )
        for name, array in (
            ("organic_carbon", organic),
            ("inorganic_carbon", inorganic),
        ):
            tif = OUT / f"{name}.tif"
            with rasterio.open(
                tif, "w", driver="GTiff",
                height=nrows, width=ncols, count=1,
                dtype="float32", crs=SOURCE_CRS,
                transform=transform, nodata=nodata,
                compress="deflate",
            ) as dst:
                dst.write(array.astype("float32"), 1)
        tif_status = "created"
    except ImportError:
        pass

    print("\nNRSC SOIL CARBON PROCESSING COMPLETE")
    print("------------------------------------")
    print(f"Organic valid cells:   {metadata['organic_layer']['valid_cells']:,}")
    print(f"Inorganic valid cells: {metadata['inorganic_layer']['valid_cells']:,}")
    print(f"Paired valid cells:    {metadata['paired_cells']:,}")
    print(f"Grid:                  {ncols} columns x {nrows} rows")
    print(f"Cell size:             {cell:,.0f} metres")
    print(f"CSV:                   {csv_path}")
    print(f"Metadata:              {metadata_path}")
    print(f"GeoTIFF:               {tif_status}")
    print("\nIMPORTANT: Raw values are preserved. Units/scaling remain flagged")
    print("for NRSC clarification; combined raw values are not labelled kg/m².")


if __name__ == "__main__":
    main()
