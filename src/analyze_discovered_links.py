
import json
import csv
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    ROOT / "data" / "processed" /
    "national_source_discovery.json"
)

OUTPUT_FILE = (
    ROOT / "data" / "processed" /
    "national_soil_link_candidates.csv"
)

KEYWORDS = {
    "soil": 10,
    "nutrient": 10,
    "fertility": 9,
    "ph": 8,
    "organic carbon": 10,
    "carbon": 7,
    "nitrogen": 9,
    "phosphorus": 9,
    "potassium": 9,
    "zinc": 8,
    "iron": 8,
    "sulphur": 8,
    "sulfur": 8,
    "micronutrient": 10,
    "soil health": 10,
    "soil map": 10,
    "soil erosion": 9,
    "land degradation": 8,
    "salinity": 8,
    "waterlogging": 7,
    "agriculture": 5,
    "geospatial": 7,
    "raster": 7,
    "shapefile": 8,
    "geojson": 8,
    "wms": 6,
    "wfs": 6,
    "dataset": 5,
    "api": 5,
    "download": 4
}


def main():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        report = json.load(file)

    results = report.get("results", [])

    candidates = {}

    for source in results:

        source_name = source.get("source_name", "Unknown")
        source_id = source.get("source_id", "")

        for link in source.get("discovered_links", []):

            url = link.get("url", "")
            label = link.get("label", "")
            file_format = link.get("format", "Unknown")

            searchable = f"{url} {label}".lower()

            score = 0
            matched = []

            for keyword, weight in KEYWORDS.items():

                if keyword in searchable:
                    score += weight
                    matched.append(keyword)

            if score == 0:
                continue

            if url not in candidates:

                candidates[url] = {
                    "source_id": source_id,
                    "source_name": source_name,
                    "label": label,
                    "url": url,
                    "format": file_format,
                    "priority_score": score,
                    "matched_keywords": matched,
                    "domain": urlparse(url).netloc
                }

            else:

                candidates[url]["priority_score"] = max(
                    candidates[url]["priority_score"],
                    score
                )

                candidates[url]["matched_keywords"] = sorted(
                    set(
                        candidates[url]["matched_keywords"]
                        + matched
                    )
                )

    ordered = sorted(
        candidates.values(),
        key=lambda item: item["priority_score"],
        reverse=True
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    fields = [
        "source_id",
        "source_name",
        "label",
        "url",
        "format",
        "priority_score",
        "matched_keywords",
        "domain"
    ]

    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()

        for item in ordered:

            row = item.copy()

            row["matched_keywords"] = ", ".join(
                row["matched_keywords"]
            )

            writer.writerow(row)

    print("=" * 60)
    print("NATIONAL SOIL LINK ANALYSIS")
    print("=" * 60)

    print("Total discovery links:",
          sum(len(x.get("discovered_links", [])) for x in results))

    print("Unique soil-related candidates:", len(ordered))

    print("Report saved:", OUTPUT_FILE)

    print("\nTOP 15 CANDIDATES")

    for item in ordered[:15]:

        print("\nScore:", item["priority_score"])
        print("Source:", item["source_name"])
        print("Label:", item["label"])
        print("Format:", item["format"])
        print("URL:", item["url"])


if __name__ == "__main__":
    main()
