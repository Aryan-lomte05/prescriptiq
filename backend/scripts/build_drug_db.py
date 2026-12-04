"""
Build data/drugs.db — the compact, indexed lookup database used at runtime.

Inputs (checked into git, source of truth):
  data/medicines.json      Indian brand dataset (brand -> composition, MRP, pack)
  data/jan_aushadhi.json   PMBJP product catalog (generic -> MRP, pack)

Run:  python scripts/build_drug_db.py
Takes ~1 minute; output ~60 MB. Runtime memory stays small because nothing
large is held in RAM — queries hit SQLite indexes.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lib.druglex import (  # noqa: E402
    FORM_TOKENS, NOISE_TOKENS, RELEASE_TOKENS, canon_salt, composition_key, form_group_of,
    parse_pack, per_volume, release_class, salts_key, split_brand, strength_key, to_concentration,
)

DATA = ROOT / "data"
TRIPLE_STRENGTH = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g)?\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g)?\s*/\s*\d")
OUT = DATA / "drugs.db"
def brand_components(entry: dict) -> list[list[str]]:
    comps = []
    for c in entry.get("composition") or []:
        raw_salt = c.get("salt") or ""
        st = strength_key(c.get("strength")) or strength_key(raw_salt)
        salt = canon_salt(raw_salt)
        if salt:
            comps.append([salt, st or "", raw_salt.strip()])
    return comps


def ngrams(words: list[str], max_n: int = 5):
    for n in range(min(max_n, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            yield " ".join(words[i:i + n])


def ja_components(entry: dict, vocab: set[str]) -> tuple[list[list[str]], bool]:
    """Parse a PMBJP generic_name into [[salt, strength_key, raw], ...] and certainty."""
    name = entry["generic_name"].replace("\xa0", " ")
    paren_strengths = re.findall(r"\(([^)]*\d[^)]*)\)", name)
    body = re.sub(r"\(.*?\)", " ", name)
    body = re.sub(r"(?i)^combipack of\s+", "", body)
    parts = [p for p in re.split(r"\s*(?:\+|,|&|\band\b|\bwith\b)\s*", body, flags=re.I) if p.strip()]

    comps: list[list[str]] = []
    for part in parts:
        low = part.lower().replace("sulph", "sulf")
        low = re.sub(r"\bs\s*\(\s*-\s*\)\s*", "s-", low)
        low = re.sub(r"\bs\s*-\s*(?=[a-z])", "s-", low)
        words = re.sub(r"[^a-z0-9\- ]", " ", re.sub(r"\d+(?:\.\d+)?", " ", low)).split()
        salt = None
        for g in ngrams(words):
            cs = canon_salt(g)
            if cs in vocab:
                salt = cs
                break
        if not salt:
            continue
        comps.append([salt, strength_key(part) or "", part.strip()])

    # Fill missing strengths: "(20/25 Mg)" or the all_strengths list, in order.
    missing = [c for c in comps if not c[1]]
    if missing:
        fill: list[str] = []
        for ps in paren_strengths:
            unit = re.search(r"(mg|mcg|g|iu)", ps, re.I)
            nums = re.findall(r"\d+(?:\.\d+)?", ps)
            if unit and len(nums) == len(comps):
                fill = [strength_key(n + unit.group(1)) for n in nums]
        if not fill and len(entry.get("all_strengths") or []) == len(comps):
            fill = [strength_key(s) or "" for s in entry["all_strengths"]]
        if fill:
            for c, st in zip(comps, fill):
                if not c[1]:
                    c[1] = st or ""
    # Liquids: "125mg ... per 5 ml" -> mg/ml so they compare with brand concentrations
    vol = per_volume(name)
    if vol:
        for c in comps:
            c[1] = to_concentration(c[1], vol) or ""
    certain = bool(comps) and all(c[1] for c in comps)
    return comps, certain


def main() -> None:
    t0 = time.time()
    meds = json.load(open(DATA / "medicines.json", encoding="utf-8"))["medicines"]
    ja_doc = json.load(open(DATA / "jan_aushadhi.json", encoding="utf-8"))
    ja = ja_doc["jan_aushadhi"]

    if OUT.exists():
        OUT.unlink()
    db = sqlite3.connect(OUT)
    db.executescript("""
        PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE brands(
            id INTEGER PRIMARY KEY, name TEXT, name_lc TEXT, family TEXT, variants TEXT,
            numbers TEXT, form TEXT, release TEXT, components TEXT, comp_key TEXT,
            salts_key TEXT, comp_status TEXT, price REAL, pack_qty REAL, pack_unit TEXT, pack_raw TEXT,
            manufacturer TEXT);
        CREATE TABLE families(family TEXT PRIMARY KEY, n INTEGER);
        CREATE TABLE ja(
            code TEXT PRIMARY KEY, name TEXT, form TEXT, release TEXT, components TEXT,
            comp_key TEXT, salts_key TEXT, certain INTEGER, mrp REAL, pack_qty REAL,
            pack_unit TEXT, pack_raw TEXT, group_name TEXT);
        CREATE TABLE salts(name TEXT PRIMARY KEY, n INTEGER);
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
    """)

    vocab: Counter = Counter()
    seen: set[tuple] = set()
    fam_count: Counter = Counter()
    rows = []
    for m in meds:
        name = (m.get("brand_name") or "").strip()
        comps = brand_components(m)
        if not name or not comps:
            continue
        ckey = composition_key([(c[0], c[1]) for c in comps])
        dedup = (name.lower(), ckey)
        if dedup in seen:
            continue
        seen.add(dedup)
        family, variants, numbers = split_brand(name)
        if not family:
            continue
        qty, unit = parse_pack(m.get("pack_size"))
        # Source CSV only has two composition columns: 3+ ingredient products are truncated.
        if len(comps) == 1:
            comp_status = "complete"
        elif TRIPLE_STRENGTH.search(name):
            comp_status = "truncated"
        else:
            comp_status = "check"   # 2 listed; a third may be missing
        form = form_group_of(name) or form_group_of(m.get("pack_size"))
        for c in comps:
            vocab[c[0]] += 1
        fam_count[family] += 1
        rows.append((
            name, name.lower(), family, " ".join(variants), " ".join(numbers), form,
            release_class(name + " " + (m.get("pack_size") or "")),
            json.dumps(comps), ckey, salts_key([(c[0], c[1]) for c in comps]), comp_status,
            m.get("price_inr"), qty, unit, m.get("pack_size"), m.get("manufacturer"),
        ))
    db.executemany("INSERT INTO brands(name,name_lc,family,variants,numbers,form,release,"
                   "components,comp_key,salts_key,comp_status,price,pack_qty,pack_unit,pack_raw,"
                   "manufacturer) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO families VALUES (?,?)", fam_count.items())

    # JA single-word salts join the vocabulary so generic-only molecules are
    # recognised. (Multi-word JA salt_name values are often several drugs glued
    # together, which would pollute the vocabulary.)
    for e in ja:
        cs = canon_salt(e.get("salt_name") or "")
        if cs and " " not in cs:
            vocab[cs] += 1
    vocab_set = set(vocab)

    ja_rows, uncertain = [], 0
    for e in ja:
        comps, certain = ja_components(e, vocab_set)
        if not comps:
            cs = canon_salt(e.get("salt_name") or "")
            comps = [[cs, strength_key(e.get("strength")) or "", e.get("salt_name") or ""]] if cs else []
            certain = False
        uncertain += not certain
        qty, unit = parse_pack(e.get("unit_size_raw"))
        mrp = e.get("mrp_per_strip") or None  # 0.0 means "price pending" in PMBJP
        form = FORM_TOKENS.get((e.get("form") or "").lower()) or form_group_of(e["generic_name"])
        ja_rows.append((
            e["drug_code"], e["generic_name"].replace("\xa0", " ").strip(), form,
            release_class(e["generic_name"]), json.dumps(comps),
            composition_key([(c[0], c[1]) for c in comps]),
            salts_key([(c[0], c[1]) for c in comps]), int(certain), mrp, qty, unit,
            e.get("unit_size_raw"), e.get("group_name"),
        ))
    db.executemany("INSERT INTO ja VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", ja_rows)
    db.executemany("INSERT INTO salts VALUES (?,?)", vocab.items())

    meta = {
        "brands_source": "Indian Medicine Dataset (A–Z India medicines, community-compiled)",
        "brands_count": str(len(rows)),
        "ja_source": ja_doc.get("source", "PMBJP Jan Aushadhi product catalog"),
        "ja_source_url": ja_doc.get("source_url", "https://janaushadhi.gov.in"),
        "ja_ingested_at": ja_doc.get("ingested_at", ""),
        "ja_count": str(len(ja_rows)),
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    db.executemany("INSERT INTO meta VALUES (?,?)", meta.items())
    db.executescript("""
        CREATE INDEX ix_brands_family ON brands(family);
        CREATE INDEX ix_brands_name ON brands(name_lc);
        CREATE INDEX ix_brands_comp ON brands(comp_key);
        CREATE INDEX ix_ja_comp ON ja(comp_key);
        CREATE INDEX ix_ja_salts ON ja(salts_key);
        ANALYZE;
    """)
    db.commit()
    db.execute("VACUUM")
    db.close()
    print(f"brands={len(rows)} families={len(fam_count)} ja={len(ja_rows)} "
          f"(uncertain composition: {uncertain}) salts={len(vocab)} "
          f"-> {OUT} ({OUT.stat().st_size // 2**20} MB) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
