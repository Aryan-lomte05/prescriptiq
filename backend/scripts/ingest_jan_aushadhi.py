#!/usr/bin/env python3
"""
scripts/ingest_jan_aushadhi.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Real Jan Aushadhi PMBJP Product List → PrescriptIQ data pipeline.

SOURCE: janaushadhi.gov.in/productportfolio/ProductmrpList
CSV format: "Sr No","Drug Code","Generic Name","Unit Size","MRP","Group Name"
Downloaded: 18 Jun 2026 (Product List_18_6_2026 @ 22_36_15.csv)

This script:
  1. Parses the official PMBJP CSV (2,439 entries)
  2. Filters out non-drug entries (surgical, MRP=0 consumables)
  3. Extracts salt name + strength + form from the Generic Name field
  4. Normalizes salt names using the salt_synonyms.json dictionary
  5. Parses unit size to extract units_per_strip (integer tablet/capsule count)
  6. Writes clean data/jan_aushadhi.json
  7. Upserts all rows into the SQLite database (data/prescriptiq.db)

Run:
  cd backend
  python scripts/ingest_jan_aushadhi.py --csv "C:/Users/Aryan/Downloads/Product List_18_6_2026 @ 22_36_15.csv"

Or for continuous re-ingestion (watches for new CSVs):
  python scripts/ingest_jan_aushadhi.py --watch --watch-dir "C:/Users/Aryan/Downloads"

After ingestion, call:
  python scripts/setup_db.py   (if DB doesn't exist yet)
  python scripts/ingest_jan_aushadhi.py --csv <path>
"""
import argparse
import csv
import json
import logging
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("prescriptiq.ingest_ja")

# Paths relative to backend/ directory
BACKEND_DIR = Path(__file__).parent.parent
DATA_DIR = BACKEND_DIR / "data"
DB_PATH = DATA_DIR / "prescriptiq.db"
JA_JSON_PATH = DATA_DIR / "jan_aushadhi.json"
SYNONYMS_PATH = DATA_DIR / "salt_synonyms.json"

SOURCE_VERSION = "PMBJP Catalog — Jun 2026 (janaushadhi.gov.in)"
SOURCE_DATE = "2026-06-18"
SOURCE_URL = "https://janaushadhi.gov.in/productportfolio/ProductmrpList"

# ---------------------------------------------------------------------------
# Groups that are pharmaceuticals (what we want to keep)
# Non-pharmaceutical groups (surgical, nutraceuticals we can't resolve) are excluded
# ---------------------------------------------------------------------------
EXCLUDED_GROUPS = {
    "Surgical & Medical Consumables",
    "Surgical &Medical Consumables",
    "surgical & medical consumables",
    "Medical Devices",
    "Nutraceuticals",
}

# Dosage form keywords to extract from Generic Name
FORM_PATTERNS = [
    (r"\btablets?\b", "tablet"),
    (r"\bcapsules?\b", "capsule"),
    (r"\bsoft\s+gelatin\s+capsules?\b", "capsule"),
    (r"\bdispersible\s+tablets?\b", "tablet"),
    (r"\bgastro-?resistant\s+tablets?\b", "tablet"),
    (r"\bmodified\s+release\s+tablets?\b", "tablet"),
    (r"\bextended\s+release\s+tablets?\b", "tablet"),
    (r"\bprolonged.?release\s+tablets?\b", "tablet"),
    (r"\benteric.?coated\s+tablets?\b", "tablet"),
    (r"\bsustained.?release\s+tablets?\b", "tablet"),
    (r"\bcapsules?\s+ip\b", "capsule"),
    (r"\binjection[s]?\b", "injection"),
    (r"\binfusion[s]?\b", "injection"),
    (r"\bsyrup[s]?\b", "syrup"),
    (r"\bsuspension[s]?\b", "suspension"),
    (r"\boral\s+suspension[s]?\b", "suspension"),
    (r"\bdrops?\b", "drops"),
    (r"\beye\s+drops?\b", "eye drops"),
    (r"\bnasal\s+(?:drops?|spray)\b", "nasal spray"),
    (r"\bcream[s]?\b", "cream"),
    (r"\bointment[s]?\b", "ointment"),
    (r"\bgel[s]?\b", "gel"),
    (r"\blotion[s]?\b", "lotion"),
    (r"\bpowder[s]?\b", "powder"),
    (r"\bsachet[s]?\b", "sachet"),
    (r"\brespule[s]?\b", "respule"),
    (r"\binhaler[s]?\b", "inhaler"),
    (r"\brotacap[s]?\b", "rotacap"),
    (r"\bshampoo[s]?\b", "shampoo"),
    (r"\bmouth\s*wash\b", "mouthwash"),
    (r"\bspray[s]?\b", "spray"),
    (r"\bgranules?\b", "granules"),
]

# Strength pattern — matches "500mg", "100 mg", "0.25 mcg", "5%", "1.16%w/w", "40 IU"
STRENGTH_PATTERN = re.compile(
    r"(\d+\.?\d*\s*(?:mg|mcg|g\b|ml\b|iu\b|%\s*w/w|%\s*w/v|%\s*v/v|%))",
    re.IGNORECASE
)

# Unit size → units_per_strip (parse "10's" → 10, "14's" → 14, etc.)
UNIT_SIZE_PATTERN = re.compile(r"(\d+)'?s?\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_salt_synonyms() -> dict:
    if not SYNONYMS_PATH.exists():
        return {}
    with open(SYNONYMS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "synonyms" in data:
        return {k.lower().strip(): v.lower().strip() for k, v in data["synonyms"].items()}
    return {k.lower().strip(): v.lower().strip() for k, v in data.items()}


def _normalize_salt(raw: str, synonyms: dict) -> str:
    key = raw.lower().strip()
    if key in synonyms:
        return synonyms[key]
    # Try stripping common suffixes
    for suffix in (" ip", " bp", " hcl", " hydrochloride", " trihydrate",
                   " sodium", " potassium", " calcium", " magnesium",
                   " phosphate", " maleate", " tartrate", " succinate",
                   " sulphate", " sulfate", " dihydrate", " monohydrate"):
        stripped = key.replace(suffix, "").strip()
        if stripped in synonyms:
            return synonyms[stripped]
    return key


def _extract_form(generic_name: str) -> str:
    """Extracts dosage form from Generic Name string."""
    lower = generic_name.lower()
    for pattern, form in FORM_PATTERNS:
        if re.search(pattern, lower):
            return form
    return "tablet"  # safe default for most JA entries


def _extract_strengths(generic_name: str) -> list[str]:
    """Extracts all strength values from Generic Name (handles combinations)."""
    return [m.strip() for m in STRENGTH_PATTERN.findall(generic_name)]


def _extract_primary_salt(generic_name: str) -> str:
    """
    Extracts the primary (first) salt name from the Generic Name field.
    Handles patterns like:
      "Metformin Hydrochloride Tablets IP 500mg" → "Metformin Hydrochloride"
      "Amoxycillin 500mg and Potassium Clavulanate 125mg Tablets IP" → "Amoxycillin"
    """
    name = generic_name.strip()

    # Remove dosage form suffixes from the end
    for pattern, _ in FORM_PATTERNS:
        name = re.sub(pattern, " ", name, flags=re.IGNORECASE)

    # Remove IP, BP, NF pharmacopoeia markers
    name = re.sub(r"\s+IP\b|\s+BP\b|\s+NF\b|\s+USP\b", " ", name, flags=re.IGNORECASE)

    # Remove all strength values
    name = STRENGTH_PATTERN.sub(" ", name)

    # Remove concentrations like "1% w/w"
    name = re.sub(r"\d+\.?\d*\s*%.*", " ", name)

    # Split on " and " or "&" for combination drugs — take first part
    parts = re.split(r"\s+and\s+|\s*&\s*|\s*\+\s*", name, flags=re.IGNORECASE)
    primary = parts[0].strip() if parts else name.strip()

    # Clean up trailing punctuation and extra whitespace
    primary = re.sub(r"[,\.\-]+$", "", primary).strip()
    primary = re.sub(r"\s+", " ", primary).strip()

    return primary


def _parse_unit_size(unit_size_str: str) -> int:
    """
    Parses unit size string to integer count of units per pack.
    "10's" → 10
    "14's" → 14
    "6's" → 6
    "1's" → 1
    "2 ml Vial" → 1 (non-tablet — return 1)
    "100 ml" → 1
    """
    m = UNIT_SIZE_PATTERN.search(unit_size_str)
    if m:
        val = int(m.group(1))
        # Sanity check: if value is unreasonably large, it's a volume not a count
        if val <= 200:
            return val
    return 1


def _is_pharmaceutical(row: dict) -> bool:
    """Returns True if this row is a pharmaceutical drug (not a device/consumable)."""
    group = row.get("Group Name", "").strip()
    mrp_str = row.get("MRP", "0").strip()

    # Skip excluded groups
    for excluded in EXCLUDED_GROUPS:
        if excluded.lower() in group.lower():
            return False

    # Skip MRP=0 items that aren't drugs
    try:
        mrp = float(mrp_str)
        if mrp == 0.0 and "Surgical" in group:
            return False
    except ValueError:
        pass

    return True


# ---------------------------------------------------------------------------
# Core parse → normalize
# ---------------------------------------------------------------------------

def parse_csv_row(row: dict, synonyms: dict) -> dict | None:
    """
    Converts one CSV row to a normalized jan_aushadhi entry dict.

    Returns None if the row should be skipped (non-pharmaceutical, invalid).
    """
    if not _is_pharmaceutical(row):
        return None

    drug_code = row.get("Drug Code", "").strip()
    generic_name = row.get("Generic Name", "").strip()
    unit_size_str = row.get("Unit Size", "").strip()
    mrp_str = row.get("MRP", "0").strip()
    group_name = row.get("Group Name", "").strip()

    if not generic_name or not drug_code:
        return None

    # Parse MRP — skip if not a valid positive number (MRP=0 allowed for some)
    try:
        mrp = float(mrp_str)
    except ValueError:
        logger.warning(f"[Ingest] Skipping drug_code={drug_code}: invalid MRP '{mrp_str}'")
        return None

    # Extract metadata
    form = _extract_form(generic_name)
    strengths = _extract_strengths(generic_name)
    primary_strength = strengths[0] if strengths else ""
    primary_salt = _extract_primary_salt(generic_name)
    salt_normalized = _normalize_salt(primary_salt, synonyms)
    units_per_strip = _parse_unit_size(unit_size_str)

    return {
        "drug_code": f"JA-{drug_code}",
        "generic_name": generic_name,
        "salt_name": primary_salt,
        "salt_normalized": salt_normalized,
        "strength": primary_strength,
        "all_strengths": strengths,       # For combination drugs
        "form": form,
        "mrp_per_strip": round(mrp, 2),
        "units_per_strip": units_per_strip,
        "unit_size_raw": unit_size_str,
        "group_name": group_name,
        "availability_status": "available" if mrp > 0 else "price_pending",
        "source": SOURCE_VERSION,
        "source_date": SOURCE_DATE,
        "source_url": SOURCE_URL,
    }


# ---------------------------------------------------------------------------
# Ingest pipeline
# ---------------------------------------------------------------------------

def ingest_csv(csv_path: str) -> list[dict]:
    """
    Reads the PMBJP CSV, normalizes every row, and returns a clean list of entries.
    """
    synonyms = _load_salt_synonyms()
    csv_path = Path(csv_path)

    if not csv_path.exists():
        logger.error(f"CSV file not found: {csv_path}")
        sys.exit(1)

    entries = []
    skipped = 0
    total = 0

    logger.info(f"[Ingest] Reading CSV: {csv_path}")

    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            entry = parse_csv_row(row, synonyms)
            if entry:
                entries.append(entry)
            else:
                skipped += 1

    logger.info(
        f"[Ingest] Parsed {total} rows → {len(entries)} pharmaceutical entries "
        f"({skipped} skipped — surgical/invalid)"
    )
    return entries


def write_json(entries: list[dict]):
    """Writes normalized entries to data/jan_aushadhi.json."""
    DATA_DIR.mkdir(exist_ok=True)
    payload = {
        "source": SOURCE_VERSION,
        "source_url": SOURCE_URL,
        "ingested_at": datetime.now(timezone.utc).isoformat(),
        "total_entries": len(entries),
        "jan_aushadhi": entries
    }
    with open(JA_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    logger.info(f"[Ingest] Written {len(entries)} entries → {JA_JSON_PATH}")


def upsert_sqlite(entries: list[dict]):
    """
    Upserts all entries into the jan_aushadhi table in prescriptiq.db.
    Creates the table if it doesn't exist (idempotent).
    """
    if not DB_PATH.exists():
        logger.warning(f"[Ingest] DB not found at {DB_PATH}. Run setup_db.py first.")
        logger.warning("[Ingest] Skipping SQLite upsert — JSON output is still valid.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    upserted = 0
    errors = 0

    for entry in entries:
        try:
            cursor.execute("""
            INSERT OR REPLACE INTO jan_aushadhi (
                drug_code, generic_name, salt_name, salt_normalized, strength,
                form, mrp_per_strip, units_per_strip, availability_status, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry["drug_code"],
                entry["generic_name"],
                entry["salt_name"],
                entry["salt_normalized"],
                entry["strength"],
                entry["form"],
                entry["mrp_per_strip"],
                entry["units_per_strip"],
                entry["availability_status"],
                entry["source"],
            ))
            upserted += 1
        except sqlite3.Error as e:
            logger.error(f"[Ingest] SQLite error for drug_code={entry['drug_code']}: {e}")
            errors += 1

    conn.commit()
    conn.close()

    logger.info(f"[Ingest] SQLite upsert: {upserted} rows inserted/updated, {errors} errors")


def print_coverage_stats(entries: list[dict]):
    """Prints judge-ready coverage statistics."""
    from collections import Counter
    groups = Counter(e["group_name"] for e in entries)
    forms = Counter(e["form"] for e in entries)
    with_mrp = sum(1 for e in entries if e["mrp_per_strip"] > 0)

    print("\n" + "="*60)
    print("JAN AUSHADHI COVERAGE STATS — PrescriptIQ")
    print("="*60)
    print(f"  Total pharmaceutical entries : {len(entries)}")
    print(f"  Entries with MRP > 0         : {with_mrp}")
    print(f"  Entries with MRP = 0 (pending): {len(entries) - with_mrp}")
    print(f"\n  Top therapeutic groups:")
    for group, count in groups.most_common(10):
        print(f"    {count:4d}  {group}")
    print(f"\n  Dosage forms:")
    for form, count in sorted(forms.items(), key=lambda x: -x[1]):
        print(f"    {count:4d}  {form}")
    print("="*60)
    print(f"  Source  : {SOURCE_VERSION}")
    print(f"  Date    : {SOURCE_DATE}")
    print(f"  URL     : {SOURCE_URL}")
    print("="*60 + "\n")


# ---------------------------------------------------------------------------
# Watch mode — continuous ingestion
# ---------------------------------------------------------------------------

def watch_directory(watch_dir: str):
    """
    Watches a directory for new Jan Aushadhi CSVs and auto-ingests them.
    Polls every 30 seconds. Tracks processed files to avoid duplicate ingestion.
    """
    watch_path = Path(watch_dir)
    processed = set()
    logger.info(f"[Watch] Watching {watch_path} for new Jan Aushadhi CSVs...")
    logger.info("[Watch] Pattern: files matching '*Product List*' or '*jan_aushadhi*'")
    logger.info("[Watch] Press Ctrl+C to stop.")

    while True:
        try:
            # Find matching CSVs
            candidates = list(watch_path.glob("*Product List*.csv")) + \
                         list(watch_path.glob("*jan_aushadhi*.csv")) + \
                         list(watch_path.glob("*PMBJP*.csv"))

            for csv_file in candidates:
                file_key = f"{csv_file.name}:{csv_file.stat().st_mtime}"
                if file_key not in processed:
                    logger.info(f"[Watch] New file detected: {csv_file.name}")
                    try:
                        run_ingestion(str(csv_file))
                        processed.add(file_key)
                        logger.info(f"[Watch] ✓ Ingested: {csv_file.name}")
                    except Exception as e:
                        logger.error(f"[Watch] Failed to ingest {csv_file.name}: {e}")

            time.sleep(30)

        except KeyboardInterrupt:
            logger.info("[Watch] Stopped.")
            break


def run_ingestion(csv_path: str):
    """Full ingestion pipeline: CSV → normalize → JSON + SQLite."""
    entries = ingest_csv(csv_path)
    if not entries:
        logger.error("[Ingest] No entries to write. Check CSV format.")
        sys.exit(1)
    write_json(entries)
    upsert_sqlite(entries)
    print_coverage_stats(entries)
    logger.info("[Ingest] ✓ Jan Aushadhi ingestion complete.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Ingest Jan Aushadhi PMBJP Product List CSV into PrescriptIQ data layer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # One-shot ingestion
  python scripts/ingest_jan_aushadhi.py --csv "C:/Users/Aryan/Downloads/Product List_18_6_2026 @ 22_36_15.csv"

  # Continuous watch mode (auto-ingest new downloads)
  python scripts/ingest_jan_aushadhi.py --watch --watch-dir "C:/Users/Aryan/Downloads"
        """
    )
    parser.add_argument(
        "--csv",
        type=str,
        help="Path to PMBJP Product List CSV file"
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Enable watch mode: continuously monitor watch-dir for new CSVs"
    )
    parser.add_argument(
        "--watch-dir",
        type=str,
        default=str(Path.home() / "Downloads"),
        help="Directory to watch for new CSVs (default: ~/Downloads)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse CSV and print stats without writing any files"
    )

    args = parser.parse_args()

    if args.watch:
        if args.csv:
            # Ingest the specified file first, then start watching
            run_ingestion(args.csv)
        watch_directory(args.watch_dir)
    elif args.csv:
        if args.dry_run:
            entries = ingest_csv(args.csv)
            print_coverage_stats(entries)
            logger.info("[Ingest] Dry run — no files written.")
        else:
            run_ingestion(args.csv)
    else:
        parser.print_help()
        print("\n⚠️  Provide --csv <path> to ingest a file, or --watch for continuous mode.")
        sys.exit(1)


if __name__ == "__main__":
    main()
