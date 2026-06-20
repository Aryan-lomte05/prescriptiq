import sqlite3
import json
import sys
from pathlib import Path

def seed_data():
    db_path = Path("data/prescriptiq.db")
    if not db_path.exists():
        print("[seed_data] Error: data/prescriptiq.db does not exist. Please run setup_db.py first.", file=sys.stderr)
        sys.exit(1)
        
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 1. Seed medicines
    medicines_file = Path("data/medicines.json")
    with open(medicines_file, "r", encoding="utf-8") as f:
        medicines_data = json.load(f)
    
    med_count = 0
    for med in medicines_data.get("medicines", []):
        cursor.execute("""
        INSERT OR REPLACE INTO medicines (
            id, brand_name, brand_name_normalized, composition_json, form, manufacturer, price_per_strip, units_per_strip, source, regional_popularity_weight
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            med.get("id", f"med_{med_count}"),
            med.get("brand_name", "Unknown"),
            med.get("brand_normalized", "unknown"),
            json.dumps(med.get("composition", [])),
            med.get("form", "Tablet"),
            med.get("manufacturer", "Unknown"),
            med.get("price_inr", 0.0),
            10, # default units
            med.get("source", "Indian Medicine Dataset v2.1"),
            med.get("regional_popularity_weight", 0.5)
        ))
        med_count += 1
        
    # 2. Seed jan_aushadhi
    ja_file = Path("data/jan_aushadhi.json")
    with open(ja_file, "r", encoding="utf-8") as f:
        ja_data = json.load(f)
        
    ja_count = 0
    for ja in ja_data.get("jan_aushadhi", []):
        cursor.execute("""
        INSERT OR REPLACE INTO jan_aushadhi (
            drug_code, generic_name, salt_name, salt_normalized, strength, form, mrp_per_strip, units_per_strip, availability_status, source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ja["drug_code"],
            ja["generic_name"],
            ja["salt_name"],
            ja["salt_normalized"],
            ja.get("strength"),
            ja.get("form"),
            ja.get("mrp_per_strip"),
            ja.get("units_per_strip", 10),
            ja.get("availability_status", "available"),
            ja.get("source", "PMBJP Catalog 2025")
        ))
        ja_count += 1
        
    # 3. Seed nppa_prices
    nppa_file = Path("data/nppa_prices.json")
    with open(nppa_file, "r", encoding="utf-8") as f:
        nppa_data = json.load(f)
        
    nppa_count = 0
    for nppa in nppa_data.get("nppa_prices", []):
        cursor.execute("""
        INSERT OR REPLACE INTO nppa_prices (
            formulation_name, salt_name, salt_normalized, strength, form, ceiling_price_per_unit, notification_number, effective_date, source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            nppa.get("formulation_name"),
            nppa.get("salt_name"),
            nppa.get("salt_normalized"),
            nppa.get("strength"),
            nppa.get("form"),
            nppa["ceiling_price_per_unit"],
            nppa.get("notification_number"),
            nppa.get("effective_date"),
            nppa.get("source", "NPPA IPDMS Schedule-I March 2025")
        ))
        nppa_count += 1
        
    # 4. Seed kendra_locations
    kendra_file = Path("data/kendra_locations.json")
    with open(kendra_file, "r", encoding="utf-8") as f:
        kendra_data = json.load(f)
        
    kendra_count = 0
    for ken in kendra_data.get("kendra_locations", []):
        cursor.execute("""
        INSERT OR REPLACE INTO kendra_locations (
            kendra_id, name, address, pincode, district, state, lat, lng
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ken["kendra_id"],
            ken["name"],
            ken.get("address"),
            ken.get("pincode"),
            ken.get("district"),
            ken.get("state"),
            ken.get("lat"),
            ken.get("lng")
        ))
        kendra_count += 1
        
    # 5. Seed bodhi_symptom_drug
    bodhi_file = Path("data/bodhi_symptom_drug.json")
    with open(bodhi_file, "r", encoding="utf-8") as f:
        bodhi_data = json.load(f)
        
    bodhi_count = 0
    for bodhi in bodhi_data.get("bodhi_symptom_drug", []):
        # Determine a representative frequency score from the associated drugs list
        assoc = bodhi.get("associated_drugs", [])
        freq = assoc[0].get("frequency_score") if assoc else None
        
        cursor.execute("""
        INSERT OR REPLACE INTO bodhi_symptom_drug (
            symptom, condition_cluster, associated_drugs_json, frequency_score, source_studies, source
        ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            bodhi["symptom"],
            bodhi["condition_cluster"],
            json.dumps(bodhi["associated_drugs"]),
            freq,
            bodhi.get("source_studies"),
            bodhi.get("source", "BODHI Ontology 2026 (eka.care)")
        ))
        bodhi_count += 1
        
    # 6. Seed bioequivalence_badges
    badges_file = Path("data/bioequivalence_badges.json")
    with open(badges_file, "r", encoding="utf-8") as f:
        badges_data = json.load(f)
        
    badge_count = 0
    for badge in badges_data.get("badges", []):
        cursor.execute("""
        INSERT OR REPLACE INTO bioequivalence_badges (
            salt_normalized, who_gmp_certified, cdsco_be_exempt, cdsco_be_status,
            manufacturer_certification_basis, badge_tier, trust_copy, source, version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            badge["salt_normalized"],
            1 if badge["who_gmp_certified"] else 0,
            1 if badge["cdsco_be_exempt"] else 0,
            badge["cdsco_be_status"],
            badge.get("manufacturer_certification_basis"),
            badge["badge_tier"],
            badge["trust_copy"],
            badge["source"],
            badge["version"]
        ))
        badge_count += 1
        
    conn.commit()
    conn.close()
    
    print(f"[seed_data] medicines: {med_count} rows inserted")
    print(f"[seed_data] jan_aushadhi: {ja_count} rows inserted")
    print(f"[seed_data] nppa_prices: {nppa_count} rows inserted")
    print(f"[seed_data] kendra_locations: {kendra_count} rows inserted")
    print(f"[seed_data] bodhi_symptom_drug: {bodhi_count} rows inserted")
    print(f"[seed_data] bioequivalence_badges: {badge_count} rows inserted")
    
    # 7. Seed known_interactions
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    interactions_file = Path("data/known_interactions.json")
    with open(interactions_file, "r", encoding="utf-8") as f:
        interactions_data = json.load(f)
        
    interaction_count = 0
    for inter in interactions_data.get("interactions", []):
        cursor.execute("""
        INSERT OR REPLACE INTO known_interactions (
            salt_a, salt_b, severity, description, source
        ) VALUES (?, ?, ?, ?, ?)
        """, (
            inter["salt_a"],
            inter["salt_b"],
            inter["severity"],
            inter["description"],
            inter["source"]
        ))
        interaction_count += 1
        
    conn.commit()
    conn.close()
    
    print(f"[seed_data] known_interactions: {interaction_count} rows inserted")
    print("[seed_data] rxcui_cache: 0 rows (populated at runtime)")
    print("[seed_data] Done. Database is ready for demo.")
    
    # 7. Load and validate the three demo files
    print("\n[seed_data] Validating demo prescription records...")
    demo_dir = Path("data/demo")
    for name in ["fever", "hypertension", "diabetes"]:
        demo_path = demo_dir / f"demo_{name}.json"
        if not demo_path.exists():
            print(f"[seed_data] Warning: demo_{name}.json not found in data/demo/")
            continue
        with open(demo_path, "r", encoding="utf-8") as df:
            demo_record = json.load(df)
            print(f" - Found demo_{name}.json: id={demo_record.get('prescription_id')}, label='{demo_record.get('demo_label')}', medicines_count={len(demo_record.get('medicines', []))}")

if __name__ == "__main__":
    seed_data()
