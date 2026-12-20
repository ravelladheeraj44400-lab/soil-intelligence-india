import json
import re
import hashlib
import shutil

from pathlib import Path
from datetime import datetime, timezone


# ============================================================
# SOIL INTELLIGENCE INDIA
# STRUCTURED KNOWLEDGE EXTRACTOR - VERSION 2.1
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    PROJECT_ROOT / "data" / "processed"
    / "CEEW_SOIL_REPORT_1_cleaned.json"
)

OUTPUT_FILE = (
    PROJECT_ROOT / "data" / "processed"
    / "CEEW_SOIL_KNOWLEDGE_RECORDS.json"
)

SOURCE_NAME = "Council on Energy, Environment and Water (CEEW)"

SOURCE_URL = (
    "https://www.ceew.in/publications/"
    "how-can-india-scale-sustainable-soil-practices-and-health-management-system"
)

PDF_URL = (
    "https://www.ceew.in/sites/default/files/"
    "ceewgizfinal-healthy-soils-roadmap.pdf"
)

DATASET_VERSION = "2.1"


# ============================================================
# AGENCY DICTIONARY
# ============================================================

AGENCIES = {
    "Indian Council of Agricultural Research": [
        "Indian Council of Agricultural Research", "ICAR"
    ],
    "Indian Institute of Soil Science": [
        "Indian Institute of Soil Science", "IISS"
    ],
    "National Bureau of Soil Survey and Land Use Planning": [
        "National Bureau of Soil Survey and Land Use Planning",
        "NBSS-LUP", "NBSS LUP"
    ],
    "Soil Survey of India": ["Soil Survey of India"],
    "Indian Space Research Organisation": [
        "Indian Space Research Organisation", "ISRO"
    ],
    "Ministry of Agriculture and Farmers Welfare": [
        "Ministry of Agriculture and Farmers' Welfare",
        "Ministry of Agriculture and Farmers Welfare", "MoAFW"
    ],
    "Ministry of Jal Shakti": ["Ministry of Jal Shakti", "MoJS"],
    "Ministry of Environment, Forest and Climate Change": [
        "Ministry of Environment, Forest and Climate Change",
        "Ministry of Environment, Forest, and Climate Change", "MoEFCC"
    ],
    "Ministry of Rural Development": [
        "Ministry of Rural Development", "MoRD"
    ],
    "Ministry of Statistics and Programme Implementation": [
        "Ministry of Statistics and Programme Implementation", "MoSPI"
    ],
    "Ministry of Tribal Affairs": ["Ministry of Tribal Affairs"],
    "Ministry of Panchayati Raj": ["Ministry of Panchayati Raj"],
    "Agriculture Technology Management Agency": [
        "Agriculture Technology Management Agency", "ATMA"
    ],
    "Krishi Vigyan Kendra": [
        "Krishi Vigyan Kendras", "Krishi Vigyan Kendra", "KVKs", "KVK"
    ],
    "State Agricultural Universities": [
        "State Agricultural Universities", "SAUs"
    ],
    "National Institute of Agricultural Extension Management": [
        "National Institute of Agricultural Extension Management",
        "MANAGE"
    ],
    "Ministry of Chemicals and Fertilisers": [
        "Ministry of Chemicals and Fertilisers",
        "Ministry of Chemicals and Fertilizers", "MoCF"
    ],
    "Ministry of New and Renewable Energy": [
        "Ministry of New and Renewable Energy"
    ],
    "Ministry of Mines": ["Ministry of Mines"],
    "Ministry of Corporate Affairs": ["Ministry of Corporate Affairs"],
    "Ministry of Education": ["Ministry of Education"],
    "Ministry of Micro, Small and Medium Enterprises": [
        "Ministry of Micro, Small and Medium Enterprises"
    ],
    "Ministry of Labour and Employment": [
        "Ministry of Labour and Employment"
    ],
    "Ministry of Animal Husbandry, Dairying and Fisheries": [
        "Ministry of Animal Husbandry, Dairying and Fisheries"
    ],
    "Ministry of Health and Family Welfare": [
        "Ministry of Health and Family Welfare"
    ],
    "Food Corporation of India": ["Food Corporation of India", "FCI"],
    "Bureau of Energy Efficiency": ["Bureau of Energy Efficiency"],
    "National Institute of Rural Development and Panchayati Raj": [
        "National Institute of Rural Development and Panchayati Raj"
    ],
}


# ============================================================
# INDIAN STATES AND UNION TERRITORIES
# ============================================================

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar",
    "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh",
    "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh",
    "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand",
    "West Bengal", "Andaman and Nicobar Islands", "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry"
]


# ============================================================
# SOIL HEALTH KEYWORDS
# ============================================================

SOIL_HEALTH_KEYWORDS = [
    "soil health", "soil fertility", "soil degradation",
    "soil organic carbon", "soil organic matter", "soil management",
    "soil testing", "soil conservation", "soil moisture",
    "soil quality", "soil nutrients", "land degradation",
    "soil biodiversity", "soil organic", "soil erosion",
    "soil structure", "soil carbon", "soil restoration"
]


AGENCY_CONTEXT_TERMS = [
    "stakeholder", "stakeholders", "responsibility", "responsibilities",
    "role", "roles", "department", "ministry", "agency", "institution",
    "organisation", "organization", "implemented", "implementation",
    "established", "operates", "operational", "mandate", "mandated"
]


# ============================================================
# GENERAL HELPERS
# ============================================================

def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)


def normalize_text(value):
    value = str(value or "")

    value = value.replace("\u00ad", "")
    value = value.replace("\ufb01", "fi").replace("\ufb02", "fl")

    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\s*\n\s*", "\n", value)

    return value.strip()


def create_record_id(record_type, page_number, text):
    raw = f"{record_type}|{page_number}|{normalize_text(text).lower()}"

    digest = hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()[:16]

    return f"{record_type.upper()}_{digest}"


def get_source_metadata(data):
    source = (
        data.get("source", {})
        if isinstance(data.get("source"), dict)
        else {}
    )

    return {
        "source_name": source.get("source_name", SOURCE_NAME),
        "source_url": source.get("source_url", SOURCE_URL),
        "document_url": source.get("document_url", PDF_URL),

        "document_name": data.get(
            "document_name",
            source.get("document_name", "CEEW_SOIL_REPORT_1.pdf")
        ),

        "collection_date": (
            data.get("collection_timestamp")
            or source.get("collection_date")
        ),

        "last_verified_date": source.get("last_verified_date"),
        "source_type": source.get("source_type", "research_report"),
        "publication_year": source.get("publication_year", 2024)
    }


def remove_obvious_page_footer_lines(text, page_number):
    """Remove only a standalone numeric line matching the PDF page number."""

    kept = []

    for line in text.splitlines():
        stripped = line.strip()

        if page_number is not None and stripped == str(page_number):
            continue

        kept.append(line)

    return "\n".join(kept)


def split_text_blocks(page_text, page_number=None):
    """
    Split on blank lines and bullet boundaries.
    Lines within a paragraph are joined to avoid PDF line-wrap fragments.
    """

    text = remove_obvious_page_footer_lines(
        normalize_text(page_text),
        page_number
    )

    raw_paragraphs = re.split(r"\n\s*\n+", text)

    blocks = []

    for paragraph in raw_paragraphs:

        lines = [
            line.strip()
            for line in paragraph.splitlines()
            if line.strip()
        ]

        current = []

        for line in lines:

            is_bullet = bool(re.match(
                r"^(?:[•●▪◦‣]|[-*]\s+|\d+[.)]\s+)",
                line
            ))

            if is_bullet and current:

                block = normalize_text(" ".join(current))

                if block:
                    blocks.append(block)

                current = [line]

            else:
                current.append(line)

        block = normalize_text(" ".join(current))

        if block:
            blocks.append(block)

    return blocks


def contains_keyword(text, keywords):
    lower = text.lower()

    return [
        word for word in keywords
        if word in lower
    ]


def looks_like_heading(block):

    if len(block) < 12:
        return True

    if block.endswith((".", "?", "!", ";")):
        return False

    words = block.split()

    if len(words) <= 7 and not re.search(
        r"\b(is|are|was|were|has|have|can|should|will|include|includes)\b",
        block,
        re.I
    ):
        return True

    return False# ============================================================
# PAGE-TYPE DETECTION
# ============================================================

def detect_page_type(page_text, page_number=None):

    text = normalize_text(page_text)
    lower = text.lower()

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    if not text or len(text) < 15:
        return "very_short_or_blank"

    if page_number == 1 and len(text) < 500:
        return "probable_cover_page"

    if re.search(r"\backnowledg(e)?ments?\b", lower):
        return "acknowledgements"

    if any(term in lower for term in (
        "list of abbreviations",
        "table of contents",
        "contents"
    )):
        return "contents_or_abbreviations"

    # Detect contents pages even if the heading is missing.

    numbered_heading_count = sum(
        1 for line in lines
        if re.match(
            r"^(?:\d+(?:\.\d+)*\.?\s+|[ivxlcdm]+\.\s+)",
            line,
            re.I
        )
    )

    page_number_ending_count = sum(
        1 for line in lines
        if re.search(r"\s\d{1,3}\s*$", line)
    )

    short_line_ratio = (
        sum(1 for line in lines if len(line) <= 100) / len(lines)
        if lines else 0
    )

    if (
        numbered_heading_count >= 5
        and page_number_ending_count >= 4
        and short_line_ratio >= 0.45
    ):
        return "probable_contents_page"

    # Detect abbreviation lists.

    abbreviation_lines = sum(
        1 for line in lines
        if re.match(r"^[A-Z][A-Z0-9&/-]{1,12}\s+.{3,}$", line)
    )

    if (
        len(lines) >= 8
        and abbreviation_lines / len(lines) >= 0.55
    ):
        return "probable_abbreviations_page"

    return "substantive_or_unclassified"


def is_contents_fragment(block):
    """Reject common table-of-contents fragments."""

    text = normalize_text(block)

    if not text:
        return True

    numbered_sections = len(re.findall(
        r"\b\d+(?:\.\d+)*\s+[A-Z][A-Za-z]",
        text
    ))

    trailing_page_numbers = len(re.findall(
        r"\b[A-Za-z)]\s+\d{1,3}(?=\s|$)",
        text
    ))

    if numbered_sections >= 3 and trailing_page_numbers >= 3:
        return True

    if re.search(
        r"\b(?:practices|soil health|soil management)\s+\d{1,3}\s*$",
        text,
        re.I
    ) and len(text) < 130:
        return True

    return False


# ============================================================
# EVIDENCE CLASSIFICATION
# ============================================================

def classify_evidence(text):

    lower = text.lower()

    if re.search(
        r"\b(recommend|recommendation|recommended|suggest|suggestion)\b",
        lower
    ):
        return "recommendation"

    if re.search(
        r"\b(proposed|proposes|proposal|could be|should be|needs to|must be)\b",
        lower
    ):
        return "proposal"

    if re.search(
        r"\b(estimated|estimate|approximately|projected|expected to|about \d)\b",
        lower
    ):
        return "estimate"

    if re.search(
        r"\b(found|reported|observed|measured|according to|data show|states that)\b",
        lower
    ):
        return "source_reported_statement"

    return "source_statement_unclassified"


def classify_agency_relationship(text):

    lower = text.lower()

    if re.search(
        r"\b(thank|thanks|acknowledge|acknowledgement|acknowledgment)\b",
        lower
    ):
        return "acknowledgement_only"

    if re.search(
        r"\b(proposed stakeholders?|potential stakeholders?)\b",
        lower
    ):
        return "proposed_stakeholder"

    if re.search(
        r"\b(recommend|recommendation|suggest|should|could support)\b",
        lower
    ):
        return "recommendation_or_suggestion"

    if re.search(
        r"\b(implemented|implements|implementing|operates|administers|responsible for|mandated to|established by)\b",
        lower
    ):
        return "possible_existing_role_claim"

    if re.search(
        r"\b(according to|data from|estimates? by|report by|published by|source:?)\b",
        lower
    ):
        return "cited_data_or_information_source"

    return "general_mention"


# ============================================================
# MATCHING HELPERS
# ============================================================

def find_agencies(text):

    matches = []

    for canonical_name, aliases in AGENCIES.items():

        found_aliases = []

        for alias in sorted(aliases, key=len, reverse=True):

            pattern = (
                r"(?<!\w)"
                + re.escape(alias)
                + r"(?!\w)"
            )

            if re.search(pattern, text, flags=re.IGNORECASE):
                found_aliases.append(alias)

        if found_aliases:

            matches.append({
                "agency_name": canonical_name,
                "matched_name": found_aliases[0]
            })

    return matches


def find_states(text):
    """
    Return explicit state/UT names only.

    Delhi alone is excluded because it commonly refers to
    New Delhi or a consultation city.

    Delhi is included only when NCT wording is explicit.
    """

    found = []

    for state in sorted(INDIAN_STATES, key=len, reverse=True):

        if state == "Delhi":
            continue

        pattern = (
            r"(?<!\w)"
            + re.escape(state)
            + r"(?!\w)"
        )

        if re.search(pattern, text, flags=re.IGNORECASE):
            found.append(state)

    if re.search(
        r"\b(?:NCT\s+of\s+Delhi|National Capital Territory of Delhi|"
        r"Delhi\s+\(NCT\))\b",
        text,
        flags=re.IGNORECASE
    ):
        found.append("Delhi")

    return list(dict.fromkeys(found))


# ============================================================
# 1. AGENCY RECORDS
# ============================================================

def extract_agency_records(pages, source_metadata):

    records = []
    seen = set()
    page_types = []

    for page in pages:

        page_number = page.get("page_number")
        page_text = page.get("text", "")

        page_type = detect_page_type(
            page_text,
            page_number
        )

        page_types.append({
            "page_number": page_number,
            "page_type": page_type
        })

        if page_type in (
            "very_short_or_blank",
            "probable_cover_page",
            "contents_or_abbreviations",
            "probable_contents_page",
            "probable_abbreviations_page"
        ):
            continue

        for block in split_text_blocks(page_text, page_number):

            matches = find_agencies(block)

            if not matches:
                continue

            relationship = classify_agency_relationship(block)

            context_keywords = [
                term
                for term in AGENCY_CONTEXT_TERMS
                if term in block.lower()
            ]

            for match in matches:

                unique_key = (
                    match["agency_name"],
                    page_number,
                    block.lower()
                )

                if unique_key in seen:
                    continue

                seen.add(unique_key)

                is_acknowledgement = (
                    relationship == "acknowledgement_only"
                )

                records.append({

                    "record_id": create_record_id(
                        "agency",
                        page_number,
                        match["agency_name"] + "|" + block
                    ),

                    "record_type": "agency_mention",

                    "agency_name": match["agency_name"],
                    "matched_name": match["matched_name"],

                    "country": "India",

                    "relationship_type": relationship,

                    "agency_directory_eligible": not is_acknowledgement,

                    "directory_eligibility_reason": (
                        "Acknowledgement does not establish an agency role."
                        if is_acknowledgement
                        else
                        "Candidate mention; role still requires verification."
                    ),

                    "context_keywords": context_keywords,

                    "source_statement": block,

                    "page_number": page_number,
                    "page_type": page_type,

                    "evidence_type": classify_evidence(block),

                    "verification_status": "requires_manual_verification",

                    "role_is_verified": False,

                    "source": source_metadata
                })

    return records, page_types# ============================================================
# 2. GEOGRAPHY RECORDS
# ============================================================

def extract_geography_records(pages, source_metadata):

    records = []
    seen = set()
    page_types = []

    for page in pages:

        page_number = page.get("page_number")
        page_text = page.get("text", "")

        page_type = detect_page_type(
            page_text,
            page_number
        )

        page_types.append({
            "page_number": page_number,
            "page_type": page_type
        })

        if page_type in (
            "very_short_or_blank",
            "probable_cover_page",
            "contents_or_abbreviations",
            "probable_contents_page",
            "probable_abbreviations_page",
            "acknowledgements"
        ):
            continue

        for block in split_text_blocks(page_text, page_number):

            states = find_states(block)

            if not states:
                continue

            soil_topics = contains_keyword(
                block,
                SOIL_HEALTH_KEYWORDS
            )

            for state in states:

                unique_key = (
                    state,
                    page_number,
                    block.lower()
                )

                if unique_key in seen:
                    continue

                seen.add(unique_key)

                records.append({

                    "record_id": create_record_id(
                        "geography",
                        page_number,
                        state + "|" + block
                    ),

                    "record_type": "geography_mention",

                    "country": "India",

                    "state_or_union_territory": state,

                    "district": None,
                    "mandal_block_taluk": None,
                    "village": None,

                    "geography_level": "state_or_union_territory",

                    "source_statement": block,

                    "soil_related": bool(soil_topics),
                    "soil_topics": soil_topics,

                    "mapping_eligible": False,

                    "mapping_eligibility_reason": (
                        "A textual mention is not a georeferenced soil "
                        "measurement or verified administrative coverage record."
                    ),

                    "page_number": page_number,
                    "page_type": page_type,

                    "evidence_type": classify_evidence(block),

                    "verification_status": "requires_manual_verification",

                    "source": source_metadata
                })

    return records, page_types


# ============================================================
# 3. SOIL-HEALTH PARAGRAPH / BULLET RECORDS
# ============================================================

def extract_soil_health_records(pages, source_metadata):

    records = []
    seen = set()
    page_types = []

    for page in pages:

        page_number = page.get("page_number")
        page_text = page.get("text", "")

        page_type = detect_page_type(
            page_text,
            page_number
        )

        page_types.append({
            "page_number": page_number,
            "page_type": page_type
        })

        if page_type in (
            "very_short_or_blank",
            "probable_cover_page",
            "contents_or_abbreviations",
            "probable_contents_page",
            "probable_abbreviations_page",
            "acknowledgements"
        ):
            continue

        for block in split_text_blocks(page_text, page_number):

            topics = contains_keyword(
                block,
                SOIL_HEALTH_KEYWORDS
            )

            if not topics:
                continue

            if is_contents_fragment(block):
                continue

            flags = []

            if looks_like_heading(block):
                flags.append("possible_heading_or_fragment")

            if re.search(r"\b\d{1,3}\s+\d{1,3}\b", block):
                flags.append("possible_layout_number_interruption")

            if len(block) < 45:
                flags.append("short_statement_review")

            unique_key = (
                page_number,
                block.lower()
            )

            if unique_key in seen:
                continue

            seen.add(unique_key)

            records.append({

                "record_id": create_record_id(
                    "soil",
                    page_number,
                    block
                ),

                "record_type": "soil_health_statement",

                "topics": topics,

                "source_statement": block,

                "geography_keywords": contains_keyword(
                    block,
                    [
                        "state", "district", "mandal", "block",
                        "taluk", "taluka", "village",
                        "gram panchayat", "panchayat"
                    ]
                ),

                "page_number": page_number,
                "page_type": page_type,

                "evidence_type": classify_evidence(block),

                "quality_flags": flags,

                "verification_status": (
                    "requires_manual_review"
                    if flags
                    else
                    "unreviewed"
                ),

                "source": source_metadata
            })

    return records, page_types


# ============================================================
# MAIN
# ============================================================

def main():

    print("\n==============================================")
    print("          SOIL INTELLIGENCE INDIA")
    print("       KNOWLEDGE EXTRACTION VERSION 2.1")
    print("==============================================\n")

    data = load_json(INPUT_FILE)

    pages = data.get("pages", [])

    if not pages:
        raise ValueError(
            "No page records found. Expected a 'pages' list "
            "in CEEW_SOIL_REPORT_1_cleaned.json."
        )

    source_metadata = get_source_metadata(data)

    print("Cleaned report loaded.")
    print("Pages available:", len(pages))

    print("\nExtracting agency records...")

    agency_records, agency_page_types = extract_agency_records(
        pages,
        source_metadata
    )

    print("Agency records:", len(agency_records))

    print("\nExtracting geography mentions...")

    geography_records, geography_page_types = extract_geography_records(
        pages,
        source_metadata
    )

    print("Geography records:", len(geography_records))

    print("\nExtracting soil-health passages...")

    soil_records, soil_page_types = extract_soil_health_records(
        pages,
        source_metadata
    )

    print("Soil-health records:", len(soil_records))

    all_records = (
        agency_records
        + geography_records
        + soil_records
    )

    # Preserve the previous output before replacing it.

    if OUTPUT_FILE.exists():

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        backup_file = OUTPUT_FILE.with_name(
            f"CEEW_SOIL_KNOWLEDGE_RECORDS_backup_{timestamp}.json"
        )

        shutil.copy2(
            OUTPUT_FILE,
            backup_file
        )

        print("\nPrevious extraction backed up to:")
        print(backup_file)

    output = {

        "project": "Soil Intelligence India",

        "dataset_version": DATASET_VERSION,

        "generated_at": datetime.now(timezone.utc).isoformat(),

        "source": source_metadata,

        "extraction_method": {

            "version": DATASET_VERSION,

            "approach": (
                "Paragraph/bullet extraction with page-type detection, "
                "conservative classifications and manual-review flags."
            ),

            "limitations": [

                "Agency mentions do not prove an agency role.",

                "Acknowledgement-only mentions are excluded "
                "from the agency directory.",

                "State/UT mentions do not prove soil-health coverage.",

                "Delhi is included as an administrative geography "
                "only when NCT wording is explicit.",

                "District, block, mandal, taluk and village names "
                "are not inferred by this version.",

                "Page-type and evidence classifications are heuristic "
                "and require review.",

                "No record is considered verified solely because "
                "it was extracted."
            ]
        },

        "summary": {

            "pages_processed": len(pages),

            "agency_mentions": len(agency_records),

            "agency_directory_candidates": sum(
                1 for r in agency_records
                if r["agency_directory_eligible"]
            ),

            "acknowledgement_only_agency_mentions": sum(
                1 for r in agency_records
                if r["relationship_type"] == "acknowledgement_only"
            ),

            "geography_mentions": len(geography_records),

            "soil_health_statements": len(soil_records),

            "total_records": len(all_records),

            "page_type_audit": soil_page_types,

            "records_requiring_review": sum(
                1 for record in all_records
                if "requires_" in record.get(
                    "verification_status", ""
                )
            )
        },

        "records": all_records
    }

    save_json(
        OUTPUT_FILE,
        output
    )

    print("\n==============================================")
    print("KNOWLEDGE EXTRACTION V2.1 COMPLETED")
    print("==============================================")

    print("Total structured records:", len(all_records))

    print(
        "Agency directory candidates:",
        output["summary"]["agency_directory_candidates"]
    )

    print(
        "Acknowledgement-only agency mentions:",
        output["summary"]["acknowledgement_only_agency_mentions"]
    )

    print(
        "Records requiring review:",
        output["summary"]["records_requiring_review"]
    )

    print("\nOutput saved to:")
    print(OUTPUT_FILE)

    print("\nImportant: this is still a candidate dataset.")
    print("Review records before database ingestion.")


if __name__ == "__main__":
    main()