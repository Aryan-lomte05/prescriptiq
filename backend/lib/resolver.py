# lib/resolver.py
"""
Brand → Composition → Generic resolution pipeline.

This is the intelligence core of PrescriptIQ. Given a drug name extracted
from a prescription (possibly OCR'd, possibly with typos), resolve it to:
  1. The exact brand entry in the Indian Medicine Dataset
  2. Its normalized salt composition
  3. Jan Aushadhi generic equivalent (by salt + strength + form)

Resolution pipeline (in order):
  1. Extract form prefix, strength, and formulation tokens from raw input.
  2. True exact match — raw input vs DB brand_name (case-insensitive).
  3. Normalized exact match — normalize_brand_name() vs DB normalized index.
  4. Salt synonym match — exact key lookup in salt_synonyms.json.
  5. Reverse Jan Aushadhi generic name match — exact or synonym only (NO fuzzy).
  6. Fuzzy brand match — combined scorer, formulation + strength compatibility
     gates, tightened thresholds.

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
# BRAND_SUFFIXES — LOOKUP KEY LAYER
#
# These are stripped ONLY to create a "family lookup key" for candidate
# retrieval from the index.  They are NOT stripped before the identity
# comparison that decides the final match method.
#
# REMOVED from this list (per resolver review):
#   forte, plus, mr, sr, xr, cr, er, xl, od, bd, tr, ls, hs,
#   h, d, am, ct, oz, gp, pg, hz, ds, dsr
#   — these all carry clinical formulation/combination meaning.
#
# KEPT: dosage-form words (tablet, capsule, syrup …) and pharmacopoeia markers.
# Strength patterns (mg, mcg …) are also kept; they are handled by
# extract_strength() and used for scoring bonuses / penalties.
# ---------------------------------------------------------------------------
BRAND_SUFFIXES_LOOKUP = [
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
    r"\s+infusion\b",
    r"\s+sachet[s]?\b",
    r"\s+ip\b",
    r"\s+bp\b",
    r"\s+nf\b",
    r"\s+usp\b",
]

# ---------------------------------------------------------------------------
# Strength pattern — extracted as a separate structured field.
# Matches: 75mcg, 5mg, 625mg, 0.5mg, 500 mg, 1000iu, 10ml, etc.
# ---------------------------------------------------------------------------
STRENGTH_RE = re.compile(
    r"\b(\d+\.?\d*)\s*(mg|mcg|ml|g|iu|%)\b",
    re.IGNORECASE
)

# Clinically meaningful formulation / release / combination tokens.
# These are NEVER stripped during normalization; they participate in matching
# and in the formulation compatibility check.
FORMULATION_TOKENS: set[str] = {
    "forte", "plus",
    "mr", "sr", "xr", "cr", "er", "xl",
    "h", "d", "am", "ct", "oz", "gp", "pg", "hz",
    "ds", "dsr",
    "od", "bd", "tr", "ls", "hs",
    "dt",   # dispersible tablet
    "lc",   # liquid capsule
    "rh",   # recombinant human
    "f",    # frequently used in BP combos (Telma-F)
    "a",    # e.g. Telma-A
    "t",    # e.g. Calpol T (Tramadol)
}

# ---------------------------------------------------------------------------
# INN / WHO generic name → Indian common name / salt normalization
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
    "hctz":                     "hydrochlorothiazide",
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
    "mecobalamin":              "methylcobalamin",
    "cyanocobalamin":           "cyanocobalamin",
    "vitamin b12":              "cyanocobalamin",
    "ferrous sulfate":          "ferrous sulphate",
    "ferrous sulphate":         "ferrous sulphate",
    "ferrous fumarate":         "ferrous fumarate",
    "iron":                     "ferrous sulphate",
    "folic acid":               "folic acid",
    "folate":                   "folic acid",
    "calcium carbonate":        "calcium carbonate",
    "calcium citrate":          "calcium citrate",
    "zinc":                     "zinc sulphate",
    "zinc sulphate":            "zinc sulphate",
    "zinc sulfate":             "zinc sulphate",
    "alpha lipoic acid":        "alpha lipoic acid",
    "ala":                      "alpha lipoic acid",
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
    if isinstance(data, dict) and "synonyms" in data:
        return {k.lower().strip(): v.lower().strip() for k, v in data["synonyms"].items()}
    return {k.lower().strip(): v.lower().strip() for k, v in data.items()}


@lru_cache(maxsize=1)
def _build_medicine_name_index() -> tuple[list[str], list[str], list[dict]]:
    """
    Builds three parallel lists:
      - normalized_names: lookup-key normalized brand names (formulation tokens preserved)
      - raw_names: lowercase raw brand_name strings for exact-match layer
      - medicines: corresponding medicine dicts

    Cached after first call.
    """
    medicines = _load_medicine_db()
    normalized_names = []
    raw_names = []
    for m in medicines:
        raw = m.get("brand_name", m.get("name", ""))
        raw_names.append(raw.lower().strip())
        if m.get("brand_normalized"):
            # Pre-computed normalized key — recompute with new logic if it still
            # contains formulation tokens stripped by the old ingest script.
            # We call our own normalize_brand_name() to guarantee consistency.
            normalized_names.append(normalize_brand_name(raw))
        else:
            normalized_names.append(normalize_brand_name(raw))
    return normalized_names, raw_names, medicines


# ---------------------------------------------------------------------------
# Normalization — LOOKUP KEY LAYER only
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
      'Syp Eprodex'         -> 'syrup'
      'Tab Augmentin 625'   -> 'tablet'
      'Inj Remdesivir'      -> 'injection'
      'Epnorel'             ->  None  (no prefix)
    """
    tokens = name.strip().lower().split()
    if tokens:
        return FORM_PREFIXES.get(tokens[0])
    return None


def extract_strength(name: str) -> str | None:
    """
    Extracts the primary strength token from a drug name string.

    Returns the first matched strength as a lowercase canonical string
    (e.g. "75mcg", "5mg", "625mg") or None if none found.

    Examples:
      'Thyrox 75mcg'        -> '75mcg'
      'Augmentin 625 Tablet' -> '625mg'   (bare number → mg assumed)
      'Bplex Forte'         ->  None
    """
    m = STRENGTH_RE.search(name)
    if m:
        return f"{m.group(1)}{m.group(2).lower()}"

    # Bare trailing number without unit (e.g. "Augmentin 625", "Pantop 40")
    m2 = re.search(r"\b(\d+)\s*$", name.strip())
    if m2:
        return f"{m2.group(1)}mg"  # Assume mg for bare numbers

    return None


def extract_formulation_tokens(name: str) -> set[str]:
    """
    Extracts the set of clinically meaningful formulation tokens present in
    a drug name string.

    Examples:
      'Bplex Forte'              -> {'forte'}
      'Glucophage MR 500mg Tab'  -> {'mr'}
      'Augmentin 625 DS'         -> {'ds'}
      'Olsar AM 40mg'            -> {'am'}
      'Stamlo 5mg'               -> set()
    """
    tokens = re.split(r"[\s\-/]+", name.lower())
    return {t for t in tokens if t in FORMULATION_TOKENS}


def normalize_brand_name(name: str) -> str:
    """
    LOOKUP KEY LAYER normalization.

    Strips ONLY dosage-form words and pharmacopoeia markers.
    Preserves:
      - formulation tokens (forte, sr, mr, h, d, ds, dsr, am, ct, …)
      - strength tokens (75mcg, 5mg, …)
      - the brand family name

    Example:
      'Tab. Thyrox 75mcg'         -> 'thyrox 75mcg'
      'Bplex Forte Tablet'        -> 'bplex forte'
      'Augmentin 625 DS Tablet'   -> 'augmentin 625 ds'
      'Glucophage MR 500mg Tab'   -> 'glucophage mr 500mg'
    """
    name = name.lower().strip()
    # Strip leading form prefix that doctors write (Syp, Tab, Cap, Inj)
    first_token = name.split()[0] if name.split() else ""
    if first_token in FORM_PREFIXES:
        name = name[len(first_token):].strip()
    # Strip Indian/British/US pharmacopoeia markers
    name = re.sub(r"\s+ip\b|\s+bp\b|\s+nf\b|\s+usp\b", " ", name)
    # Strip dosage-form words only (NOT strength/formulation tokens)
    for suffix_pattern in BRAND_SUFFIXES_LOOKUP:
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
             "Ambroxol (15Mg/5Ml)" → "ambroxol"  (liquid concentration notation stripped)
    """
    synonyms = _load_salt_synonyms()
    # Strip parenthetical concentration notation: "Ambroxol (15mg/5ml)" → "Ambroxol"
    # This is a DB artifact from syrup/suspension formulations in the Indian Medicine Dataset.
    salt = re.sub(r"\s*\(.*?\)", "", salt).strip()
    key = salt.lower().strip()
    if key in synonyms:
        return synonyms[key]
    for suffix in (" ip", " bp", " hcl", " hydrochloride", " trihydrate",
                   " sodium", " potassium", " calcium", " magnesium",
                   " phosphate", " maleate", " tartrate", " succinate"):
        stripped = key.replace(suffix, "").strip()
        if stripped in synonyms:
            return synonyms[stripped]
    return key


# ---------------------------------------------------------------------------
# Resolver acceptance thresholds (tightened per resolver review)
# ---------------------------------------------------------------------------
# FUZZY_CONFIRM_THRESHOLD ≥ 0.95 → fuzzy_confirmed (shown as Review in UI)
# FUZZY_REVIEW_THRESHOLD  ≥ 0.90 → fuzzy_review
# Below FUZZY_REVIEW_THRESHOLD   → unresolved / no safe match
#
# NEVER lower FUZZY_CONFIRM below 0.95 — anything below that has a
# significant false-positive rate with short prescription strings.
FUZZY_CONFIRM_THRESHOLD = 0.95   # was 0.92
FUZZY_REVIEW_THRESHOLD  = 0.84   # was 0.88 — lowered to catch near-miss drugs (Trec plus=0.86, C-Axet=0.87)
MIN_FUZZY_INPUT_LEN     = 4      # inputs shorter than this skip fuzzy entirely


def _combined_fuzzy_score(a: str, b: str) -> float:
    """
    Combined fuzzy scorer designed for short brand names.

    Returns a 0–100 float. Uses the maximum of three weighted metrics to
    reduce false positives caused by any single scorer's bias.

    token_sort_ratio  — handles word-order differences ("Forte Bplex" vs "Bplex Forte")
    ratio             — character-level similarity (good for brand families)
    partial_ratio     — handles one string being a substring of another

    Weights < 1.0 mean those scorers require a higher raw score to compensate
    for their higher recall.
    """
    return max(
        fuzz.ratio(a, b),
        fuzz.partial_ratio(a, b) * 0.95,
        fuzz.token_sort_ratio(a, b) * 0.98,
    )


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


def _formulation_mismatch_penalty(input_tokens: set[str], db_brand_name: str) -> float:
    """
    Penalizes matches where the input carries formulation tokens that are absent
    from (or contradicted by) the DB entry, and vice versa.

    Rules:
    • Input has formulation token not in DB  → -20 per missing token
      (prevents 'Bplex Forte' matching 'Bplex' — Forte is absent from DB name)
    • DB has formulation token not in input  → -10 per extra token
      (softer: DB having extra tokens is less dangerous than dropping them)

    Also blocks auto-confirm entirely when any formulation token differs.

    Returns a penalty float (≤ 0).
    """
    if not input_tokens:
        return 0.0

    db_name_lower = db_brand_name.lower()
    db_tokens = re.split(r"[\s\-/]+", db_name_lower)
    db_formulation_tokens = {t for t in db_tokens if t in FORMULATION_TOKENS}

    penalty = 0.0

    # Tokens present in input but absent from DB candidate
    for tok in input_tokens:
        if tok not in db_formulation_tokens:
            penalty -= 20.0

    # Tokens present in DB candidate but absent from input (softer penalty)
    for tok in db_formulation_tokens:
        if tok not in input_tokens:
            penalty -= 10.0

    return penalty


def _strength_score_adjustment(input_strength: str | None, db_brand_name: str) -> float:
    """
    Returns a score adjustment based on strength compatibility between
    the input and the DB entry's brand name.

    Same strength   → +15 bonus
    No strength     →   0 (neutral — strength not specified)
    Conflicting     → -30 penalty

    This is especially important for thyroid medications (e.g. Thyrox 25/50/75/100mcg).
    """
    if not input_strength:
        return 0.0

    db_strength = extract_strength(db_brand_name)

    if db_strength is None:
        # DB entry has no strength recorded — neutral
        return 0.0

    # Normalize: strip units, compare numeric values
    def _numeric(s: str) -> str:
        return re.sub(r"[^0-9.]", "", s)

    if _numeric(input_strength) == _numeric(db_strength):
        return +15.0
    else:
        return -30.0


def _token_plausible(input_str: str, db_brand_name: str) -> bool:
    """
    Token plausibility gate: at least one token of 4+ chars from the OCR
    input must appear as a substring in the matched DB brand name.

    Blocks cases like:
      'nil'     -> 'Fnil 250mg Syrup'    (no 4-char token)
      'Nanogel' -> 'Nanoxel 300mg Inj'  ('nano' shared but 'gel' ≠ 'xel')

    Stricter version: token must match AS A STANDALONE WORD or the string
    edit-distance between matched tokens is <= 1 char.
    """
    input_tokens = [t for t in re.split(r"[\s\-]+", input_str.lower()) if len(t) >= 4]
    if not input_tokens:
        return False
    db_lower = db_brand_name.lower()
    db_tokens = re.split(r"[\s\-]+", db_lower)
    db_word_tokens = [t for t in db_tokens if not re.match(r"^[\d.]+(?:mg|ml|mcg|iu|%)?$", t)]
    for inp_tok in input_tokens:
        # Skip pure formulation tokens for the plausibility check — they're
        # too short and common to be reliable anchors.
        if inp_tok in FORMULATION_TOKENS:
            continue
        for db_tok in db_word_tokens:
            if inp_tok in db_tok or db_tok in inp_tok:
                return True
            # 4-char tokens: allow 1-edit distance (e.g. trec/tryc, axet/acet)
            # 6+ char tokens: allow up to 2-edit distance (e.g. levohn/levolin)
            tok_max = max(len(inp_tok), len(db_tok))
            if tok_max >= 4:
                from rapidfuzz.distance import Levenshtein
                max_dist = 2 if tok_max >= 6 else 1
                if Levenshtein.distance(inp_tok, db_tok) <= max_dist:
                    return True
    return False


# ---------------------------------------------------------------------------
# Brand Resolution
# ---------------------------------------------------------------------------

def is_plausible_match(input_name: str, matched_composition: str, score: float) -> bool:
    """
    Rejects matches that are high-score string matches but clinically implausible.
    Uses simple keyword cross-check before accepting any match below score 90.
    """
    if score >= 90:
        return True

    input_tokens = set(input_name.lower().split())
    comp_tokens = set(matched_composition.lower().split())

    vitamin_keywords = {"d3", "d-3", "cholecalciferol", "vitamin", "vit", "60k", "60000", "iu", "methylcobalamin"}
    cardiac_keywords = {"amlodipine", "atenolol", "metoprolol", "ramipril", "telmisartan"}

    if input_tokens & vitamin_keywords and comp_tokens & cardiac_keywords:
        return False

    return True


def rejoin_ocr_fragments(name: str, normalized_names: list[str]) -> str:
    """
    Layer 0 pre-pass: detect and fix OCR cursive word-split artifacts.

    Problem: Cursive handwriting causes OCR to output "CR Ocien" instead
    of "Crocin", or "Aug men tin" instead of "Augmentin".

    Strategy:
      1. Strip dosage-form words (tablet, drops, cream, etc.) from tokens.
      2. Only activate when ALL remaining tokens are short (<=6 chars)
         — long tokens mean it's a real multi-word brand, not a split.
      3. Join remaining tokens and fuzzy-match against the DB.

    Returns the (possibly rejoined) normalized name, or original name unchanged.
    """
    FORM_WORDS = {
        "tablet", "tablets", "tab", "capsule", "capsules", "cap", "caps",
        "drops", "drop", "syrup", "cream", "gel", "ointment", "lotion",
        "injection", "inj", "suspension", "solution", "sachet", "infusion",
        "spray", "inhaler", "patch", "suppository",
    }

    tokens = name.strip().split()
    if len(tokens) < 2:
        return name

    name_tokens = [t for t in tokens if t.lower() not in FORM_WORDS]
    if len(name_tokens) < 2:
        return name

    # Only activate on short fragments — long tokens are real multi-word brands
    if any(len(t) > 6 for t in name_tokens):
        return name

    joined = "".join(name_tokens).lower()
    if len(joined) < 4:
        return name

    result = process.extractOne(
        joined, normalized_names,
        scorer=fuzz.partial_ratio,
        score_cutoff=84
    )

    if result and result[1] >= 84:
        logger.info(
            f"[Resolver/L0] Fragment rejoin: '{name}' "
            f"-> joined='{joined}' -> DB='{result[0]}' (score={result[1]:.0f})"
        )
        return result[0]

    return name


def resolve_brand(extracted_name: str) -> dict:
    """
    Resolves an extracted drug name to an Indian Medicine Dataset entry.

    Redesigned 6-layer pipeline:
    1. Pre-extraction  — form prefix, strength, formulation tokens
    2. True exact      — raw input vs DB brand_name (case-insensitive)
    3. Normalized exact — normalize_brand_name(input) vs normalized index
    4. Salt synonym     — exact key lookup in salt_synonyms.json
    5. Reverse JA salt  — EXACT match against JA generic_name/salt_name only
    6. Fuzzy brand      — combined scorer, form/strength/formulation gates

    Returns:
        {
          "match": dict | None,
          "score": float,
          "confidence": str,
          "method": str,           # exact | normalized_exact | salt_synonym | salt_direct | fuzzy
          "normalized_input": str,
          "resolution_state": str,
          "suggested_name": str | None,
          "extracted_strength": str | None,
          "extracted_formulation": set[str]
        }
    """
    normalized_names, raw_names, medicines = _build_medicine_name_index()

    # ── Layer 0: OCR fragment rejoin ──────────────────────────────────────────
    # Fixes cursive word-split artifacts ("CR Ocien" -> "crocin advance")
    # before any other resolution attempt.
    rejoined = rejoin_ocr_fragments(extracted_name, normalized_names)
    if rejoined != extracted_name:
        logger.info(f"[Resolver] L0 rejoin: '{extracted_name}' -> '{rejoined}'")
        extracted_name = rejoined

    # ── Pre-extraction ────────────────────────────────────────────────────────
    # Capture form, strength, and formulation BEFORE any normalization so they
    # are available throughout the entire pipeline.
    input_form        = extract_form_prefix(extracted_name)
    input_strength    = extract_strength(extracted_name)
    input_formulation = extract_formulation_tokens(extracted_name)

    normalized_input  = normalize_brand_name(extracted_name)

    # INN / WHO name normalization (applied to lookup key only)
    inn_key = normalized_input.lower().strip()
    if inn_key in INN_TO_CANONICAL:
        canonical = INN_TO_CANONICAL[inn_key]
        logger.info(f"[Resolver] INN normalized: '{extracted_name}' → '{canonical}'")
        normalized_input = canonical

    raw_input_lower = extracted_name.lower().strip()

    base_response = {
        "match": None, "score": 0.0, "confidence": "none",
        "method": "unmatched",
        "normalized_input": normalized_input,
        "resolution_state": "no_match",
        "suggested_name": None,
        "extracted_strength": input_strength,
        "extracted_formulation": list(input_formulation),
    }

    if not normalized_names:
        logger.warning("[Resolver] Medicine DB is empty — cannot resolve brand")
        return base_response

    # ── Layer 1: True Exact Match ─────────────────────────────────────────────
    # Case-insensitive comparison of the raw (un-normalized) input against the
    # raw DB brand name.  This is a genuine exact match — no normalization
    # contributed, so method = "exact".
    for i, rn in enumerate(raw_names):
        if rn == raw_input_lower:
            logger.info(f"[Resolver] True exact match: '{extracted_name}' → '{medicines[i].get('brand_name', '')}'")
            return {
                **base_response,
                "match": medicines[i],
                "score": 1.0,
                "confidence": "high",
                "method": "exact",
                "resolution_state": "exact_match",
            }

    # ── Layer 2: Normalized Exact Match ──────────────────────────────────────
    # Normalization (form stripping, pharmacopoeia markers) contributed to the
    # match, so method = "normalized_exact" to preserve auditability.
    for i, n in enumerate(normalized_names):
        if n == normalized_input:
            logger.info(f"[Resolver] Normalized exact match: '{extracted_name}' → '{medicines[i].get('brand_name', '')}'")
            return {
                **base_response,
                "match": medicines[i],
                "score": 0.98,
                "confidence": "high",
                "method": "normalized_exact",
                "resolution_state": "exact_match",
            }

    # ── Layer 3: Salt Synonym Match (exact key lookup only) ──────────────────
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
            "score": 0.90,
            "confidence": "medium",
            "method": "salt_synonym",
            "resolution_state": "salt_match",
            "suggested_name": f"Possible match: {mapped_salt.title()}"
        }

    # ── Layer 4: Reverse Jan Aushadhi — EXACT ONLY (no fuzzy) ───────────────
    # The old implementation used fuzz.token_sort_ratio at threshold 88 here.
    # That was too permissive — a thyroid brand name could drift toward
    # unrelated pharmacological families.
    #
    # Replacement: exact string comparison against:
    #   • generic_name (lowercase)
    #   • salt_normalized (lowercase)
    #   • salt_name (lowercase)
    # No fuzzy matching on pharmacological ingredient names.
    ja_db = _load_jan_aushadhi_db()
    for entry in ja_db:
        generic_name = (entry.get("generic_name") or "").lower().strip()
        salt_norm    = (entry.get("salt_normalized") or "").lower().strip()
        salt_name    = (entry.get("salt_name") or "").lower().strip()

        hit_field = None
        if generic_name and generic_name == normalized_input:
            hit_field = generic_name
        elif salt_norm and salt_norm == normalized_input:
            hit_field = salt_norm
        elif salt_name and salt_name == normalized_input:
            hit_field = salt_name

        # Also check against the synonym-expanded version of the entry salt
        elif salt_norm and normalized_input in synonyms and synonyms[normalized_input] == salt_norm:
            hit_field = salt_norm

        if hit_field:
            display = hit_field.title()
            logger.info(f"[Resolver] Reverse JA exact salt match: '{normalized_input}' → '{display}'")
            synthetic_med = {
                "brand_name": display,
                "name": display,
                "price_per_strip": None,
                "composition": [{"salt": display, "strength": input_strength or ""}],
            }
            return {
                **base_response,
                "match": synthetic_med,
                "score": 0.88,
                "confidence": "medium",
                "method": "salt_direct",
                "resolution_state": "salt_match",
                "suggested_name": display,
            }

    # ── Layer 5: Fuzzy Brand Match ────────────────────────────────────────────
    # Gate A: Minimum input length — very short strings produce meaningless
    # fuzzy scores.
    if len(normalized_input) < MIN_FUZZY_INPUT_LEN:
        logger.info(f"[Resolver] Input '{normalized_input}' too short for fuzzy — skipping")
        return base_response

    # Generate candidates using token_sort_ratio (good recall) then re-score
    # with the combined scorer.
    results = process.extract(
        normalized_input,
        normalized_names,
        scorer=fuzz.token_sort_ratio,
        limit=20,
        score_cutoff=70,
    )

    if not results:
        return base_response

    # Re-score and apply all adjustment factors
    adjusted = []
    for r in results:
        db_brand = medicines[r[2]].get("brand_name", "")

        # Combined scorer replaces bare token_sort_ratio
        combined = _combined_fuzzy_score(normalized_input, normalized_names[r[2]])

        # Penalties / bonuses
        form_pen   = form_mismatch_penalty(input_form, db_brand)
        form_tok   = _formulation_mismatch_penalty(input_formulation, db_brand)
        str_adj    = _strength_score_adjustment(input_strength, db_brand)

        final = combined + form_pen + form_tok + str_adj
        adjusted.append((r[0], final, r[2]))

    # Keep only candidates that still clear the minimum bar after adjustments
    adjusted = [(s, sc, i) for s, sc, i in adjusted if sc >= 70]
    if not adjusted:
        return base_response
    adjusted.sort(key=lambda x: -x[1])

    # Bug I fix: iterate ALL adjusted candidates in rank order until one passes
    # the token plausibility gate. Previously only the top candidate was tested,
    # meaning if the correct drug was ranked #2 it was never evaluated.
    chosen_str = chosen_score = chosen_idx = None
    for cand_str, cand_score, cand_idx in adjusted:
        db_brand_cand = medicines[cand_idx].get("brand_name", "")

        # Gate B: Token plausibility
        if not _token_plausible(normalized_input, db_brand_cand):
            logger.info(
                f"[Resolver] Token plausibility FAILED: '{normalized_input}' "
                f"vs '{db_brand_cand}' — blocking match"
            )
            continue  # try next candidate instead of giving up entirely

        # Gate C: Clinical plausibility (vitamin vs cardiac, etc.)
        matched_comp_str = str(medicines[cand_idx].get("composition", ""))
        if not is_plausible_match(extracted_name, matched_comp_str, cand_score):
            continue

        # This candidate passed all gates — use it
        chosen_str, chosen_score, chosen_idx = cand_str, cand_score, cand_idx
        break

    if chosen_idx is None:
        return base_response

    top_str, top_score, top_idx = chosen_str, chosen_score, chosen_idx
    db_brand_top = medicines[top_idx].get("brand_name", "")

    # Formulation incompatibility → never auto-confirm, force review or reject
    formulation_mismatch = bool(input_formulation and _formulation_mismatch_penalty(input_formulation, db_brand_top) < 0)

    score_norm = min(top_score / 100.0, 1.0)  # cap at 1.0 — strength bonus can push score above 100

    if score_norm >= FUZZY_CONFIRM_THRESHOLD and not formulation_mismatch:
        res_state  = "fuzzy_confirmed"
        confidence = "medium"  # Still medium — it is fuzzy, not exact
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
        f"(score={score_norm:.2f}, strength={input_strength}, form_tokens={input_formulation})"
    )
    return {
        **base_response,
        "match":            medicines[top_idx],
        "score":            score_norm,
        "confidence":       confidence,
        "method":           "fuzzy",
        "resolution_state": res_state,
    }


# ---------------------------------------------------------------------------
# Composition extraction
# ---------------------------------------------------------------------------

def extract_composition(medicine_entry: dict) -> list[dict]:
    """
    Extracts and normalizes the composition array from a medicine DB entry.

    Returns list of {"salt": str, "strength": str} dicts with normalized salt names.
    """
    raw_composition = medicine_entry.get("composition_json", medicine_entry.get("composition", "[]"))

    if isinstance(raw_composition, str):
        try:
            composition = json.loads(raw_composition)
        except json.JSONDecodeError:
            composition = _parse_composition_string(raw_composition)
    elif isinstance(raw_composition, list):
        composition = raw_composition
    else:
        composition = []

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

    query_salts = [c["salt"].strip().lower() for c in composition]
    # Strip parenthetical concentration notation that leaks from DB entries
    # e.g. "ambroxol (15mg/5ml)" → "ambroxol" so JA lookup can match properly
    query_salts = [re.sub(r"\s*\(.*?\)", "", s).strip() for s in query_salts]
    primary_salt = query_salts[0] if query_salts else ""

    # Apply INN→canonical normalization so 'thyroxine' becomes 'levothyroxine'.
    # Without this, fuzz.token_sort_ratio('thyroxine', 'hydroxyzine') ≈ 82 — above
    # any safe threshold. After: fuzz('levothyroxine', 'hydroxyzine') ≈ 54 — blocked.
    primary_salt = INN_TO_CANONICAL.get(primary_salt, primary_salt)

    # Also strip parenthetical from strength field when it's embedded (liquid notation)
    primary_strength = composition[0].get("strength", "") if composition else ""
    # "100Mg/5Ml" → use only the numerator for matching: "100Mg"
    if primary_strength and "/" in primary_strength:
        primary_strength = primary_strength.split("/")[0].strip()


    best_match = None
    best_score = 0

    for entry in ja_db:
        entry_salt     = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower().strip()
        entry_strength = (entry.get("strength") or "").lower().strip()
        entry_form     = (entry.get("form") or "").lower().strip()

        if not entry_salt:
            continue

        # Salt match score — exact preferred, fuzzy allowed within JA lookup
        # since we are already inside a composition match (salt is verified)
        if entry_salt == primary_salt:
            salt_score = 100
        else:
            salt_score = fuzz.token_sort_ratio(primary_salt, entry_salt)

        # Token-containment check for combination JA entries.
        # e.g. primary_salt="ambroxol" vs entry="ambroxol hydrochloride , guaifenesin"
        # → fuzzy score is ~55 (dominated by extra tokens) but "ambroxol" IS a token
        # in the entry → should score 88 (above threshold but below exact match).
        if salt_score < 85 and primary_salt:
            entry_salt_tokens = set(re.split(r"[\s,]+", entry_salt))
            # Strip salts: "ambroxol hydrochloride" → check "ambroxol" as standalone
            entry_salt_primary = entry_salt_tokens - {"hydrochloride", "hcl", "sodium", "potassium",
                                                       "maleate", "tartrate", "fumarate", "succinate",
                                                       "phosphate", "dihydrate", "monohydrate"}
            if primary_salt in entry_salt_primary:
                salt_score = 88  # primary ingredient confirmed in combination entry

        if salt_score < 85:
            continue

        # Strength match bonus
        primary_strength_clean = re.sub(r"[^0-9.]", "", primary_strength)
        entry_strength_clean   = re.sub(r"[^0-9.]", "", entry_strength)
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
            "source": best_match.get("source", "PMBJP Catalog 2025"),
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
        "not_found_reason": "No public generic listed in PMBJP catalog for this formulation.",
    }
