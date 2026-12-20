
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCE_FILE = ROOT_DIR / "config" / "sources.json"


def load_sources():
    """Load all registered research sources."""

    if not SOURCE_FILE.exists():
        return {"sources": []}

    with open(SOURCE_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_sources(data):
    """Save source registry."""

    with open(SOURCE_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)


def add_source(source):
    """Register a new research source."""

    data = load_sources()

    if any(s["source_id"] == source["source_id"]
           for s in data["sources"]):
        print("Source already exists.")
        return

    required = ["source_id", "name", "url", "source_type"]

    for field in required:
        if not source.get(field):
            raise ValueError(f"Missing required field: {field}")

    source.setdefault("collection_enabled", True)
    source.setdefault("last_checked", None)

    data["sources"].append(source)
    save_sources(data)

    print(f"Registered: {source['name']}")


def get_active_sources():
    """Return sources enabled for collection."""

    data = load_sources()

    return [
        source for source in data["sources"]
        if source.get("collection_enabled", False)
    ]


def display_sources():
    """Display registered sources."""

    sources = load_sources()["sources"]

    for source in sources:
        print("-" * 55)
        print("ID:", source["source_id"])
        print("Name:", source["name"])
        print("URL:", source["url"])
        print("Category:", source.get("category", []))
        print("Enabled:", source.get("collection_enabled"))


if __name__ == "__main__":
    display_sources()
