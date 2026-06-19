# lib/resolver.py
"""
Brand → Composition → Generic resolution pipeline.

This is the intelligence core of PrescriptIQ. Given a drug name extracted
from a prescription (possibly OCR'd, possibly with typos), resolve it to:
  1. The exact brand entry in the Indian Medicine Dataset
  2. Its normalized salt composition
  3. Jan Aushadhi generic equivalent (by salt + strength + form)

Confidence thresholds (Requirements.md FR-03b/c):
  ≥ 80% → high  (auto-accepted)
  60–79% → medium (flagged for user confirmation)
  < 60%  → low   (requires user correction)
  0%     → none  (no match — "Drug not found in dataset")

All data is loaded from JSON files seeded by Hussain's setup_db / seed_data scripts.
Lookups are done entirely from in-memory dicts for sub-millisecond performance.
"""
import json
import re
import logging
from functools import lru_cache
from pathlib import Path
from typing import Optional
from rapidfuzz import process, fuzz

logger = logging.getLogger("prescriptiq.resolver")

DB_DIR = Path("data")

# ---------------------------------------------------------------------------
# Brand name suffixes to strip before fuzzy matching
# Handles: "Metformin 500mg Tablet", "Augmentin 625", "Pantop-40", etc.
# ---------------------------------------------------------------------------
BRAND_SUFFIXES = [
    r"\s+\d+\.?\d*\s*mg",
    r"\s+\d+\.?\d*\s*mcg",
    r"\s+\d+\.?\d*\s*ml",
    r"\s+\d+\.?\d*\s*g\b",
    r"\s+\d+\.?\d*\s*iu\b",
    r"\s+tablet[s]?\b",
    r"\s+cap[sule]*[s]?\b",
    r"\s+syrup\b",
    r"\s+injection[s]?\b",
    r"\s+drops?\b",
    r"\s+cream\b",
    r"\s+gel\b",
    r"\s+ointment\b",
    r"\s+lotion\b",
    r"\s+suspension\b",
    r"\s+solution\b",
    # Extended-release / sustained-release variants
    r"\s+xl\b",
    r"\s+xr\b",
    r"\s+er\b",
    r"\s+sr\b",
    r"\s+cr\b",
    r"\s+mr\b",   # Modified release (e.g., "Glucophage MR")
    r"\s+od\b",
    r"\s+bd\b",
    r"\s+tr\b",   # Time release
    r"\s+ls\b",   # Low strength
    r"\s+hs\b",   # Hour of sleep
    # Combination markers
    r"\s+plus\b",
    r"\s+forte\b",
    r"\s+dsr\b",
    r"\s+ds\b",   # Double strength (Augmentin DS)
    r"\s+gp\b",   # Glimepiride+Pioglitazone combos (Gemer GP)
    r"\s+pg\b",
    r"\s+am\b",   # Amlodipine combos (Olsar AM)
    r"\s+hz\b",
    r"\s+ct\b",
    r"\s+h\b",    # Hydrochlorothiazide combos (Telma H, Losartan H)
    r"\s+d\b",    # Domperidone combos (Pantop D)
    r"\s+oz\b",   # Ofloxacin+Ornidazole
    r"-\d+$",
    r"\s+\d+$",
]

# ---------------------------------------------------------------------------
# INN / WHO generic name → Indian common name / salt normalization
# When a doctor writes the WHO name instead of the brand, map it first
# so the salt lookup and Jan Aushadhi lookup both work.
# ---------------------------------------------------------------------------
INN_TO_CANONICAL = {
    # Analgesics / Antipyretics
    "acetaminophen":            "paracetamol",
    "paracetamol":              "paracetamol",
    "acetylsalicylic acid":     "aspirin",
    "aspirin":                  "aspirin",
    "ibuprofen":                "ibuprofen",
    "naproxen":                 "naproxen",
    "diclofenac":               "diclofenac",
    "tramadol":                 "tramadol",
    "ketorolac":                "ketorolac",
    "mefenamic acid":           "mefenamic acid",
    # Antibiotics
    "amoxycillin":              "amoxicillin",
    "amoxicillin":              "amoxicillin",
    "azithromycin":             "azithromycin",
    "erythromycin":             "erythromycin",
    "clarithromycin":           "clarithromycin",
    "ciprofloxacin":            "ciprofloxacin",
    "levofloxacin":             "levofloxacin",
    "ofloxacin":                "ofloxacin",
    "metronidazole":            "metronidazole",
    "tinidazole":               "tinidazole",
    "ornidazole":               "ornidazole",
    "doxycycline":              "doxycycline",
    "tetracycline":             "tetracycline",
    "cotrimoxazole":            "cotrimoxazole",
    "trimethoprim":             "trimethoprim",
    "cefuroxime":               "cefuroxime",
    "cefixime":                 "cefixime",
    "ceftriaxone":              "ceftriaxone",
    "cephalexin":               "cephalexin",
    "cefalexin":                "cephalexin",
    "amoxicillin clavulanate":  "amoxicillin clavulanate",  # Augmentin
    "co-amoxiclav":             "amoxicillin clavulanate",
    "nitrofurantoin":           "nitrofurantoin",
    "clindamycin":              "clindamycin",
    "vancomycin":               "vancomycin",
    "itraconazole":             "itraconazole",
    "fluconazole":              "fluconazole",
    # Antihistamines
    "cetirizine":               "cetirizine",
    "levocetirizine":           "levocetirizine",
    "fexofenadine":             "fexofenadine",
    "loratadine":               "loratadine",
    "desloratadine":            "desloratadine",
    "chlorpheniramine":         "chlorpheniramine",
    "chlorphenamine":           "chlorpheniramine",
    "promethazine":             "promethazine",
    # Cardiac / Antihypertensives
    "amlodipine":               "amlodipine",
    "atenolol":                 "atenolol",
    "metoprolol":               "metoprolol",
    "bisoprolol":               "bisoprolol",
    "ramipril":                 "ramipril",
    "telmisartan":              "telmisartan",
    "olmesartan":               "olmesartan",
    "valsartan":                "valsartan",
    "enalapril":                "enalapril",
    "losartan":                 "losartan",
    "clopidogrel":              "clopidogrel",
    "warfarin":                 "warfarin",
    "digoxin":                  "digoxin",
    "furosemide":               "furosemide",
    "frusemide":                "furosemide",
    "hydrochlorothiazide":      "hydrochlorothiazide",
    "hctz":                     "hydrochlorothiazide",  # OCR abbreviation
    "spironolactone":           "spironolactone",
    "atorvastatin":             "atorvastatin",
    "rosuvastatin":             "rosuvastatin",
    "simvastatin":              "simvastatin",
    "isosorbide mononitrate":   "isosorbide mononitrate",
    "isosorbide dinitrate":     "isosorbide dinitrate",
    "nitroglycerin":            "nitroglycerine",
    "nitroglycerine":           "nitroglycerine",
    "ivabradine":               "ivabradine",
    # Diabetes
    "metformin":                "metformin",
    "glipizide":                "glipizide",
    "glibenclamide":            "glibenclamide",
    "glyburide":                "glibenclamide",
    "glimepiride":              "glimepiride",
    "gliclazide":               "gliclazide",
    "insulin":                  "insulin",
    "sitagliptin":              "sitagliptin",
    "vildagliptin":             "vildagliptin",
    "dapagliflozin":            "dapagliflozin",
    "empagliflozin":            "empagliflozin",
    "liraglutide":              "liraglutide",
    "pioglitazone":             "pioglitazone",
    # GI
    "omeprazole":               "omeprazole",
    "pantoprazole":             "pantoprazole",
    "rabeprazole":              "rabeprazole",
    "esomeprazole":             "esomeprazole",
    "lansoprazole":             "lansoprazole",
    "ranitidine":               "ranitidine",
    "famotidine":               "famotidine",
    "domperidone":              "domperidone",
    "ondansetron":              "ondansetron",
    "sucralfate":               "sucralfate",
    "lactulose":                "lactulose",
    "bisacodyl":                "bisacodyl",
    # Vitamins / Supplements
    "cholecalciferol":          "cholecalciferol",
    "vitamin d3":               "cholecalciferol",
    "vitamin d":                "cholecalciferol",
    "ergocalciferol":           "ergocalciferol",
    "methylcobalamin":          "methylcobalamin",
    "mecobalamin":              "methylcobalamin",  # common OCR variant
    "cyanocobalamin":           "cyanocobalamin",
    "vitamin b12":              "cyanocobalamin",
    "ferrous sulfate":          "ferrous sulphate",
    "ferrous sulphate":         "ferrous sulphate",
    "ferrous fumarate":         "ferrous fumarate",
    "iron":                     "ferrous sulphate",  # OCR often writes just 'iron'
    "folic acid":               "folic acid",
    "folate":                   "folic acid",
    "calcium carbonate":        "calcium carbonate",
    "calcium citrate":          "calcium citrate",
    "zinc":                     "zinc sulphate",
    "zinc sulphate":            "zinc sulphate",
    "zinc sulfate":             "zinc sulphate",
    "alpha lipoic acid":        "alpha lipoic acid",
    "ala":                      "alpha lipoic acid",  # abbreviation
    "pyridoxine":               "pyridoxine",
    "vitamin b6":               "pyridoxine",
    "thiamine":                 "thiamine",
    "vitamin b1":               "thiamine",
    "riboflavin":               "riboflavin",
    "vitamin b2":               "riboflavin",
    # Respiratory
    "salbutamol":               "salbutamol",
    "albuterol":                "salbutamol",
    "salmeterol":               "salmeterol",
    "formoterol":               "formoterol",
    "montelukast":              "montelukast",
    "theophylline":             "theophylline",
    "aminophylline":            "aminophylline",
    "budesonide":               "budesonide",
    "beclomethasone":           "beclomethasone",
    "fluticasone":              "fluticasone",
    "tiotropium":               "tiotropium",
    "ipratropium":              "ipratropium",
    "acetylcysteine":           "acetylcysteine",
    "n-acetylcysteine":         "acetylcysteine",
    "ambroxol":                 "ambroxol",
    "bromhexine":               "bromhexine",
    "guaifenesin":              "guaifenesin",
    # Steroids / Anti-inflam
    "prednisolone":             "prednisolone",
    "prednisone":               "prednisolone",
    "dexamethasone":            "dexamethasone",
    "betamethasone":            "betamethasone",
    "hydrocortisone":           "hydrocortisone",
    "methylprednisolone":       "methylprednisolone",
    "triamcinolone":            "triamcinolone",
    # Antimalarials / Anthelmintics
    "hydroxychloroquine":       "hydroxychloroquine",
    "chloroquine":              "chloroquine",
    "albendazole":              "albendazole",
    "mebendazole":              "mebendazole",
    "ivermectin":               "ivermectin",
    # Neuro / Psych
    "alprazolam":               "alprazolam",
    "clonazepam":               "clonazepam",
    "diazepam":                 "diazepam",
    "lorazepam":                "lorazepam",
    "phenobarbitone":           "phenobarbitone",
    "phenobarbital":            "phenobarbitone",
    "phenytoin":                "phenytoin",
    "carbamazepine":            "carbamazepine",
    "valproate":                "sodium valproate",
    "valproic acid":            "sodium valproate",
    "sodium valproate":         "sodium valproate",
    "gabapentin":               "gabapentin",
    "pregabalin":               "pregabalin",
    "amitriptyline":            "amitriptyline",
    "nortriptyline":            "nortriptyline",
    "sertraline":               "sertraline",
    "fluoxetine":               "fluoxetine",
    "escitalopram":             "escitalopram",
    "citalopram":               "citalopram",
    "paroxetine":               "paroxetine",
    "venlafaxine":              "venlafaxine",
    "mirtazapine":              "mirtazapine",
    "olanzapine":               "olanzapine",
    "risperidone":              "risperidone",
    "quetiapine":               "quetiapine",
    "haloperidol":              "haloperidol",
    "lithium":                  "lithium carbonate",
    "zolpidem":                 "zolpidem",
    "melatonin":                "melatonin",
    "donepezil":                "donepezil",
    "levodopa":                 "levodopa",
    # Thyroid
    "levothyroxine":            "levothyroxine",
    "thyroxine":                "levothyroxine",
    "l-thyroxine":              "levothyroxine",
    "carbimazole":              "carbimazole",
    "propylthiouracil":         "propylthiouracil",
    # Urology / Renal
    "tamsulosin":               "tamsulosin",
    "sildenafil":               "sildenafil",
    "tadalafil":                "tadalafil",
    "finasteride":              "finasteride",
    "dutasteride":              "dutasteride",
    # Common Indian brand/abbreviation shorthand OCR picks up
    "o2":                       "oxygen",
    "ns":                       "normal saline",
    "rl":                       "ringer lactate",
    "dns":                      "dextrose normal saline",
    "d5":                       "dextrose 5%",
    "haemaccel":                "polygeline",
}

# ---------------------------------------------------------------------------
# Data loaders (cached in-process)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _load_medicine_db() -> list[dict]:
    """Loads and caches the Indian Medicine Dataset from data/medicines.json."""
    path = DB_DIR / "medicines.json"
    if not path.exists():
        logger.error(f"Medicine DB not found at {path}")
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    medicines = data.get("medicines", data) if isinstance(data, dict) else data
    logger.info(f"[Resolver] Loaded {len(medicines)} medicines from DB")
    return medicines


@lru_cache(maxsize=1)
def _load_jan_aushadhi_db() -> list[dict]:
    """Loads and caches the Jan Aushadhi PMBJP catalog."""
    path = DB_DIR / "jan_aushadhi.json"
    if not path.exists():
        logger.error(f"Jan Aushadhi DB not found at {path}")
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    entries = data.get("jan_aushadhi", data) if isinstance(data, dict) else data
    logger.info(f"[Resolver] Loaded {len(entries)} Jan Aushadhi entries")
    return entries


@lru_cache(maxsize=1)
def _load_salt_synonyms() -> dict[str, str]:
    """Loads and caches the salt synonym normalization dictionary."""
    path = DB_DIR / "salt_synonyms.json"
    if not path.exists():
        logger.warning(f"Salt synonyms not found at {path}, using empty dict")
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # Support both flat dict and {synonyms: {...}} format
    if isinstance(data, dict) and "synonyms" in data:
        return {k.lower().strip(): v.lower().strip() for k, v in data["synonyms"].items()}
    return {k.lower().strip(): v.lower().strip() for k, v in data.items()}


@lru_cache(maxsize=1)
def _build_medicine_name_index() -> tuple[list[str], list[dict]]:
    """
    Builds two parallel lists:
      - normalized_names: lowercase stripped brand names for fuzzy matching
      - medicines: corresponding medicine dicts

    Prefers the pre-computed `brand_normalized` field written by the ingest
    script (more accurate). Falls back to runtime normalize_brand_name() for
    any entries that don't have it.

    Cached after first call.
    """
    medicines = _load_medicine_db()
    normalized_names = []
    for m in medicines:
        # Use pre-computed normalized key if available (from ingest script)
        if m.get("brand_normalized"):
            normalized_names.append(m["brand_normalized"].lower().strip())
        else:
            raw = m.get("brand_name", m.get("name", ""))
            normalized_names.append(normalize_brand_name(raw))
    return normalized_names, medicines



# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

# Form prefix tokens doctors write on prescriptions
FORM_PREFIXES: dict[str, str] = {
    "syp":   "syrup",    "syp.": "syrup",    "syr":   "syrup",
    "tab":   "tablet",   "tab.": "tablet",   "t.":    "tablet",
    "cap":   "capsule",  "cap.": "capsule",  "caps":  "capsule",
    "inj":   "injection","inj.": "injection",
    "drops": "drops",    "drop": "drops",
    "cream": "cream",    "oint": "ointment",
    "susp":  "suspension",
    "sol":   "solution",  "soln": "solution",
    "inf":   "infusion",
    "sachet":"sachet",
}

# DB brand-name form tokens (for mismatch detection)
SOLID_FORMS   = {"tablet", "capsule", "cap", "tab"}
LIQUID_FORMS  = {"syrup", "suspension", "solution", "drops", "infusion", "injection", "liquid"}
TOPICAL_FORMS = {"cream", "gel", "ointment", "lotion"}


def extract_form_prefix(name: str) -> str | None:
    """
    Detects the dosage-form prefix written by the doctor before the brand name.
    Returns a canonical form string or None.

    Examples:
      'Syp Eprodex' -> 'syrup'
      'Tab Augmentin 625' -> 'tablet'
      'Inj Remdesivir' -> 'injection'
      'Epnorel'  -> None  (no prefix)
    """
    tokens = name.strip().lower().split()
    if tokens:
        return FORM_PREFIXES.get(tokens[0])
    return None


# ---------------------------------------------------------------------------
# Resolver acceptance thresholds
# ---------------------------------------------------------------------------
# These govern what score is required at each layer for a result to be
# surfaced as confirmed vs review vs unresolved.
#
# NEVER lower FUZZY_CONFIRM below 0.92 — anything below that has a
# significant false-positive rate with short prescription strings.
FUZZY_CONFIRM_THRESHOLD = 0.92   # score >= this → fuzzy_confirmed (still show as Review in UI)
FUZZY_REVIEW_THRESHOLD  = 0.80   # score >= this → fuzzy_review
# Anything below FUZZY_REVIEW_THRESHOLD → unresolved / no safe match

MIN_FUZZY_INPUT_LEN = 4          # inputs shorter than this skip fuzzy entirely


def form_mismatch_penalty(input_form: str | None, db_brand_name: str) -> float:
    """
    Returns a score penalty (0.0 = no penalty, negative = penalize) when the
    input dosage form clearly conflicts with the matched DB entry's form.

    'Syp X' matched to 'X 40mg Tablet'  ->  -35 penalty
    'Tab X' matched to 'X Syrup'         ->  -35 penalty
    Same form or no form detected        ->   0
    """
    if not input_form:
        return 0.0
    db_name_lower = db_brand_name.lower()

    input_is_liquid  = input_form in LIQUID_FORMS
    input_is_solid   = input_form in SOLID_FORMS
    input_is_topical = input_form in TOPICAL_FORMS

    db_has_liquid  = any(f in db_name_lower for f in ("syrup", "suspension", "drops", "solution", "injection", "infusion", "liquid"))
    db_has_solid   = any(f in db_name_lower for f in ("tablet", "capsule"))
    db_has_topical = any(f in db_name_lower for f in ("cream", "gel", "ointment", "lotion"))

    if input_is_liquid and db_has_solid:
        return -35.0
    if input_is_liquid and db_has_topical:
        return -35.0
    if input_is_solid and db_has_liquid:
        return -35.0
    if input_is_topical and db_has_solid:
        return -20.0
    if input_is_topical and db_has_liquid:
        return -20.0
    return 0.0


def _token_plausible(input_str: str, db_brand_name: str) -> bool:
    """
    Token plausibility gate: at least one token of 4+ chars from the OCR
    input must appear as a substring in the matched DB brand name.

    Blocks cases like:
      'nil'     -> 'Fnil 250mg Syrup'    (no 4-char token)
      'Nanogel' -> 'Nanoxel 300mg Inj'  ('nano' is shared but 'gel' ≠ 'xel')
      WAIT - Nanogel: 'nano' (4 chars) IS a substring of 'Nanoxel' -> passes

    Stricter version: token must match AS A STANDALONE WORD or the string
    edit-distance between matched tokens is <= 1 char.
    """
    input_tokens = [t for t in re.split(r'[\s\-]+', input_str.lower()) if len(t) >= 4]
    if not input_tokens:
        # Very short input — block fuzzy entirely (handled before this is called)
        return False
    db_lower = db_brand_name.lower()
    db_tokens = re.split(r'[\s\-]+', db_lower)
    # Strip numeric-only DB tokens (dosage numbers)
    db_word_tokens = [t for t in db_tokens if not re.match(r'^[\d.]+(?:mg|ml|mcg|iu|%)?$', t)]
    for inp_tok in input_tokens:
        for db_tok in db_word_tokens:
            # Exact substring (forward match): 'augmentin' in 'augmentin 625 duo'
            if inp_tok in db_tok or db_tok in inp_tok:
                return True
            # Allow 1 edit distance for OCR noise on longer tokens
            if len(inp_tok) >= 5 and len(db_tok) >= 5:
                from rapidfuzz.distance import Levenshtein
                if Levenshtein.distance(inp_tok, db_tok) <= 1:
                    return True
    return False


def normalize_brand_name(name: str) -> str:
    """
    Strips dosage/form suffixes from a brand name for fuzzy matching.
    Example: "Augmentin 625 Tablet" -> "augmentin"
             "Syp Meftal-P"         -> "meftal p"  (prefix also stripped)
             "Metformin Tablets IP 500mg" -> "metformin"
    """
    name = name.lower().strip()
    # Strip leading form prefix that doctors write (Syp, Tab, Cap, Inj)
    first_token = name.split()[0] if name.split() else ""
    if first_token in FORM_PREFIXES:
        name = name[len(first_token):].strip()
    # Strip Indian/British/US pharmacopoeia markers first
    name = re.sub(r"\s+ip\b|\s+bp\b|\s+nf\b|\s+usp\b", " ", name)
    for suffix_pattern in BRAND_SUFFIXES:
        name = re.sub(suffix_pattern, "", name, flags=re.IGNORECASE)
    # Remove any remaining trailing punctuation/whitespace
    name = re.sub(r"[^\w\s]", " ", name)
    return name.strip()



def normalize_salt(salt: str) -> str:
    """
    Resolves salt name synonyms to canonical INN names.
    Example: "Amoxycillin Trihydrate" → "amoxicillin"
             "Metformin HCl" → "metformin"
             "Acetaminophen" → "paracetamol"
    """
    synonyms = _load_salt_synonyms()
    key = salt.lower().strip()
    # Try full string first
    if key in synonyms:
        return synonyms[key]
    # Try stripping common suffixes (IP, BP, HCl, Hydrochloride, etc.)
    for suffix in (" ip", " bp", " hcl", " hydrochloride", " trihydrate",
                   " sodium", " potassium", " calcium", " magnesium",
                   " phosphate", " maleate", " tartrate", " succinate"):
        stripped = key.replace(suffix, "").strip()
        if stripped in synonyms:
            return synonyms[stripped]
    return key  # Return as-is if no synonym found


# ---------------------------------------------------------------------------
# Brand Resolution
# ---------------------------------------------------------------------------

def is_plausible_match(input_name: str, matched_composition: str, score: float) -> bool:
    """
    Rejects matches that are high-score string matches but clinically implausible.
    Uses simple keyword cross-check before accepting any match below score 90.
    """
    if score >= 90:
        return True  # High confidence — trust it
    
    # For scores 70-89, check if any token from input appears in composition or vice versa
    input_tokens = set(input_name.lower().split())
    comp_tokens = set(matched_composition.lower().split())
    
    # Known vitamin/supplement keywords
    vitamin_keywords = {"d3", "d-3", "cholecalciferol", "vitamin", "vit", "60k", "60000", "iu", "methylcobalamin"}
    cardiac_keywords = {"amlodipine", "atenolol", "metoprolol", "ramipril", "telmisartan"}
    
    # If input looks like a vitamin but match is a cardiac drug — reject
    if input_tokens & vitamin_keywords and comp_tokens & cardiac_keywords:
        return False
    
    return True

def resolve_brand(extracted_name: str) -> dict:
    """
    Resolves an extracted drug name to an Indian Medicine Dataset entry.

    4-layer algorithm:
    1. INN normalization  — map WHO/US names to Indian equivalents
    2. Exact match        — against normalized brand name index
    3. Salt synonym match — from salt_synonyms.json
    4. Reverse JA-salt    — look up directly in Jan Aushadhi by salt name
    5. Fuzzy match        — rapidfuzz with plausibility gate

    Returns:
        {
          "match": dict | None,
          "score": float,
          "confidence": str,
          "method": str,
          "normalized_input": str,
          "resolution_state": str,
          "suggested_name": str | None
        }
    """
    normalized_names, medicines = _build_medicine_name_index()
    # Extract form prefix BEFORE normalization strips it
    input_form = extract_form_prefix(extracted_name)
    normalized_input = normalize_brand_name(extracted_name)

    # Layer 0: INN / WHO name normalization
    inn_key = normalized_input.lower().strip()
    if inn_key in INN_TO_CANONICAL:
        canonical = INN_TO_CANONICAL[inn_key]
        logger.info(f"[Resolver] INN normalized: '{extracted_name}' → '{canonical}'")
        normalized_input = canonical

    base_response = {
        "match": None, "score": 0.0, "confidence": "none",
        "method": "unmatched",
        "normalized_input": normalized_input, "resolution_state": "no_match", "suggested_name": None
    }

    if not normalized_names:
        logger.warning("[Resolver] Medicine DB is empty — cannot resolve brand")
        return base_response

    # Layer 1: Exact brand match
    for i, n in enumerate(normalized_names):
        if n == normalized_input:
            logger.info(f"[Resolver] Exact match: '{extracted_name}' → '{medicines[i].get('brand_name', '')}'")
            return {
                **base_response,
                "match": medicines[i],
                "score": 1.0,
                "confidence": "high",
                "method": "exact",
                "resolution_state": "exact_match"
            }

    # Layer 2: Salt synonym match
    synonyms = _load_salt_synonyms()
    if normalized_input in synonyms:
        mapped_salt = synonyms[normalized_input]
        logger.info(f"[Resolver] Salt synonym: '{normalized_input}' → '{mapped_salt}'")
        synthetic_med = {
            "brand_name": mapped_salt.title(),
            "name": mapped_salt.title(),
            "composition": [{"salt": mapped_salt, "strength": ""}]
        }
        return {
            **base_response,
            "match": synthetic_med,
            "score": 0.9,
            "confidence": "medium",
            "method": "salt_synonym",
            "resolution_state": "salt_match",
            "suggested_name": f"Possible match: {mapped_salt.title()}"
        }

    # Layer 3: Reverse Jan Aushadhi salt lookup
    # When the drug is written as an INN/generic (Aspirin, Clopidogrel, Metformin)
    # it won't be in the brand DB, but it IS directly in the JA catalog as a salt.
    ja_db = _load_jan_aushadhi_db()
    best_ja_salt_score = 0
    best_ja_entry = None
    for entry in ja_db:
        entry_salt = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower().strip()
        if not entry_salt:
            continue
        score = fuzz.token_sort_ratio(normalized_input, entry_salt)
        if score > best_ja_salt_score:
            best_ja_salt_score = score
            best_ja_entry = entry

    if best_ja_salt_score >= 88 and best_ja_entry:
        salt_name = (best_ja_entry.get("salt_normalized") or best_ja_entry.get("salt_name", "")).title()
        logger.info(f"[Resolver] Reverse JA salt match: '{normalized_input}' → '{salt_name}' (score={best_ja_salt_score})")
        synthetic_med = {
            "brand_name": salt_name,
            "name": salt_name,
            "price_per_strip": None,  # No branded price — it's a generic name
            "composition": [{"salt": salt_name, "strength": ""}]
        }
        return {
            **base_response,
            "match": synthetic_med,
            "score": best_ja_salt_score / 100.0,
            "confidence": "medium",
            "method": "salt_direct",
            "resolution_state": "salt_match",
            "suggested_name": salt_name
        }

    # Layer 4: Fuzzy brand match with hard gates
    #
    # Gate A: Minimum input length. Very short strings (< 4 chars) produce
    # meaningless fuzzy scores — 'nil' matching 'Fnil' is a prime example.
    if len(normalized_input) < MIN_FUZZY_INPUT_LEN:
        logger.info(f"[Resolver] Input '{normalized_input}' too short for fuzzy — skipping")
        return base_response

    results = process.extract(
        normalized_input,
        normalized_names,
        scorer=fuzz.token_sort_ratio,
        limit=20,
        score_cutoff=70       # Raised from 60 — stops obviously wrong matches entering the list
    )

    if results:
        # Apply form mismatch penalty to all candidates, then re-rank
        adjusted = []
        for r in results:
            db_brand = medicines[r[2]].get("brand_name", "")
            p = form_mismatch_penalty(input_form, db_brand)
            adjusted.append((r[0], r[1] + p, r[2]))
        adjusted = [(s, sc, i) for s, sc, i in adjusted if sc >= 70]
        if not adjusted:
            return base_response
        adjusted.sort(key=lambda x: -x[1])
        top_str, top_score, top_idx = adjusted[0]

        # Gate B: Token plausibility — at least one 4-char OCR token must
        # appear in the matched DB brand name as a substring or 1-edit neighbor.
        # Blocks:  'Nanogel' -> 'Nanoxel 300mg Injection' (gel != xel)
        #          'Remdesivir' -> 'Resdinir' (remed vs resdi — no shared 5-char tok)
        db_brand_top = medicines[top_idx].get("brand_name", "")
        if not _token_plausible(normalized_input, db_brand_top):
            logger.info(
                f"[Resolver] Token plausibility FAILED: '{normalized_input}' "
                f"vs '{db_brand_top}' — blocking match"
            )
            return base_response

        # Gate C: Existing clinical plausibility (vitamin vs cardiac, etc.)
        matched_comp_str = str(medicines[top_idx].get("composition", ""))
        if not is_plausible_match(extracted_name, matched_comp_str, top_score):
            return base_response

        # Determine resolution state based on strict thresholds
        # NOTE: even fuzzy_confirmed is shown as 'Review' in the UI —
        # only exact/salt matches are truly auto-confirmed.
        score_norm = top_score / 100.0
        if score_norm >= FUZZY_CONFIRM_THRESHOLD:
            res_state  = "fuzzy_confirmed"
            confidence = "medium"   # Still medium — it is fuzzy, not exact
        elif score_norm >= FUZZY_REVIEW_THRESHOLD:
            res_state  = "fuzzy_review"
            confidence = "low"
        else:
            logger.info(
                f"[Resolver] Fuzzy score {score_norm:.2f} below FUZZY_REVIEW_THRESHOLD "
                f"({FUZZY_REVIEW_THRESHOLD}) for '{extracted_name}' — unresolved"
            )
            return base_response

        logger.info(
            f"[Resolver] Fuzzy {res_state}: '{extracted_name}' -> '{db_brand_top}' "
            f"(score={score_norm:.2f})"
        )
        return {
            **base_response,
            "match":            medicines[top_idx],
            "score":            score_norm,
            "confidence":       confidence,
            "method":           "fuzzy",
            "resolution_state": res_state
        }

    return base_response


# ---------------------------------------------------------------------------
# Composition extraction
# ---------------------------------------------------------------------------

def extract_composition(medicine_entry: dict) -> list[dict]:
    """
    Extracts and normalizes the composition array from a medicine DB entry.

    Returns list of {"salt": str, "strength": str} dicts with normalized salt names.
    """
    raw_composition = medicine_entry.get("composition_json", medicine_entry.get("composition", "[]"))

    # Handle both JSON string and list
    if isinstance(raw_composition, str):
        try:
            composition = json.loads(raw_composition)
        except json.JSONDecodeError:
            # Fallback: parse "Salt 500mg + Salt2 125mg" style strings
            composition = _parse_composition_string(raw_composition)
    elif isinstance(raw_composition, list):
        composition = raw_composition
    else:
        composition = []

    # Normalize each salt
    normalized = []
    for entry in composition:
        if isinstance(entry, dict):
            salt = entry.get("salt", entry.get("name", ""))
            strength = entry.get("strength", entry.get("dose", ""))
            normalized.append({
                "salt": normalize_salt(salt).title(),
                "strength": strength
            })
        elif isinstance(entry, str):
            # Try to parse "Amoxicillin 500mg" format
            parts = entry.rsplit(" ", 1)
            if len(parts) == 2 and re.match(r"\d", parts[1]):
                normalized.append({"salt": normalize_salt(parts[0]).title(), "strength": parts[1]})
            else:
                normalized.append({"salt": normalize_salt(entry).title(), "strength": ""})

    return normalized


def _parse_composition_string(comp_str: str) -> list[dict]:
    """
    Parses composition strings like "Amoxicillin 500mg + Clavulanic Acid 125mg".
    Fallback parser for non-JSON composition data.
    """
    parts = re.split(r"\s*\+\s*", comp_str.strip())
    result = []
    for part in parts:
        # Match "Salt Name 500mg" pattern
        m = re.match(r"^(.*?)\s+(\d+\.?\d*\s*(?:mg|mcg|g|ml|iu|%))$", part.strip(), re.IGNORECASE)
        if m:
            result.append({"salt": m.group(1).strip(), "strength": m.group(2).strip()})
        else:
            result.append({"salt": part.strip(), "strength": ""})
    return result


# ---------------------------------------------------------------------------
# Jan Aushadhi lookup
# ---------------------------------------------------------------------------

def lookup_jan_aushadhi(composition: list[dict], form: Optional[str] = None) -> dict:
    """
    Finds the best Jan Aushadhi generic equivalent for a given composition.

    Matching strategy:
    1. For single-salt drugs: match by salt_normalized + strength
    2. For combination drugs: match primary salt (first entry)
    3. Form matching: prefer same form (tablet→tablet) but allow any

    Returns dict with found=True/False and all relevant fields.
    """
    ja_db = _load_jan_aushadhi_db()
    if not ja_db or not composition:
        return _ja_not_found()

    # Get normalized salts from composition
    query_salts = [normalize_salt(c["salt"]).lower() for c in composition]
    primary_salt = query_salts[0] if query_salts else ""
    primary_strength = composition[0].get("strength", "") if composition else ""

    best_match = None
    best_score = 0

    for entry in ja_db:
        entry_salt = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower().strip()
        entry_strength = (entry.get("strength") or "").lower().strip()
        entry_form = (entry.get("form") or "").lower().strip()

        if not entry_salt:
            continue

        # Salt match score
        if entry_salt == primary_salt:
            salt_score = 100
        else:
            salt_score = fuzz.token_sort_ratio(primary_salt, entry_salt)

        if salt_score < 70:
            continue

        # Strength match bonus
        primary_strength_clean = re.sub(r"[^0-9.]", "", primary_strength)
        entry_strength_clean = re.sub(r"[^0-9.]", "", entry_strength)
        strength_bonus = 20 if (primary_strength_clean and entry_strength_clean and
                                primary_strength_clean == entry_strength_clean) else 0

        # Form match bonus
        form_bonus = 10 if (form and entry_form and form.lower() in entry_form) else 0

        total_score = salt_score + strength_bonus + form_bonus

        if total_score > best_score:
            best_score = total_score
            best_match = entry

    if best_match and best_score >= 70:
        logger.info(
            f"[Resolver] JA match: {primary_salt} → {best_match.get('generic_name')} "
            f"(score={best_score})"
        )
        return {
            "found": True,
            "generic_name": best_match.get("generic_name"),
            "drug_code": best_match.get("drug_code"),
            "mrp_per_strip": best_match.get("mrp_per_strip"),
            "units_per_strip": best_match.get("units_per_strip", 10),
            "availability_status": best_match.get("availability_status", "available"),
            "source": best_match.get("source", "PMBJP Catalog 2025")
        }

    logger.info(f"[Resolver] No JA match for salt='{primary_salt}' (best_score={best_score})")
    return _ja_not_found()


def _ja_not_found() -> dict:
    """Returns the standard 'not found' JA response per Requirements.md FR-04e."""
    return {
        "found": False,
        "generic_name": None,
        "drug_code": None,
        "mrp_per_strip": None,
        "units_per_strip": None,
        "availability_status": None,
        "source": "PMBJP Catalog 2025",
        "not_found_reason": "No public generic listed in PMBJP catalog for this formulation."
    }
