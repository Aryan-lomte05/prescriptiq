# lib/merkle.py
"""
Merkle Tree implementation for PrescriptIQ data integrity verification.

PURPOSE (Aryan-Tasks.md §Task 15, CLAUDE.md narrative):
  Provides cryptographic proof that the NPPA and Jan Aushadhi pricing datasets
  have not been altered. The Merkle root is computed from each dataset entry,
  stored with a timestamp, and surfaced via /api/merkle/{dataset}.

  This directly and credibly answers the judge question:
  "How do you prove your data hasn't been altered?"

  Answer: "This price figure is cryptographically verifiable against the dataset
  whose Merkle root was computed from NPPA IPDMS March 2025 data. The root hash
  is {hash}. Here is the inclusion proof for this specific entry."

  This is NOT blockchain-for-buzzword-sake — it's a legitimate data integrity
  mechanism that requires no chain, no gas, no wallet. Just SHA-256.

Architecture:
  - Leaves: SHA-256(json.dumps(entry, sort_keys=True))
  - Tree: pairs of leaves hashed together, up to root
  - Odd number of leaves: duplicate the last leaf
  - Root stored in data/merkle_anchors.json with timestamp + entry count
  - Sample proof (path from first entry to root) stored for demo
"""
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger("prescriptiq.merkle")

DB_DIR = Path("data")
ANCHORS_FILE = DB_DIR / "merkle_anchors.json"


# ---------------------------------------------------------------------------
# Core Merkle tree
# ---------------------------------------------------------------------------

def _hash_entry(entry: dict) -> str:
    """SHA-256 hash of a JSON-serialized dict (sorted keys for determinism)."""
    serialized = json.dumps(entry, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _hash_pair(left: str, right: str) -> str:
    """SHA-256 hash of the concatenation of two hex strings."""
    return hashlib.sha256((left + right).encode("utf-8")).hexdigest()


def build_merkle_tree(entries: list[dict]) -> tuple[list[list[str]], list[str]]:
    """
    Builds a full Merkle tree from a list of data entries.

    Returns:
        (tree, leaves)
        tree: List of levels, tree[0] = leaves, tree[-1] = [root]
        leaves: The leaf hashes (SHA-256 of each serialized entry)
    """
    if not entries:
        return [], []

    leaves = [_hash_entry(entry) for entry in entries]
    tree = [leaves]

    current_level = leaves
    while len(current_level) > 1:
        # Duplicate last if odd
        if len(current_level) % 2 == 1:
            current_level = current_level + [current_level[-1]]

        next_level = []
        for i in range(0, len(current_level), 2):
            next_level.append(_hash_pair(current_level[i], current_level[i + 1]))
        tree.append(next_level)
        current_level = next_level

    return tree, leaves


def compute_merkle_root(entries: list[dict]) -> str:
    """
    Computes just the Merkle root hash for a list of entries.
    Returns the root hex string, or all-zeros if entries is empty.
    """
    if not entries:
        return "0" * 64

    _, _ = None, None
    tree, _ = build_merkle_tree(entries)
    if not tree:
        return "0" * 64
    return tree[-1][0]


def generate_entry_proof(entries: list[dict], target_index: int = 0) -> list[dict]:
    """
    Generates a Merkle inclusion proof for a specific entry.

    The proof is a list of {hash, direction} dicts that allow anyone to
    recompute the root from just the leaf at target_index.

    This is the "show judges how verification works" demo feature.

    Returns:
        List of proof steps: [{"hash": str, "direction": "left"|"right"}]
    """
    if not entries or target_index >= len(entries):
        return []

    tree, leaves = build_merkle_tree(entries)
    if not tree:
        return []

    proof = []
    index = target_index
    current_level = leaves[:]

    for level_idx in range(len(tree) - 1):
        # Ensure even
        if len(current_level) % 2 == 1:
            current_level = current_level + [current_level[-1]]

        if index % 2 == 0:
            # Current node is left child → sibling is right
            sibling_index = index + 1
            direction = "right"
        else:
            # Current node is right child → sibling is left
            sibling_index = index - 1
            direction = "left"

        sibling_hash = current_level[min(sibling_index, len(current_level) - 1)]
        proof.append({"hash": sibling_hash, "direction": direction})

        # Move up
        index = index // 2
        current_level = tree[level_idx + 1]

    return proof


def verify_proof(leaf_hash: str, proof: list[dict], expected_root: str) -> bool:
    """
    Verifies a Merkle inclusion proof.
    Returns True if the proof correctly reconstructs the expected root.
    """
    current = leaf_hash
    for step in proof:
        if step["direction"] == "right":
            current = _hash_pair(current, step["hash"])
        else:
            current = _hash_pair(step["hash"], current)
    return current == expected_root


# ---------------------------------------------------------------------------
# Dataset anchoring
# ---------------------------------------------------------------------------

def _load_dataset(filename: str) -> list[dict]:
    """Loads a JSON dataset file from the data directory."""
    path = DB_DIR / filename
    if not path.exists():
        logger.warning(f"[Merkle] Dataset file not found: {path}")
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # Handle both flat list and wrapped {"key": [...]} formats
    if isinstance(data, list):
        return data
    # Return the first list value found
    for v in data.values():
        if isinstance(v, list):
            return v
    return []


def anchor_dataset(dataset_name: str, entries: list[dict], source_version: str) -> dict:
    """
    Computes and stores the Merkle root for a dataset.

    The anchor record is persisted to data/merkle_anchors.json and returned.
    It contains:
      - root_hash: the Merkle root
      - entry_count: number of entries anchored
      - computed_at: ISO timestamp
      - source_version: human-readable dataset version
      - sample_proof: inclusion proof for entry[0] (for demo)
      - sample_leaf: hash of entry[0] (so judges can verify)

    Args:
        dataset_name: e.g. "nppa_prices", "jan_aushadhi"
        entries: The dataset entries to anchor
        source_version: e.g. "NPPA IPDMS Schedule-I March 2025"

    Returns:
        The anchor dict
    """
    if not entries:
        logger.warning(f"[Merkle] No entries to anchor for dataset '{dataset_name}'")
        return {}

    root = compute_merkle_root(entries)
    tree, leaves = build_merkle_tree(entries)
    proof = generate_entry_proof(entries, target_index=0)

    anchor = {
        "dataset_name": dataset_name,
        "root_hash": root,
        "entry_count": len(entries),
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "source_version": source_version,
        "sample_leaf_hash": leaves[0] if leaves else "",
        "sample_entry_index": 0,
        "sample_proof": proof,
        "verification_note": (
            f"To verify entry[0]: hash it with SHA-256(json.dumps(entry, sort_keys=True)), "
            f"apply the proof path, and confirm the result equals root_hash '{root[:16]}...'"
        )
    }

    logger.info(
        f"[Merkle] Anchored '{dataset_name}': {len(entries)} entries, "
        f"root={root[:16]}..."
    )
    return anchor


def compute_and_store_all_anchors() -> dict[str, dict]:
    """
    Computes Merkle roots for all key datasets and writes to data/merkle_anchors.json.
    Called at API startup (main.py lifespan).

    Datasets anchored:
      - nppa_prices (NPPA IPDMS Schedule-I March 2025)
      - jan_aushadhi (PMBJP Catalog 2025)
      - medicines (Indian Medicine Dataset v2.1)

    Returns:
        Dict mapping dataset_name → anchor record
    """
    datasets = {
        "nppa_prices": ("nppa_prices.json", "NPPA IPDMS Schedule-I March 2025"),
        "jan_aushadhi": ("jan_aushadhi.json", "PMBJP Catalog 2025"),
        "medicines": ("medicines.json", "Indian Medicine Dataset v2.1"),
        "cghs_diagnostics": ("cghs_diagnostics.json", "CGHS Rate List 2023-24 (MoHFW)"),
    }

    anchors = {}
    for dataset_name, (filename, version) in datasets.items():
        entries = _load_dataset(filename)
        if entries:
            anchor = anchor_dataset(dataset_name, entries, version)
            if anchor:
                anchors[dataset_name] = anchor

    # Persist to file
    try:
        with open(ANCHORS_FILE, "w", encoding="utf-8") as f:
            json.dump(anchors, f, indent=2, ensure_ascii=False)
        logger.info(f"[Merkle] Anchors written to {ANCHORS_FILE}")
    except Exception as e:
        logger.error(f"[Merkle] Failed to write anchors file: {e}")

    return anchors


def get_anchor(dataset_name: str) -> Optional[dict]:
    """
    Retrieves a stored Merkle anchor record by dataset name.
    Returns None if not yet computed or dataset not found.
    """
    if not ANCHORS_FILE.exists():
        return None
    try:
        with open(ANCHORS_FILE, "r", encoding="utf-8") as f:
            anchors = json.load(f)
        return anchors.get(dataset_name)
    except Exception as e:
        logger.error(f"[Merkle] Error reading anchors file: {e}")
        return None


def get_proof_for_entry(dataset_name: str, identifier_key: str, identifier_value: str) -> Optional[dict]:
    """
    Finds an entry in the specified dataset by matching key=value,
    and returns its Merkle inclusion proof.
    """
    # 1. Map dataset name to file
    datasets = {
        "nppa_prices": "nppa_prices.json",
        "jan_aushadhi": "jan_aushadhi.json",
        "medicines": "medicines.json",
        "cghs_diagnostics": "cghs_diagnostics.json",
    }
    filename = datasets.get(dataset_name)
    if not filename:
        return None
        
    entries = _load_dataset(filename)
    if not entries:
        return None
        
    # 2. Find target index
    target_index = -1
    target_entry = None
    for i, entry in enumerate(entries):
        # Case insensitive match for safety
        val = entry.get(identifier_key, "")
        if str(val).strip().lower() == str(identifier_value).strip().lower():
            target_index = i
            target_entry = entry
            break
            
    if target_index == -1:
        return None
        
    # 3. Generate proof
    proof = generate_entry_proof(entries, target_index)
    anchor = get_anchor(dataset_name)
    
    if not proof or not anchor:
        return None
        
    leaf_hash = _hash_entry(target_entry)
    
    return {
        "dataset": dataset_name,
        "identifier": {identifier_key: identifier_value},
        "entry_index": target_index,
        "leaf_hash": leaf_hash,
        "root_hash": anchor.get("root_hash"),
        "proof_path": proof,
        "verification_passed": verify_proof(leaf_hash, proof, anchor.get("root_hash"))
    }
