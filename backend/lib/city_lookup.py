# lib/city_lookup.py
"""
City name → pincode lookup with fuzzy matching.

Used by the WhatsApp bot to resolve a user's free-text city name
(e.g. "mumbai", "banglore", "dilli") into a representative pincode
for Jan Aushadhi Kendra proximity search via find_nearest_kendras().

Matching uses RapidFuzz token_sort_ratio with a 60% confidence floor
to tolerate common typos (Bangalore/Bengaluru, Calcutta/Kolkata, etc.).
"""
import logging
from rapidfuzz import process, fuzz

logger = logging.getLogger("prescriptiq.city_lookup")

# ---------------------------------------------------------------------------
# City centroids — representative pincode + canonical name per covered city.
# Multiple aliases per city handle common alternate spellings / local names.
# ---------------------------------------------------------------------------

_CITIES = [
    # --- Tier 1 / Mega Cities ---
    {
        "canonical": "Mumbai",
        "state": "Maharashtra",
        "pincode": "400001",
        "aliases": ["mumbai", "bombay", "bambai", "munbai", "mubmai"],
    },
    {
        "canonical": "New Delhi",
        "state": "Delhi",
        "pincode": "110001",
        "aliases": ["new delhi", "delhi", "dilli", "newdelhi", "nd", "nw delhi"],
    },
    {
        "canonical": "Bengaluru",
        "state": "Karnataka",
        "pincode": "560001",
        "aliases": ["bengaluru", "bangalore", "banglore", "blr", "bengaluru city"],
    },
    {
        "canonical": "Hyderabad",
        "state": "Telangana",
        "pincode": "500001",
        "aliases": ["hyderabad", "hyd", "hydrabad", "hyderabad city", "secunderabad"],
    },
    {
        "canonical": "Ahmedabad",
        "state": "Gujarat",
        "pincode": "380001",
        "aliases": ["ahmedabad", "amdavad", "ahmadabad", "ahemdabad", "ahd"],
    },
    {
        "canonical": "Chennai",
        "state": "Tamil Nadu",
        "pincode": "600001",
        "aliases": ["chennai", "madras", "chenai", "chinnai"],
    },
    {
        "canonical": "Kolkata",
        "state": "West Bengal",
        "pincode": "700001",
        "aliases": ["kolkata", "calcutta", "kolkatta", "calcuta", "cal", "kol", "howrah", "haora"],
    },
    {
        "canonical": "Pune",
        "state": "Maharashtra",
        "pincode": "411001",
        "aliases": ["pune", "poona", "puna", "puné"],
    },
    
    # --- Major Tier 2 & Industrial Hubs ---
    {
        "canonical": "Surat",
        "state": "Gujarat",
        "pincode": "395003",
        "aliases": ["surat", "soorat"],
    },
    {
        "canonical": "Jaipur",
        "state": "Rajasthan",
        "pincode": "302001",
        "aliases": ["jaipur", "jaipure", "pink city"],
    },
    {
        "canonical": "Lucknow",
        "state": "Uttar Pradesh",
        "pincode": "226001",
        "aliases": ["lucknow", "lakhanu", "lucnow", "lakhnau", "lko"],
    },
    {
        "canonical": "Kanpur",
        "state": "Uttar Pradesh",
        "pincode": "208001",
        "aliases": ["kanpur", "cawnpore", "knp"],
    },
    {
        "canonical": "Nagpur",
        "state": "Maharashtra",
        "pincode": "440001",
        "aliases": ["nagpur", "orange city"],
    },
    {
        "canonical": "Indore",
        "state": "Madhya Pradesh",
        "pincode": "452001",
        "aliases": ["indore", "indor"],
    },
    {
        "canonical": "Thane",
        "state": "Maharashtra",
        "pincode": "400601",
        "aliases": ["thane", "thana"],
    },
    {
        "canonical": "Bhopal",
        "state": "Madhya Pradesh",
        "pincode": "462001",
        "aliases": ["bhopal", "bopal"],
    },
    {
        "canonical": "Visakhapatnam",
        "state": "Andhra Pradesh",
        "pincode": "530001",
        "aliases": ["visakhapatnam", "vizag", "vishakapatnam", "vizagapatam"],
    },
    {
        "canonical": "Patna",
        "state": "Bihar",
        "pincode": "800001",
        "aliases": ["patna", "patliputra"],
    },
    {
        "canonical": "Vadodara",
        "state": "Gujarat",
        "pincode": "390001",
        "aliases": ["vadodara", "baroda"],
    },
    {
        "canonical": "Ghaziabad",
        "state": "Uttar Pradesh",
        "pincode": "201001",
        "aliases": ["ghaziabad", "gaziabad"],
    },
    {
        "canonical": "Ludhiana",
        "state": "Punjab",
        "pincode": "141001",
        "aliases": ["ludhiana", "ludhianah"],
    },
    {
        "canonical": "Coimbatore",
        "state": "Tamil Nadu",
        "pincode": "641001",
        "aliases": ["coimbatore", "kovai", "cbe"],
    },
    {
        "canonical": "Agra",
        "state": "Uttar Pradesh",
        "pincode": "282001",
        "aliases": ["agra"],
    },
    {
        "canonical": "Madurai",
        "state": "Tamil Nadu",
        "pincode": "625001",
        "aliases": ["madurai", "madura"],
    },
    {
        "canonical": "Nashik",
        "state": "Maharashtra",
        "pincode": "422001",
        "aliases": ["nashik", "nasik"],
    },
    {
        "canonical": "Faridabad",
        "state": "Haryana",
        "pincode": "121001",
        "aliases": ["faridabad"],
    },
    {
        "canonical": "Meerut",
        "state": "Uttar Pradesh",
        "pincode": "250001",
        "aliases": ["meerut", "merut"],
    },
    {
        "canonical": "Rajkot",
        "state": "Gujarat",
        "pincode": "360001",
        "aliases": ["rajkot"],
    },
    {
        "canonical": "Varanasi",
        "state": "Uttar Pradesh",
        "pincode": "221001",
        "aliases": ["varanasi", "banaras", "benares", "kashi"],
    },
    {
        "canonical": "Srinagar",
        "state": "Jammu and Kashmir",
        "pincode": "190001",
        "aliases": ["srinagar"],
    },
    {
        "canonical": "Amritsar",
        "state": "Punjab",
        "pincode": "143001",
        "aliases": ["amritsar", "ambarsar"],
    },
    {
        "canonical": "Navi Mumbai",
        "state": "Maharashtra",
        "pincode": "400703",
        "aliases": ["navi mumbai", "navimumbai", "new mumbai"],
    },
    {
        "canonical": "Ranchi",
        "state": "Jharkhand",
        "pincode": "834001",
        "aliases": ["ranchi"],
    },
    {
        "canonical": "Chandigarh",
        "state": "Chandigarh",
        "pincode": "160017",
        "aliases": ["chandigarh", "chd"],
    },
    {
        "canonical": "Gwalior",
        "state": "Madhya Pradesh",
        "pincode": "474001",
        "aliases": ["gwalior"],
    },
    {
        "canonical": "Vijayawada",
        "state": "Andhra Pradesh",
        "pincode": "520001",
        "aliases": ["vijayawada", "bezawada"],
    },
    {
        "canonical": "Jodhpur",
        "state": "Rajasthan",
        "pincode": "342001",
        "aliases": ["jodhpur"],
    },
    {
        "canonical": "Raipur",
        "state": "Chhattisgarh",
        "pincode": "492001",
        "aliases": ["raipur"],
    },
    {
        "canonical": "Kota",
        "state": "Rajasthan",
        "pincode": "324001",
        "aliases": ["kota"],
    },

    # --- Key Regional Capitals & Critical Hubs ---
    {
        "canonical": "Thiruvananthapuram",
        "state": "Kerala",
        "pincode": "695001",
        "aliases": ["thiruvananthapuram", "trivandrum", "tvm"],
    },
    {
        "canonical": "Kochi",
        "state": "Kerala",
        "pincode": "682011",
        "aliases": ["kochi", "cochin", "ernakulam"],
    },
    {
        "canonical": "Bhubaneswar",
        "state": "Odisha",
        "pincode": "751001",
        "aliases": ["bhubaneswar", "bhubaneshwar", "bbsr"],
    },
    {
        "canonical": "Guwahati",
        "state": "Assam",
        "pincode": "781001",
        "aliases": ["guwahati", "gauhati"],
    },
    {
        "canonical": "Dehradun",
        "state": "Uttarakhand",
        "pincode": "248001",
        "aliases": ["dehradun", "dehradun city"],
    },
    {
        "canonical": "Jammu",
        "state": "Jammu and Kashmir",
        "pincode": "180001",
        "aliases": ["jammu"],
    },
    {
        "canonical": "Panaji",
        "state": "Goa",
        "pincode": "403001",
        "aliases": ["panaji", "panjim", "goa city"],
    },
    {
        "canonical": "Puducherry",
        "state": "Puducherry",
        "pincode": "605001",
        "aliases": ["puducherry", "pondicherry", "pondy"],
    }
]

# Flat lookup structures built during initialization
_CITY_MAP: dict[str, dict] = {}
_ALL_ALIASES: list[str] = []

for _city in _CITIES:
    for _alias in _city["aliases"]:
        _clean_alias = _alias.strip().lower()
        if _clean_alias not in _CITY_MAP:
            _CITY_MAP[_clean_alias] = _city
            _ALL_ALIASES.append(_clean_alias)


def resolve_city(city_text: str) -> dict[str, str | int] | None:
    """
    Fuzzy-matches a user's free-text city input against all known city aliases.

    Args:
        city_text: Raw text from the user (e.g. "banglore", "vizag", "banaras")

    Returns:
        {
            "pincode":   str,   # representative pincode for kendra lookup
            "city":      str,   # canonical city name (e.g. "Bengaluru")
            "state":     str,
            "match_score": int  # 0–100
        }
        or None if no alias scores ≥ 60.
    """
    if not city_text or not city_text.strip():
        return None

    query = city_text.strip().lower()

    # 1. Exact alias hit (O(1) fast-path avoiding fuzzy calculation)
    if query in _CITY_MAP:
        city = _CITY_MAP[query]
        logger.info(f"[CityLookup] Exact match '{query}' → {city['canonical']}")
        return {
            "pincode": city["pincode"],
            "city": city["canonical"],
            "state": city["state"],
            "match_score": 100,
        }

    # 2. Fuzzy match across all aliases using rapidfuzz
    result = process.extractOne(
        query,
        _ALL_ALIASES,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=60,
    )
    
    if not result:
        logger.info(f"[CityLookup] No match for '{city_text}' (below threshold)")
        return None

    matched_alias, score, _ = result
    city = _CITY_MAP[matched_alias]
    
    logger.info(
        f"[CityLookup] Fuzzy '{city_text}' → '{matched_alias}' → {city['canonical']} "
        f"(score={int(score)})"
    )
    
    return {
        "pincode": city["pincode"],
        "city": city["canonical"],
        "state": city["state"],
        "match_score": int(score),
    }


def known_cities_list() -> str:
    """Returns a comma-separated string of canonical city names for user prompts."""
    return ", ".join(c["canonical"] for c in _CITIES)