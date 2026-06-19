import sqlite3
import os
from pathlib import Path

def setup_db():
    # Ensure data directory exists
    Path("data").mkdir(parents=True, exist_ok=True)
    
    db_path = "data/prescriptiq.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Enable foreign keys
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    # 1. Table: medicines
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS medicines (
        id TEXT PRIMARY KEY,
        brand_name TEXT NOT NULL,
        brand_name_normalized TEXT NOT NULL,
        composition_json TEXT NOT NULL,
        form TEXT,
        manufacturer TEXT,
        price_per_strip REAL,
        units_per_strip INTEGER DEFAULT 10,
        source TEXT DEFAULT 'Indian Medicine Dataset v2.1',
        regional_popularity_weight REAL DEFAULT 0.5
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_medicines_normalized ON medicines(brand_name_normalized);")
    
    # Idempotent migration for existing database instances
    try:
        cursor.execute("ALTER TABLE medicines ADD COLUMN regional_popularity_weight REAL DEFAULT 0.5")
    except sqlite3.OperationalError:
        pass  # column already exists, safe to ignore

    
    # 2. Table: jan_aushadhi
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS jan_aushadhi (
        drug_code TEXT PRIMARY KEY,
        generic_name TEXT NOT NULL,
        salt_name TEXT NOT NULL,
        salt_normalized TEXT NOT NULL,
        strength TEXT,
        form TEXT,
        mrp_per_strip REAL,
        units_per_strip INTEGER DEFAULT 10,
        availability_status TEXT DEFAULT 'available',
        source TEXT DEFAULT 'PMBJP Catalog 2025'
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ja_salt ON jan_aushadhi(salt_normalized);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ja_form ON jan_aushadhi(form);")
    
    # 3. Table: nppa_prices
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS nppa_prices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        formulation_name TEXT,
        salt_name TEXT,
        salt_normalized TEXT NOT NULL,
        strength TEXT,
        form TEXT,
        ceiling_price_per_unit REAL NOT NULL,
        notification_number TEXT,
        effective_date TEXT,
        source TEXT DEFAULT 'NPPA IPDMS Schedule-I March 2025'
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_nppa_salt ON nppa_prices(salt_normalized);")
    
    # 4. Table: kendra_locations
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS kendra_locations (
        kendra_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        address TEXT,
        pincode TEXT,
        district TEXT,
        state TEXT,
        lat REAL,
        lng REAL
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_kendra_pincode ON kendra_locations(pincode);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_kendra_state ON kendra_locations(state);")
    
    # 5. Table: bodhi_symptom_drug
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS bodhi_symptom_drug (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symptom TEXT NOT NULL,
        condition_cluster TEXT NOT NULL,
        associated_drugs_json TEXT NOT NULL,
        frequency_score REAL,
        source_studies TEXT,
        source TEXT DEFAULT 'BODHI Ontology 2026 (eka.care)'
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bodhi_symptom ON bodhi_symptom_drug(symptom);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bodhi_cluster ON bodhi_symptom_drug(condition_cluster);")
    
    # 6. Table: bioequivalence_badges
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS bioequivalence_badges (
        salt_normalized TEXT PRIMARY KEY,
        who_gmp_certified INTEGER NOT NULL DEFAULT 1,
        cdsco_be_exempt INTEGER NOT NULL,
        cdsco_be_status TEXT NOT NULL,
        manufacturer_certification_basis TEXT,
        badge_tier TEXT NOT NULL,
        trust_copy TEXT NOT NULL,
        source TEXT NOT NULL,
        version TEXT NOT NULL
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_badges_salt ON bioequivalence_badges(salt_normalized);")
    
    # 7. Table: rxcui_cache
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rxcui_cache (
        salt_normalized TEXT PRIMARY KEY,
        rxcui TEXT,
        resolved INTEGER NOT NULL DEFAULT 0,
        last_checked TEXT NOT NULL
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rxcui_salt ON rxcui_cache(salt_normalized);")

    # 8. Table: known_interactions
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS known_interactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        salt_a TEXT NOT NULL,
        salt_b TEXT NOT NULL,
        severity TEXT NOT NULL,
        description TEXT NOT NULL,
        source TEXT NOT NULL
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_interactions_salt_a ON known_interactions(salt_a);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_interactions_salt_b ON known_interactions(salt_b);")

    # 9. Table: whatsapp_sessions
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS whatsapp_sessions (
        phone_number TEXT PRIMARY KEY,
        context      TEXT NOT NULL,
        updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 10. Table: voice_audio_cache
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS voice_audio_cache (
        call_sid   TEXT PRIMARY KEY,
        audio_data BLOB NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()
    conn.close()
    
    print("[setup_db] Database initialized at data/prescriptiq.db")
    print("[setup_db] Tables: medicines, jan_aushadhi, nppa_prices, kendra_locations, bodhi_symptom_drug, bioequivalence_badges, rxcui_cache, known_interactions")
    print("[setup_db] All indexes created.")
    print("[setup_db] Done. Run seed_data.py next.")

if __name__ == "__main__":
    setup_db()
