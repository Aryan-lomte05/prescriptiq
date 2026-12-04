"""
Small, curated reference data and fixed patient-facing copy.

Everything here is either a public policy statement or a small curated list
that is labelled as such in the UI. Nothing is presented as more complete or
more official than it is.
"""
from __future__ import annotations

import json
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from urllib.parse import quote_plus

DATA = Path(__file__).resolve().parent.parent / "data"

# PMBI public procurement policy (janaushadhi.gov.in): suppliers must hold WHO-GMP
# certification and every batch is tested at NABL-accredited laboratories.
JA_QUALITY_NOTE = (
    "Jan Aushadhi medicines are bought by the Government of India (PMBI) only from "
    "WHO-GMP certified manufacturers, and each batch is tested in NABL-accredited labs "
    "before it reaches the Kendra."
)

KENDRA_LOCATOR_URL = "https://janaushadhi.gov.in/KendraDetails.aspx"
JA_HELPLINE = "1800-180-8080"


def kendra_search_url(place: str | None = None) -> str:
    """Free map search for nearby Kendras (no location data leaves the device)."""
    q = "Jan Aushadhi Kendra" + (f" near {place}" if place else " near me")
    return f"https://www.google.com/maps/search/{quote_plus(q)}"


@lru_cache(maxsize=1)
def _interactions() -> dict[frozenset, dict]:
    doc = json.loads((DATA / "known_interactions.json").read_text(encoding="utf-8"))
    return {frozenset((i["salt_a"].lower(), i["salt_b"].lower())): i for i in doc["interactions"]}


def check_interactions(salts: list[str]) -> dict:
    """Offline check against a small curated list. Never sends data anywhere."""
    uniq = sorted({s.lower().strip() for s in salts if s and s.strip()})
    found = []
    for a, b in combinations(uniq, 2):
        hit = _interactions().get(frozenset((a, b)))
        if hit:
            found.append({
                "salt_a": a, "salt_b": b, "severity": hit["severity"],
                "description": hit["description"], "source": hit["source"],
                "data_tier": "curated_reference",
            })
    return {
        "checked_pairs": len(uniq) * (len(uniq) - 1) // 2,
        "interactions_found": found,
        "unresolved_salts": [],
        "data_tier": "curated_reference",
        "methodology_note": (
            "Checked against a small curated list of well-known medicine combinations. "
            "This list is not complete — your pharmacist can check every combination."
        ),
    }
