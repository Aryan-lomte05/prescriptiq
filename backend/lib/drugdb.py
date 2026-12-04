"""
Runtime medicine resolver over data/drugs.db (built by scripts/build_drug_db.py).

Design principles
  * Never guess silently. When the name or the variant is uncertain, return the
    best candidate WITH alternatives and needs_confirmation=True, so the patient
    picks what is printed on their strip.
  * A Jan Aushadhi product is called an equivalent only when every active
    ingredient AND every strength match, in the same dosage-form group and the
    same release type (plain vs SR/ER vs EC/DR).
  * Prices are compared per tablet / per ml — never per "strip", because strip
    sizes differ (5, 6, 10, 15, 20 ...).
  * Memory stays small: only the family name list (~120k short strings) and the
    salt vocabulary live in RAM; everything else is an indexed SQLite query.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein

from lib.druglex import (
    FORM_TOKENS, canon_salt, composition_key, form_group_of, number_of, release_class,
    split_brand, strength_key, tokenize,
)

logger = logging.getLogger("prescriptiq.drugdb")

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "drugs.db"
_local = threading.local()

ALT_MARGIN = 10          # candidates within this many points are "also plausible"
MIN_FUZZY_LEN = 4        # never typo-correct names shorter than this
SOFT_VARIANTS = {"sr", "er", "xr", "cr", "mr", "pr", "od", "xl", "dt", "md", "ec", "dr"}


# ---------------------------------------------------------------------------
# Connection + small in-memory indexes
# ---------------------------------------------------------------------------
def _conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        if not DB_PATH.exists():
            raise RuntimeError(f"{DB_PATH} missing — run: python scripts/build_drug_db.py")
        c = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        c.row_factory = sqlite3.Row
        _local.conn = c
    return c


@lru_cache(maxsize=1)
def _families() -> tuple[list[str], frozenset[str]]:
    rows = [r[0] for r in _conn().execute("SELECT family FROM families")]
    return rows, frozenset(rows)


@lru_cache(maxsize=1)
def _salt_vocab() -> frozenset[str]:
    return frozenset(r[0] for r in _conn().execute("SELECT name FROM salts"))


@lru_cache(maxsize=1)
def metadata() -> dict:
    return {r[0]: r[1] for r in _conn().execute("SELECT key, value FROM meta")}


def warm() -> None:
    """Load the small in-memory indexes once at startup."""
    _families()
    _salt_vocab()
    metadata()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _close(a: str, b: str) -> bool:
    """Token equality tolerant to one OCR slip on longer tokens."""
    return a == b or (min(len(a), len(b)) >= 4 and Levenshtein.distance(a, b) <= 1)


def _max_edits(word: str) -> int:
    return 0 if len(word) < MIN_FUZZY_LEN else (1 if len(word) <= 6 else 2)


def _unit_price(price, qty, unit) -> tuple[float | None, str | None]:
    if price and qty and qty > 0 and unit in ("unit", "ml", "g"):
        return round(price / qty, 4), unit
    return None, None


def _components(row) -> list[dict]:
    return [{"salt": c[0], "strength": c[1] or None, "label": c[2]} for c in json.loads(row["components"])]


def _brand_view(row, score: float | None = None) -> dict:
    ppu, unit = _unit_price(row["price"], row["pack_qty"], row["pack_unit"])
    out = {
        "id": row["id"],
        "name": row["name"],
        "manufacturer": row["manufacturer"],
        "components": _components(row),
        "composition_key": row["comp_key"],
        # complete | check (2 listed, a 3rd may be missing in source data) | truncated
        "composition_status": row["comp_status"],
        "form": row["form"],
        "release": row["release"],
        "mrp": row["price"],
        "pack": row["pack_raw"],
        "pack_qty": row["pack_qty"],
        "price_per_unit": ppu,
        "price_unit": unit,
    }
    if score is not None:
        out["score"] = round(score, 1)
    return out


# ---------------------------------------------------------------------------
# Generic (salt-name) input
# ---------------------------------------------------------------------------
def _parse_generic(text: str, fuzzy: bool = False) -> list[tuple[str, str | None]] | None:
    """
    'Paracetamol 500mg'                   -> [('paracetamol','500mg')]
    'Amoxicillin + Clavulanic acid 625'   -> [('amoxicillin',None),('clavulanic acid','625mg')]
    Returns None unless EVERY part is a known salt (exact, or 1–2 typos on long words).
    """
    vocab = _salt_vocab()
    body = re.sub(r"^\s*(tab|tabs|cap|caps|syp|syr|inj|susp)\.?\s+", "", text.lower())
    parts = [p for p in re.split(r"\s*(?:\+|,|&|\band\b|\bwith\b)\s*", body) if p.strip()]
    out = []
    for part in parts:
        words = [w for w in re.sub(r"[^a-z\- ]", " ", re.sub(r"\d+(\.\d+)?\s*[a-z%]*", " ", part)).split()
                 if w not in FORM_TOKENS]
        if not words:
            return None
        cand = canon_salt(" ".join(words))
        if cand not in vocab:
            # typo tolerance only for long single-word salts ('paracetmol')
            if fuzzy and len(words) == 1 and len(words[0]) >= 7:
                hit = process.extractOne(words[0], list(vocab), scorer=fuzz.ratio, score_cutoff=85)
                if not hit or Levenshtein.distance(words[0], hit[0]) > 2:
                    return None
                cand = hit[0]
            else:
                return None
        st = strength_key(part)
        if st is None:                       # 'Amlodipine 5' -> bare number means mg
            m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)(?![\d.])", part)
            st = strength_key(m.group(1)) if m else None
        out.append((cand, st))
    return out or None


# ---------------------------------------------------------------------------
# Brand scoring
# ---------------------------------------------------------------------------
def _score(row, edits: int, in_vars: list[str], in_nums: set[str], in_form: str | None) -> float:
    s = 100.0 - 12.0 * edits
    row_vars = row["variants"].split() if row["variants"] else []
    for v in in_vars:
        if not any(_close(v, rv) for rv in row_vars):
            s -= 35                       # patient's strip says something this entry lacks
    for rv in row_vars:
        if not any(_close(rv, v) for v in in_vars):
            s -= 4 if rv in SOFT_VARIANTS else 15
    row_nums = set(row["numbers"].split()) if row["numbers"] else set()
    comp_nums = {number_of(c[1]) for c in json.loads(row["components"]) if c[1]}
    if in_nums:
        s += 5 if in_nums <= (row_nums | comp_nums) else -45
    elif row_nums:
        s -= 3
    if in_form and row["form"] and in_form != row["form"]:
        s -= 40
    elif not in_form and row["form"] not in (None, "solid"):
        s -= 4
    return s


def _family_candidates(family: str, tokens_joined: str | None) -> list[tuple[str, int]]:
    fams, famset = _families()
    if family in famset:
        return [(family, 0)]
    out: list[tuple[str, int]] = []
    for probe in filter(None, [family, tokens_joined]):
        limit = _max_edits(probe)
        if not limit:
            continue
        for cand, _, _ in process.extract(probe, fams, scorer=fuzz.ratio, limit=6, score_cutoff=70):
            d = Levenshtein.distance(probe, cand)
            if d <= limit and cand[0] == probe[0]:   # OCR rarely gets the first letter wrong
                out.append((cand, d))
    if tokens_joined and tokens_joined in famset:
        out.append((tokens_joined, 0))
    return sorted(set(out), key=lambda x: x[1])[:4]


def resolve(text: str, strength: str | None = None, form: str | None = None) -> dict:
    """
    Resolve a medicine name as written on a prescription.

    Returns {
      kind: 'brand' | 'generic' | 'unmatched',
      match: brand view | None,
      components: [{salt, strength}],
      alternatives: [brand view] (other plausible readings, distinct compositions),
      needs_confirmation: bool,
      confidence: 'high' | 'medium' | 'low' | 'none',
      reason: str
    }
    """
    text = (text or "").strip()
    unmatched = {"kind": "unmatched", "match": None, "components": [], "alternatives": [],
                 "needs_confirmation": True, "confidence": "none", "confirm_reason": "not_found"}
    if len(text) < 2:
        return unmatched

    in_form = form_group_of(text) or form_group_of(form)

    full = text if not strength else f"{text} {strength}"

    def as_generic(parsed, conf: str) -> dict:
        comps = [{"salt": s, "strength": st} for s, st in parsed]
        missing = any(c["strength"] is None for c in comps)
        return {"kind": "generic", "match": None, "components": comps, "alternatives": [],
                "needs_confirmation": conf != "high" or missing,
                "confirm_reason": "typo" if conf != "high" else "strength_missing" if missing else "none",
                "confidence": conf, "form": in_form, "release": release_class(full),
                "composition_key": composition_key(parsed)}

    # 1) Generic / salt-name input, exact spelling
    generic = _parse_generic(full)
    if generic:
        return as_generic(generic, "high")

    # 2) Brand input
    family, in_vars, in_nums = split_brand(text)
    if strength:
        n = number_of(strength_key(strength))
        if n:
            in_nums.append(n)
    toks = [t for t in tokenize(text) if t not in FORM_TOKENS]
    joined = (toks[0] + toks[1]) if len(toks) >= 2 and toks[1].isalpha() else None
    if not family:
        return unmatched

    scored = []
    for fam, edits in _family_candidates(family, joined):
        # if we matched the joined form ("cr ocin" -> "crocin"), the 2nd token is not a variant
        vars_ = in_vars[1:] if fam == joined and in_vars else in_vars
        for row in _conn().execute("SELECT * FROM brands WHERE family = ? LIMIT 600", (fam,)):
            scored.append((_score(row, edits, vars_, set(in_nums), in_form), edits, row))
    scored.sort(key=lambda x: -x[0])
    if not scored or scored[0][0] < 45:
        # 3) Last resort: ingredient name with a small typo ('paracetmol 500')
        generic = _parse_generic(full, fuzzy=True)
        if generic:
            return as_generic(generic, "medium")
        return unmatched
    best_score, best_edits, best = scored[0]

    # Bare brand ("Crocin", "Dolo") says nothing about strength or variant:
    # surface every distinct composition nearby and let the patient choose.
    margin = ALT_MARGIN if (in_nums or in_vars) else 30
    alts, seen = [], {best["comp_key"]}
    for sc, _, row in scored[1:]:
        if sc < best_score - margin or len(alts) >= 5:
            break
        if row["comp_key"] not in seen:
            seen.add(row["comp_key"])
            alts.append(_brand_view(row, sc))

    needs = bool(alts) or best_edits > 0 or best_score < 80
    if best_edits == 0 and best_score >= 80 and not alts:
        conf = "high"
    elif best_score >= 70:
        conf = "medium"
    else:
        conf = "low"
    reason = ("none" if conf == "high" else "typo" if best_edits else
              "several_versions" if alts else "closest")
    return {"kind": "brand", "match": _brand_view(best, best_score), "components": _components(best),
            "alternatives": alts, "needs_confirmation": needs, "confidence": conf,
            "confirm_reason": reason,
            "form": best["form"] or in_form, "release": best["release"],
            "composition_key": best["comp_key"]}


def brand_by_id(brand_id: int) -> dict | None:
    row = _conn().execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone()
    return _brand_view(row) if row else None


# ---------------------------------------------------------------------------
# Jan Aushadhi equivalence
# ---------------------------------------------------------------------------
def _ja_view(row) -> dict:
    ppu, unit = _unit_price(row["mrp"], row["pack_qty"], row["pack_unit"])
    return {
        "code": row["code"], "name": row["name"], "form": row["form"], "release": row["release"],
        "mrp": row["mrp"], "pack": row["pack_raw"], "pack_qty": row["pack_qty"],
        "price_per_unit": ppu, "price_unit": unit, "price_pending": row["mrp"] is None,
        "components": json.loads(row["components"]),
    }


def find_generic(composition_key_: str, form: str | None, release: str | None = None) -> dict:
    """
    Jan Aushadhi lookup for an exact composition.

    Returns {
      status: 'exact' | 'same_ingredients_different_strength' | 'none',
      product: ja view | None,
      others: [ja view]  (different strengths of the same ingredients, for information only)
    }
    """
    # Enteric coating (EC / DR / gastro-resistant) is a coating, not a different
    # dose profile; only extended-release must match exactly.
    def rel(r):
        return "extended" if r == "extended" else "standard"
    release = rel(release or "immediate")
    exact = []
    for row in _conn().execute("SELECT * FROM ja WHERE comp_key = ? AND certain = 1", (composition_key_,)):
        if form and row["form"] and row["form"] != form:
            continue
        if rel(row["release"]) != release:
            continue
        exact.append(_ja_view(row))
    if exact:
        priced = [e for e in exact if e["price_per_unit"] is not None]
        best = min(priced, key=lambda e: e["price_per_unit"]) if priced else exact[0]
        return {"status": "exact", "product": best, "others": []}

    salts = "|".join(sorted({p.split("@")[0] for p in composition_key_.split("|")}))
    others = [_ja_view(r) for r in _conn().execute("SELECT * FROM ja WHERE salts_key = ? LIMIT 8", (salts,))
              if not form or not r["form"] or r["form"] == form]
    if others:
        return {"status": "same_ingredients_different_strength", "product": None, "others": others}
    return {"status": "none", "product": None, "others": []}


def compare_prices(brand: dict | None, generic: dict | None) -> dict | None:
    """Per-unit comparison; None when units are not comparable or a price is missing."""
    if not brand or not generic:
        return None
    bp, gp = brand.get("price_per_unit"), generic.get("price_per_unit")
    if bp is None or gp is None or brand.get("price_unit") != generic.get("price_unit"):
        return None
    saving = bp - gp
    return {
        "unit": brand["price_unit"],
        "brand_per_unit": round(bp, 2),
        "generic_per_unit": round(gp, 2),
        "saving_per_unit": round(saving, 2),
        "saving_percent": round(100 * saving / bp) if bp > 0 else 0,
    }


def same_composition(composition_key_: str, form: str | None, release: str | None,
                     exclude_id: int | None = None, limit: int = 3) -> dict | None:
    """
    Other brands whose listed composition is identical (same ingredients and
    strengths, same form group and release type), priced per unit.
    Useful even when no Jan Aushadhi product exists: any pharmacy stocks these.
    """
    ext = (release or "immediate") == "extended"
    rows = _conn().execute(
        "SELECT * FROM brands WHERE comp_key = ? AND (? IS NULL OR form = ?) LIMIT 400",
        (composition_key_, form, form),
    ).fetchall()
    views = []
    for r in rows:
        if (r["release"] == "extended") != ext or r["id"] == exclude_id:
            continue
        v = _brand_view(r)
        if v["price_per_unit"] is not None:
            views.append(v)
    if len(views) < 2:
        return None
    views.sort(key=lambda v: v["price_per_unit"])
    prices = [v["price_per_unit"] for v in views]
    mid = prices[len(prices) // 2]
    return {
        "count": len(views),
        "unit": views[0]["price_unit"],
        "min_per_unit": round(prices[0], 2),
        "median_per_unit": round(mid, 2),
        "max_per_unit": round(prices[-1], 2),
        "cheapest": [{"name": v["name"], "manufacturer": v["manufacturer"],
                      "price_per_unit": round(v["price_per_unit"], 2), "mrp": v["mrp"],
                      "pack": v["pack"]} for v in views[:limit]],
    }


def autocomplete(q: str, limit: int = 10) -> list[dict]:
    q = (q or "").strip().lower()
    if len(q) < 2:
        return []
    rows = _conn().execute(
        # word-boundary matches first, then brands with many variants (a proxy for how
        # widely a brand is sold), then shorter names
        "SELECT b.id, b.name, b.comp_key FROM brands b LEFT JOIN families f ON f.family = b.family "
        "WHERE b.name_lc >= ? AND b.name_lc < ? "
        "ORDER BY (substr(b.name_lc, ?, 1) IN (' ', '-')) DESC, coalesce(f.n, 0) DESC, length(b.name) "
        "LIMIT ?",
        (q, q + "￿", len(q) + 1, limit),
    ).fetchall()
    return [{"id": r["id"], "name": r["name"],
             "composition": " + ".join(p.replace("@", " ").title().replace("Mg", "mg").replace("Ml", "ml").replace("Mcg", "mcg")
                                     for p in r["comp_key"].split("|"))} for r in rows]


__all__ = ["resolve", "brand_by_id", "find_generic", "compare_prices", "autocomplete",
           "metadata", "warm", "release_class"]
