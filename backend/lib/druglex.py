"""
druglex — pure text normalization for drug names, salts, strengths and forms.

No I/O, no globals loaded from disk. Shared by the DB build script and the
runtime resolver so both sides normalize identically.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Dosage forms
# ---------------------------------------------------------------------------
# token -> form group. Groups decide substitutability and price units.
FORM_TOKENS: dict[str, str] = {
    "tab": "solid", "tabs": "solid", "tablet": "solid", "tablets": "solid",
    "cap": "solid", "caps": "solid", "capsule": "solid", "capsules": "solid",
    "softgel": "solid", "softgels": "solid", "kapsule": "solid",
    "syp": "liquid", "syr": "liquid", "syrup": "liquid", "suspension": "liquid",
    "susp": "liquid", "elixir": "liquid", "linctus": "liquid", "liquid": "liquid",
    "solution": "liquid", "sol": "liquid", "soln": "liquid",
    "drop": "drops", "drops": "drops",
    "inj": "injection", "injection": "injection", "infusion": "injection",
    "vial": "injection", "ampoule": "injection", "amp": "injection", "iv": "injection",
    "cream": "topical", "gel": "topical", "ointment": "topical", "oint": "topical",
    "lotion": "topical", "emulsion": "topical", "dusting": "topical",
    "inhaler": "inhaled", "rotacap": "inhaled", "rotacaps": "inhaled",
    "respules": "inhaled", "transcaps": "inhaled", "nebuliser": "inhaled",
    "sachet": "powder", "powder": "powder", "granules": "powder",
    "spray": "spray",
}

# Words that never identify a variant: flavours, packaging, marketing filler.
NOISE_TOKENS = {
    "oral", "sugar", "free", "sf", "mint", "orange", "strawberry", "mango", "banana",
    "pineapple", "vanilla", "cherry", "lemon", "elaichi", "flavour", "flavor",
    "new", "of", "strip", "bottle", "ip", "bp", "usp", "nf", "w", "v", "per", "ml",
    "mg", "mcg", "gm", "g", "iu", "with", "and", "pack", "kit",
}

# Release modifiers. Equivalence requires the same release class.
RELEASE_TOKENS = {
    "sr": "extended", "er": "extended", "xr": "extended", "cr": "extended",
    "mr": "extended", "pr": "extended", "xl": "extended", "la": "extended",
    "cd": "extended", "od": "extended",
    "dr": "delayed", "ec": "delayed",
}
RELEASE_PHRASES = [
    ("prolonged release", "extended"), ("sustained release", "extended"),
    ("extended release", "extended"), ("modified release", "extended"),
    ("controlled release", "extended"), ("delayed release", "delayed"),
    ("enteric coated", "delayed"), ("gastro resistant", "delayed"),
    ("gastro-resistant", "delayed"), ("gastro-resistance", "delayed"),
]

# Doctor shorthand that precedes the brand name.
FORM_PREFIX = {"tab", "tab.", "t.", "cap", "cap.", "caps", "syp", "syp.", "syr", "inj", "inj.",
               "susp", "oint", "drops", "drop", "gel", "cream", "sol"}


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens; splits on space, hyphen, slash, punctuation."""
    return [t for t in re.split(r"[^a-z0-9.%]+", text.lower()) if t and t != "."]


STRENGTH_TOKEN = re.compile(r"^\d+(?:\.\d+)?(mg|mcg|g|gm|ml|iu|%|k)?$")

def split_brand(name: str) -> tuple[str, list[str], list[str]]:
    """Returns (family, variant_tokens, number_tokens) for a brand or typed name."""
    toks = [t.rstrip(".") for t in tokenize(name)]
    toks = [t for t in toks if t]
    # drop leading doctor prefix: "Tab", "Syp", "Inj" ...
    while toks and toks[0] in FORM_TOKENS and len(toks) > 1:
        toks = toks[1:]
    if not toks:
        return "", [], []
    family = toks[0]
    rest = toks[1:]
    # 'B-Long', 'C-Axet', 'T Bact': fold a 1–2 letter lead into the family
    if len(family) <= 2 and family.isalpha() and rest and rest[0].isalpha():
        family = family + rest[0]
        rest = rest[1:]
    variants, numbers = [], []
    for t in rest:
        if STRENGTH_TOKEN.match(t):
            n = re.match(r"\d+(?:\.\d+)?", t).group(0)
            numbers.append(f"{float(n):.4f}".rstrip("0").rstrip("."))
        elif t in FORM_TOKENS or t in NOISE_TOKENS:
            continue
        else:
            variants.append(t)
    return family, variants, numbers



def form_group_of(text: str | None) -> str | None:
    """First recognised dosage-form group in free text, else None."""
    if not text:
        return None
    low = text.lower()
    for tok in tokenize(low):
        tok = tok.rstrip(".")
        if tok in FORM_TOKENS:
            return FORM_TOKENS[tok]
    return None


def release_class(text: str) -> str:
    low = text.lower()
    for phrase, cls in RELEASE_PHRASES:
        if phrase in low:
            return cls
    for tok in tokenize(low):
        if tok in RELEASE_TOKENS:
            return RELEASE_TOKENS[tok]
    return "immediate"


# ---------------------------------------------------------------------------
# Strengths
# ---------------------------------------------------------------------------
_UNIT_RE = r"(mg|mcg|µg|ug|gm|g|iu|i\.u\.|units?|%|ml)"
STRENGTH_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + _UNIT_RE, re.I)
CONC_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|iu)\s*(?:/|per)\s*(\d+(?:\.\d+)?)?\s*(ml|g|gm)", re.I
)
NUMBER_RE = re.compile(r"(?<![a-z])(\d+(?:\.\d+)?)(?![a-z]*\d)", re.I)


def _to_mg(value: float, unit: str) -> tuple[float, str]:
    unit = unit.lower().replace("i.u.", "iu").rstrip("s")
    if unit in ("g", "gm"):
        return value * 1000, "mg"
    if unit in ("mcg", "µg", "ug"):
        return value / 1000, "mg"
    if unit == "unit":
        return value, "iu"
    return value, unit


def _fmt(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".")


def strength_key(raw: str | None) -> str | None:
    """
    Canonical strength string used for equality checks.
      '500 mg' -> '500mg', '1g' -> '1000mg', '75mcg' -> '0.075mg',
      '30mg/5ml' -> '6mg/ml', '1% w/w' -> '1%', '60000 IU' -> '60000iu'
    Returns None when no strength is present.
    """
    if not raw:
        return None
    s = str(raw).strip()
    m = CONC_RE.search(s)
    if m:
        v, u = _to_mg(float(m.group(1)), m.group(2))
        denom = float(m.group(3) or 1)
        if denom:
            return f"{_fmt(v / denom)}{u}/ml"
    m = STRENGTH_RE.search(s)
    if m:
        v, u = _to_mg(float(m.group(1)), m.group(2))
        return f"{_fmt(v)}{u}"
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", s)
    if m:
        return f"{_fmt(float(m.group(1)))}mg"
    return None


PER_VOLUME_RE = re.compile(r"(?:per|/)\s*(\d+(?:\.\d+)?)\s*ml", re.I)


def per_volume(text: str) -> float | None:
    """'... Oral Suspension IP per 5ml' -> 5.0 (dose volume the mg figures refer to)."""
    m = PER_VOLUME_RE.search(text)
    return float(m.group(1)) if m else None


def to_concentration(key: str | None, volume_ml: float | None) -> str | None:
    """'200mg' with 5 ml -> '40mg/ml'. Leaves concentrations and unknowns unchanged."""
    if not key or not volume_ml or "/" in key:
        return key
    m = re.match(r"(\d+(?:\.\d+)?)(mg|iu)$", key)
    if not m:
        return key
    return f"{_fmt(float(m.group(1)) / volume_ml)}{m.group(2)}/ml"


def numbers_in(text: str) -> set[str]:
    """Bare numbers in a brand name ('Telma-CT 40/12.5' -> {'40','12.5'})."""
    out = set()
    for m in re.finditer(r"\d+(?:\.\d+)?", text):
        out.add(_fmt(float(m.group(0))))
    return out


def number_of(key: str | None) -> str | None:
    """Numeric part of a strength key: '0.075mg' -> '0.075', '6mg/ml' -> '6'."""
    if not key:
        return None
    m = re.match(r"\d+(?:\.\d+)?", key)
    return m.group(0) if m else None


# ---------------------------------------------------------------------------
# Salts
# ---------------------------------------------------------------------------
SALT_SYNONYMS: dict[str, str] = {
    "acetaminophen": "paracetamol",
    "amoxycillin": "amoxicillin",
    "cefalexin": "cephalexin",
    "frusemide": "furosemide",
    "clavulanate": "clavulanic acid",
    "albuterol": "salbutamol",
    "levalbuterol": "levosalbutamol",
    "glyburide": "glibenclamide",
    "thyroxine": "levothyroxine",
    "l-thyroxine": "levothyroxine",
    "l thyroxine": "levothyroxine",
    "chlorphenamine": "chlorpheniramine",
    "chlorpheniramine maleate": "chlorpheniramine",
    "vitamin d3": "cholecalciferol",
    "methylcobalamine": "methylcobalamin",
    "mecobalamin": "methylcobalamin",
    "valproate": "valproic acid",
    "acetylsalicylic acid": "aspirin",
    "co-trimoxazole": "sulfamethoxazole + trimethoprim",
    "cotrimoxazole": "sulfamethoxazole + trimethoprim",
    "hctz": "hydrochlorothiazide",
    "n-acetylcysteine": "acetylcysteine",
    "phenobarbital": "phenobarbitone",
    "nitroglycerin": "nitroglycerine",
    "glucose": "dextrose",
    "vitamin c": "ascorbic acid",
    "vitamin b12": "cyanocobalamin",
    "folate": "folic acid",
    "cetrizine": "cetirizine",
    "cyanocobalamine": "cyanocobalamin",
    "s amlodipine": "s-amlodipine",
    "levamlodipine": "s-amlodipine",
}

# Counter-ions / hydration words stripped to reach the active moiety.
COUNTER_IONS = {
    "hydrochloride", "hcl", "dihydrochloride", "hydrobromide", "sodium", "potassium",
    "calcium", "magnesium", "besylate", "besilate", "maleate", "mesylate", "mesilate",
    "tartrate", "succinate", "fumarate", "phosphate", "sulfate", "trihydrate",
    "dihydrate", "monohydrate", "sesquihydrate", "hemihydrate", "anhydrous", "hyclate",
    "bromide", "dipropionate", "propionate", "furoate", "xinafoate", "embonate",
    "pamoate", "disodium", "monosodium", "trometamol", "tromethamine", "base",
    "acetonide", "valerate", "lysine", "arginine", "olamine", "erbumine",
    "bitartrate", "citrate", "mononitrate", "lactate", "gluconate", "medoxomil",
    "axetil", "proxetil", "pivoxil", "cilexetil", "hydrate", "tartarate",
}
# If only these words remain after stripping, the "counter-ion" was the drug itself
# (potassium chloride, calcium carbonate, zinc sulfate, ferrous ascorbate ...).
INORGANIC = {
    "chloride", "carbonate", "bicarbonate", "hydroxide", "oxide", "iodide", "sulfate",
    "phosphate", "citrate", "gluconate", "lactate", "acetate", "zinc", "ferrous", "ferric",
    "iron", "calcium", "magnesium", "potassium", "sodium", "aluminum", "copper", "selenium",
    "chromium", "manganese", "ascorbate", "fumarate", "bisglycinate", "glycinate",
}
# Ester/prodrug suffixes change the molecule — keep these words.
# (Prodrug esters such as medoxomil/axetil are stripped: the drug is only sold that way.)
KEEP_ESTERS = {"valerate", "dipropionate", "propionate", "furoate", "acetonide", "mononitrate"}


# Dosage/manufacturing words that sometimes leak into salt names.
DOSAGE_WORDS = {
    "tablet", "tablets", "capsule", "capsules", "dispersible", "oral", "suspension", "syrup",
    "injection", "drops", "cream", "gel", "ointment", "solution", "film", "coated",
    "chewable", "prolonged", "sustained", "extended", "modified", "controlled", "release",
    "delayed", "enteric", "effervescent", "paediatric", "pediatric", "dry", "powder", "for",
    "gastro", "resistant", "resistance", "gastro-resistant", "gastro-resistance", "strips",
    "strip", "eye", "ear", "per",
    "sr", "er", "xr", "cr", "mr", "dt", "md", "uncoated", "orally", "disintegrating",
}


def canon_salt(raw: str) -> str:
    """
    Canonical active-ingredient name.
      'Amoxycillin Trihydrate'   -> 'amoxicillin'
      'Potassium Clavulanate'    -> 'clavulanic acid'
      'Ambroxol (30mg/5ml)'      -> 'ambroxol'
      'Potassium Chloride'       -> 'potassium chloride'
      'Telmisartan IP'           -> 'telmisartan'
    """
    s = raw.lower()
    # Single-enantiomer drugs are different products: S(-)Amlodipine 2.5mg ~ Amlodipine 5mg.
    s = re.sub(r"\bs\s*\(\s*-\s*\)\s*", "s-", s)
    s = re.sub(r"\bs\s*-\s*(?=[a-z])", "s-", s)
    s = re.sub(r"\bs\s+(?=(amlodipine|metoprolol|omeprazole|citalopram|pantoprazole)\b)", "s-", s)
    s = re.sub(r"\(.*?\)", " ", s)
    s = s.replace("sulph", "sulf").replace("aluminium", "aluminum")
    s = re.sub(r"\b(ip|bp|usp|ph\.?\s*eur|nf|eq\.?|equivalent to|as)\b", " ", s)
    s = re.sub(r"(?<![a-z])\d+(?:\.\d+)?\s*(mg|mcg|g|iu|ml|%)?(\s*w/w|\s*w/v|\s*v/v)?", " ", s)
    s = re.sub(r"[^a-z0-9\- ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s in SALT_SYNONYMS:
        return SALT_SYNONYMS[s]

    words = [w for w in s.split() if w not in DOSAGE_WORDS]
    s = " ".join(words)
    if s in SALT_SYNONYMS:
        return SALT_SYNONYMS[s]
    kept = [w for w in words if w not in COUNTER_IONS or w in KEEP_ESTERS]
    if kept and not all(w in INORGANIC for w in kept):
        s2 = " ".join(kept)
    else:
        s2 = s
    # 'clavulanate potassium' -> 'clavulanate' -> synonym
    return SALT_SYNONYMS.get(s2, s2)


SPLIT_COMPONENTS = re.compile(r"\s*(?:\+|,|&|\band\b|\bwith\b)\s*", re.I)


def composition_key(components: list[tuple[str, str | None]]) -> str:
    """Order-independent key: 'amoxicillin@500mg|clavulanic acid@125mg'."""
    parts = sorted(f"{canon_salt(s)}@{strength_key(st) or '?'}" for s, st in components if s)
    return "|".join(parts)


def salts_key(components: list[tuple[str, str | None]]) -> str:
    return "|".join(sorted({canon_salt(s) for s, _ in components if s}))


def parse_pack(pack: str | None) -> tuple[float | None, str | None]:
    """
    'strip of 10 tablets'      -> (10, 'unit')
    'bottle of 100 ml Syrup'   -> (100, 'ml')
    "10's"                     -> (10, 'unit')
    '15 ml' / '20g' / '500 gm' -> (15,'ml') / (20,'g') / (500,'g')
    """
    if not pack:
        return None, None
    p = pack.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(ml|gm|g|'s|s\b)?", p)
    if not m:
        return None, None
    qty = float(m.group(1))
    unit = m.group(2) or ""
    if unit == "ml" or (" ml" in p and not unit):
        return qty, "ml"
    if unit in ("g", "gm"):
        return qty, "g"
    return qty, "unit"
