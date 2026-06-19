# lib/consensus.py
"""
Dual-Model Consensus Engine for PrescriptIQ.

The primary problem this solves — the "Andial case":

  Groq reads: "Andil"   → fails resolver (token plausibility gate — 'andil' vs 'andial')
  Qwen reads: "ANDML"   → fails resolver ('andml' → Admol is wrong)

  Consensus: both strings independently fuzzy-match "Andial 2mg Tablet" in the
  top-10 candidate list. When a DB entry appears in BOTH models' candidate lists,
  it gets a consensus bonus. The combined score pushes "Andial" over the threshold
  that neither model alone could cross.

Algorithm:
  1. Run RELAXED fuzzy on both reads (no plausibility gate, score_cutoff=55)
     to get top-N candidate indices from the 246k DB.
  2. Find intersection: candidates that appear in BOTH lists.
  3. Score = (score_a + score_b) / 2  +  CONSENSUS_BONUS (10 pts)
  4. If combined score >= CONSENSUS_THRESHOLD → consensus_verified
  5. If no intersection → report disagreement (both models' best guesses shown).

Resolution states surfaced to the caller:
  consensus_verified    — both models agree on same DB entry
  model_a_only          — only Groq found a match (Qwen failed/silent)
  model_b_only          — only Qwen found a match (Groq failed/silent)
  disagreement          — both found matches, different entries, no overlap
  unresolved            — neither model found anything safe
"""
import re
import logging
from functools import lru_cache
from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein

from lib.resolver import (
    _load_medicine_db,
    _build_medicine_name_index,
    _load_jan_aushadhi_db,
    resolve_brand,
    normalize_brand_name,
    extract_form_prefix,
    form_mismatch_penalty,
    FUZZY_CONFIRM_THRESHOLD,
    FUZZY_REVIEW_THRESHOLD,
)

logger = logging.getLogger("prescriptiq.consensus")

# ---------------------------------------------------------------------------
# Consensus tuning constants
# ---------------------------------------------------------------------------
CONSENSUS_BONUS          = 10.0   # Points added when both models point to same entry
CONSENSUS_THRESHOLD      = 80.0   # Combined score needed for consensus_verified
RELAXED_SCORE_CUTOFF     = 55     # Lower than resolver's 70 — allows weaker candidates in
CANDIDATE_LIMIT          = 15     # Top-N candidates to compare between models


# ---------------------------------------------------------------------------
# Core: relaxed candidate search (no plausibility gate)
# ---------------------------------------------------------------------------
def _relaxed_candidates(name: str) -> list[tuple[str, float, int]]:
    """
    Returns top-CANDIDATE_LIMIT fuzzy matches for `name` against the 246k DB,
    with a RELAXED score cutoff and NO plausibility gate.

    This is intentionally more permissive than resolve_brand() — the
    consensus bonus is what makes agreement trustworthy.

    Returns: [(db_brand_name, score, index), ...]
    """
    normalized_names, _raw_names, medicines = _build_medicine_name_index()
    norm = normalize_brand_name(name)
    if not norm or len(norm) < 3:
        return []

    input_form = extract_form_prefix(name)

    results = process.extract(
        norm,
        normalized_names,
        scorer=fuzz.token_sort_ratio,
        limit=CANDIDATE_LIMIT,
        score_cutoff=RELAXED_SCORE_CUTOFF,
    )

    # Apply form penalty (still needed to avoid syrup→tablet absurdities)
    adjusted = []
    for r_str, r_score, r_idx in results:
        db_brand = medicines[r_idx].get("brand_name", "")
        penalty  = form_mismatch_penalty(input_form, db_brand)
        adjusted_score = r_score + penalty
        if adjusted_score >= RELAXED_SCORE_CUTOFF:
            adjusted.append((db_brand, adjusted_score, r_idx))

    adjusted.sort(key=lambda x: -x[1])
    return adjusted


# ---------------------------------------------------------------------------
# Bridge token plausibility (inlined to avoid circular import with resolver)
# ---------------------------------------------------------------------------
def _bridge_token_plausible(input_str: str, db_brand_name: str) -> bool:
    """
    Minimal token plausibility check for the bridge gate.
    Inlined here (not imported from resolver) to avoid circular imports:
    consensus.py ← resolver.py imports → consensus.py at hot-reload time.

    At least one 4+ char non-formulation token from input_str must appear
    as a substring of db_brand_name, or be within 1 Levenshtein edit of
    any 5+ char token in db_brand_name.
    """
    SKIP_TOKENS = {"tablet", "capsule", "syrup", "cream", "gel", "injection",
                   "inj", "tab", "cap", "syp", "oint", "susp"}
    inp_tokens = [t for t in re.split(r"[\s\-]+", input_str.lower()) if len(t) >= 4]
    inp_tokens = [t for t in inp_tokens if t not in SKIP_TOKENS]
    if not inp_tokens:
        return False
    db_lower = db_brand_name.lower()
    db_tokens = [t for t in re.split(r"[\s\-]+", db_lower)
                 if not re.match(r"^[\d.]+(?:mg|ml|mcg|iu|%)?$", t)]
    for inp_tok in inp_tokens:
        for db_tok in db_tokens:
            if inp_tok in db_tok or db_tok in inp_tok:
                return True
            tok_max = max(len(inp_tok), len(db_tok))
            if tok_max >= 4:
                try:
                    from rapidfuzz.distance import Levenshtein
                    max_dist = 2 if tok_max >= 6 else 1
                    if Levenshtein.distance(inp_tok, db_tok) <= max_dist:
                        return True
                except ImportError:
                    pass
    return False


# ---------------------------------------------------------------------------
# Core: phonetic bridge
# ---------------------------------------------------------------------------
def _phonetic_bridge(name_a: str, name_b: str) -> str | None:
    """
    For the Andial case: find the DB entry that BOTH 'Andil' AND 'ANDML'
    phonetically approximate.

    Strategy: take union of top-CANDIDATE_LIMIT candidates for each name,
    find indices that appear in BOTH lists.
    Returns the DB brand_name of the best bridging entry, or None.

    SAFETY: The bridge result is validated through token plausibility before
    being returned. This prevents Vizylac→Vilact style cross-family bridges
    where string similarity is coincidental, not pharmacological.
    """
    _norm_names, _raw_names, medicines = _build_medicine_name_index()

    cands_a = {idx: score for _, score, idx in _relaxed_candidates(name_a)}
    cands_b = {idx: score for _, score, idx in _relaxed_candidates(name_b)}

    # Intersection
    common_idxs = set(cands_a.keys()) & set(cands_b.keys())
    if not common_idxs:
        return None

    # Score by average + consensus bonus, sorted descending
    scored = []
    for idx in common_idxs:
        combined = (cands_a[idx] + cands_b[idx]) / 2.0 + CONSENSUS_BONUS
        scored.append((combined, idx))
    scored.sort(key=lambda x: -x[0])

    # How similar are the two raw OCR reads to each other?
    # If they're very different (e.g. "Zovia gold" vs "Zocvin Cold Syrup"),
    # the bridge could be pulling a hallucination through. In that case,
    # require the bridge target to be plausible against BOTH reads, not just one.
    raw_similarity = fuzz.ratio(name_a.lower(), name_b.lower())
    high_divergence = raw_similarity < 50  # models saw very different things

    # Iterate candidates in rank order — return first that passes token plausibility
    for combined_score, idx in scored:
        if combined_score < CONSENSUS_THRESHOLD:
            break

        bridge_brand = medicines[idx].get("brand_name", "")
        if not bridge_brand:
            continue

        # Gate: at least one input name must be token-plausible against bridge target.
        # Blocks Vizylac→Vilact. Allows Andil→Andial (shared 'andi' prefix).
        plaus_a = _bridge_token_plausible(name_a, bridge_brand)
        plaus_b = _bridge_token_plausible(name_b, bridge_brand)

        # When the two models read very different things (high divergence),
        # BOTH reads must be plausible against the bridge target.
        # This blocks "Zovia gold"/"Zocvin Cold Syrup" → "Zocvin Cold Syrup"
        # because "Zovia gold" is not token-plausible against "Zocvin Cold Syrup".
        if high_divergence:
            if plaus_a and plaus_b:
                logger.debug(f"[Bridge] Both-plausible (high-divergence case): '{name_a}'/'{name_b}' → '{bridge_brand}'")
                return bridge_brand
            else:
                logger.info(
                    f"[Bridge] HIGH DIVERGENCE GUARD blocked: '{name_a}'/'{name_b}' → '{bridge_brand}' "
                    f"(raw_sim={raw_similarity:.0f}, plaus_a={plaus_a}, plaus_b={plaus_b})"
                )
        else:
            if plaus_a or plaus_b:
                logger.debug(f"[Bridge] Token plausibility PASSED: '{name_a}'/'{name_b}' → '{bridge_brand}'")
                return bridge_brand
            else:
                logger.info(
                    f"[Bridge] Token plausibility FAILED: '{name_a}'/'{name_b}' → '{bridge_brand}' "
                    f"— bridge blocked (score={combined_score:.1f})"
                )

    return None

# ---------------------------------------------------------------------------
# Main consensus function
# ---------------------------------------------------------------------------
def build_consensus(
    groq_medicines: list[dict],
    qwen_medicines: list[dict],
) -> list[dict]:
    """
    Given the medicine lists from both models for the SAME image,
    returns a consensus list where each entry has:

    {
      "name":              str,          # Resolved/bridged name
      "raw_groq":          str | None,   # What Groq read
      "raw_qwen":          str | None,   # What Qwen read
      "resolution_state":  str,          # see module docstring
      "consensus_score":   float,        # Combined score (0–110)
      "match":             dict | None,  # Full medicine DB entry
      "composition_str":   str,
      "price_inr":         float | None,
      "jan_aushadhi":      dict | None,
      "form":              str | None,
      "strength":          str | None,
      "frequency":         str | None,
    }
    """
    _norm_names, _raw_names, medicines = _build_medicine_name_index()
    ja_db = _load_jan_aushadhi_db()

    def _ja_lookup(comp_str: str) -> dict | None:
        if not comp_str or not ja_db:
            return None
        best_score = 0
        best = None
        for entry in ja_db:
            ja_salt = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower()
            if not ja_salt:
                continue
            sc = fuzz.token_sort_ratio(comp_str.lower(), ja_salt)
            if sc > best_score:
                best_score, best = sc, entry
        return best if best_score >= 70 else None

    def _enrich(match: dict | None) -> tuple[str, float | None, dict | None]:
        """Returns (composition_str, price_inr, ja_entry)"""
        if not match:
            return "", None, None
        comp_str = match.get("composition_str", "")
        if not comp_str and match.get("composition"):
            comp = match["composition"]
            if isinstance(comp, list):
                comp_str = " + ".join(
                    f"{c.get('salt','')} {c.get('strength','')}".strip()
                    for c in comp if isinstance(c, dict)
                )
        price_inr = match.get("price_inr")
        try:
            price_inr = float(price_inr) if price_inr else None
        except Exception:
            price_inr = None
        return comp_str, price_inr, _ja_lookup(comp_str)

    # ── Step 1: Index Qwen medicines by normalized name for pairing ──────────
    # We try to pair Groq↔Qwen reads that are about the same drug token.
    # Pairing heuristic: within each image, match by position OR by fuzzy
    # similarity of the read names (handle Andil ↔ ANDML).
    qwen_pool = list(qwen_medicines)  # consume as we pair

    results = []

    for groq_med in groq_medicines:
        groq_name = groq_med.get("name", "").strip()
        if not groq_name:
            continue

        # Find the most similar Qwen read for this Groq token
        best_pair_score = 0
        best_pair_idx   = None
        for qi, qm in enumerate(qwen_pool):
            qname = qm.get("name", "").strip()
            if not qname:
                continue
            sim = fuzz.token_sort_ratio(
                normalize_brand_name(groq_name),
                normalize_brand_name(qname)
            )
            if sim > best_pair_score:
                best_pair_score = sim
                best_pair_idx   = qi

        qwen_med  = None
        qwen_name = None
        if best_pair_idx is not None and best_pair_score >= 45:
            # 45 = loose enough to pair "Andil" with "ANDML" (both start with 'and')
            qwen_med  = qwen_pool.pop(best_pair_idx)
            qwen_name = qwen_med.get("name", "").strip()

        # ── Step 2: Individual resolver results ──────────────────────────────
        groq_res = resolve_brand(groq_name)
        qwen_res = resolve_brand(qwen_name) if qwen_name else {"match": None, "score": 0.0, "method": "unmatched"}

        groq_match  = groq_res.get("match")
        qwen_match  = qwen_res.get("match")
        groq_score  = groq_res.get("score", 0.0) * 100
        qwen_score  = qwen_res.get("score", 0.0) * 100
        groq_method = groq_res.get("method", "unmatched")
        qwen_method = qwen_res.get("method", "unmatched")

        # ── Step 3: Consensus logic ──────────────────────────────────────────

        # Case A: Both models resolved to the SAME DB entry → consensus
        if (groq_match and qwen_match and
                groq_match.get("brand_name") == qwen_match.get("brand_name")):
            combined = (groq_score + qwen_score) / 2.0 + CONSENSUS_BONUS
            comp_str, price_inr, ja = _enrich(groq_match)
            logger.info(
                f"[Consensus] AGREE: '{groq_name}' + '{qwen_name}' "
                f"→ '{groq_match.get('brand_name')}' (score={combined:.1f})"
            )
            results.append({
                "name":             groq_match.get("brand_name", groq_name),
                "raw_groq":         groq_name,
                "raw_qwen":         qwen_name,
                "resolution_state": "consensus_verified",
                "consensus_score":  round(combined, 1),
                "match":            groq_match,
                "composition_str":  comp_str,
                "price_inr":        price_inr,
                "jan_aushadhi":     ja,
                "form":             groq_med.get("form") or (qwen_med.get("form") if qwen_med else None),
                "strength":         groq_med.get("strength") or (qwen_med.get("strength") if qwen_med else None),
                "frequency":        groq_med.get("frequency") or (qwen_med.get("frequency") if qwen_med else None),
            })
            continue

        # Case B: Neither resolved alone → try phonetic bridge (THE ANDIAL CASE)
        if not groq_match and not qwen_match and qwen_name:
            bridge_name = _phonetic_bridge(groq_name, qwen_name)
            if bridge_name:
                bridge_res = resolve_brand(bridge_name)
                bridge_match = bridge_res.get("match")
                if bridge_match:
                    cands_a = {idx: sc for _, sc, idx in _relaxed_candidates(groq_name)}
                    cands_b = {idx: sc for _, sc, idx in _relaxed_candidates(qwen_name)}
                    # Find the match index
                    _norm_names_b, _raw_names_b, bridge_meds = _build_medicine_name_index()
                    bridge_idx = next(
                        (i for i, m in enumerate(bridge_meds)
                         if m.get("brand_name") == bridge_match.get("brand_name")),
                        None
                    )
                    sc_a = cands_a.get(bridge_idx, 60.0) if bridge_idx else 60.0
                    sc_b = cands_b.get(bridge_idx, 60.0) if bridge_idx else 60.0
                    combined = (sc_a + sc_b) / 2.0 + CONSENSUS_BONUS
                    comp_str, price_inr, ja = _enrich(bridge_match)
                    logger.info(
                        f"[Consensus] BRIDGE: '{groq_name}' + '{qwen_name}' "
                        f"→ '{bridge_name}' (score={combined:.1f})"
                    )
                    results.append({
                        "name":             bridge_match.get("brand_name", bridge_name),
                        "raw_groq":         groq_name,
                        "raw_qwen":         qwen_name,
                        "resolution_state": "consensus_bridged",
                        "consensus_score":  round(combined, 1),
                        "match":            bridge_match,
                        "composition_str":  comp_str,
                        "price_inr":        price_inr,
                        "jan_aushadhi":     ja,
                        "form":             groq_med.get("form") or (qwen_med.get("form") if qwen_med else None),
                        "strength":         groq_med.get("strength") or (qwen_med.get("strength") if qwen_med else None),
                        "frequency":        groq_med.get("frequency") or (qwen_med.get("frequency") if qwen_med else None),
                    })
                    continue

        # Case C: Only one model resolved → model_a_only or model_b_only
        if groq_match and not qwen_match:
            comp_str, price_inr, ja = _enrich(groq_match)
            results.append({
                "name":             groq_match.get("brand_name", groq_name),
                "raw_groq":         groq_name,
                "raw_qwen":         qwen_name,
                "resolution_state": "model_a_only",
                "consensus_score":  round(groq_score, 1),
                "match":            groq_match,
                "composition_str":  comp_str,
                "price_inr":        price_inr,
                "jan_aushadhi":     ja,
                "form":             groq_med.get("form"),
                "strength":         groq_med.get("strength"),
                "frequency":        groq_med.get("frequency"),
            })
            continue

        if qwen_match and not groq_match:
            comp_str, price_inr, ja = _enrich(qwen_match)
            results.append({
                "name":             qwen_match.get("brand_name", qwen_name or groq_name),
                "raw_groq":         groq_name,
                "raw_qwen":         qwen_name,
                "resolution_state": "model_b_only",
                "consensus_score":  round(qwen_score, 1),
                "match":            qwen_match,
                "composition_str":  comp_str,
                "price_inr":        price_inr,
                "jan_aushadhi":     ja,
                "form":             qwen_med.get("form") if qwen_med else None,
                "strength":         qwen_med.get("strength") if qwen_med else None,
                "frequency":        qwen_med.get("frequency") if qwen_med else None,
            })
            continue

        # Case D: Both resolved, different entries → disagreement
        if groq_match and qwen_match:
            comp_str, price_inr, ja = _enrich(groq_match)  # prefer Groq for display
            results.append({
                "name":             groq_match.get("brand_name", groq_name),
                "raw_groq":         groq_name,
                "raw_qwen":         qwen_name,
                "resolution_state": "disagreement",
                "consensus_score":  0.0,
                "match":            groq_match,
                "match_qwen":       qwen_match,
                "composition_str":  comp_str,
                "price_inr":        price_inr,
                "jan_aushadhi":     ja,
                "form":             groq_med.get("form"),
                "strength":         groq_med.get("strength"),
                "frequency":        groq_med.get("frequency"),
                "disagreement_note": (
                    f"Groq: {groq_match.get('brand_name')} | "
                    f"Qwen: {qwen_match.get('brand_name')}"
                ),
            })
            continue

        # Case E: Unresolved
        results.append({
            "name":             groq_name,
            "raw_groq":         groq_name,
            "raw_qwen":         qwen_name,
            "resolution_state": "unresolved",
            "consensus_score":  0.0,
            "match":            None,
            "composition_str":  "",
            "price_inr":        None,
            "jan_aushadhi":     None,
            "form":             groq_med.get("form"),
            "strength":         groq_med.get("strength"),
            "frequency":        groq_med.get("frequency"),
        })

    # ── Step 4: Add unpaired Qwen-only medicines ────────────────────────────────────────────
    # SAFETY: Only append Qwen-only medicines if they resolved to a real DB entry.
    # An unresolved Qwen-only medicine = likely hallucination (Groq didn't see it).
    # Also: if Qwen extracted substantially MORE medicines than Groq, it is likely
    # hallucinating extras — suppress the unpaired pool entirely in that case.
    groq_count = len(groq_medicines)
    qwen_extra = len(qwen_pool)
    # If Qwen has >1 unpaired medicine and extracted more than Groq, be very skeptical
    hallucination_risk = (qwen_extra > 1 and len(qwen_medicines) > groq_count + 1)

    for qm in qwen_pool:
        qwen_name = qm.get("name", "").strip()
        if not qwen_name:
            continue
        qwen_res   = resolve_brand(qwen_name)
        qwen_match = qwen_res.get("match")

        # Bug F fix: skip unresolved Qwen-only medicines — they are likely hallucinations
        if not qwen_match:
            logger.info(
                f"[Consensus] Dropping unresolved Qwen-only medicine '{qwen_name}' "
                f"(Groq did not see it — likely hallucination)"
            )
            continue

        # Skip if hallucination risk is high (Qwen over-extracted)
        if hallucination_risk:
            logger.warning(
                f"[Consensus] Suppressing Qwen-only '{qwen_name}' — Qwen extracted "
                f"{len(qwen_medicines)} vs Groq {groq_count} (over-extraction risk)"
            )
            continue

        comp_str, price_inr, ja = _enrich(qwen_match)
        results.append({
            "name":             qwen_match.get("brand_name", qwen_name),
            "raw_groq":         None,
            "raw_qwen":         qwen_name,
            "resolution_state": "model_b_only",
            "consensus_score":  round(qwen_res.get("score", 0.0) * 100, 1),
            "match":            qwen_match,
            "composition_str":  comp_str,
            "price_inr":        price_inr,
            "jan_aushadhi":     ja,
            "form":             qm.get("form"),
            "strength":         qm.get("strength"),
            "frequency":        qm.get("frequency"),
        })

    # ── Step 5: Deduplicate by resolved brand name ──────────────────────────────────────────
    # Groq can extract the same drug name twice from the same prescription line
    # (e.g. reads "T. Cefixime" and "Cefixime" separately → both → "Cefixime Tablet").
    # Keep only the highest-confidence entry per resolved brand name.
    seen_brands: dict[str, int] = {}  # brand_name_lower → index in deduped list
    deduped: list[dict] = []
    for entry in results:
        brand_key = entry.get("name", "").strip().lower()
        if not brand_key:
            deduped.append(entry)
            continue
        if brand_key not in seen_brands:
            seen_brands[brand_key] = len(deduped)
            deduped.append(entry)
        else:
            # Keep the entry with the higher consensus_score
            existing_idx = seen_brands[brand_key]
            existing = deduped[existing_idx]
            if entry.get("consensus_score", 0) > existing.get("consensus_score", 0):
                deduped[existing_idx] = entry
            logger.info(
                f"[Consensus] Deduped duplicate '{entry.get('name')}' "
                f"(states: {existing.get('resolution_state')} vs {entry.get('resolution_state')}) "
                f"— keeping higher-confidence entry"
            )

    return deduped
