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
        source TEXT DEFAULT 'Indian Medicine Dataset v2.1'
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_medicines_normalized ON medicines(brand_name_normalized);")
    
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
    
    conn.commit()
    conn.close()
    
    print("[setup_db] Database initialized at data/prescriptiq.db")
    print("[setup_db] Tables: medicines, jan_aushadhi, nppa_prices, kendra_locations, bodhi_symptom_drug")
    print("[setup_db] All indexes created.")
    print("[setup_db] Done. Run seed_data.py next.")

if __name__ == "__main__":
    setup_db()
