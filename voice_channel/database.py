# voice_channel/database.py
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "voice_intake.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize the voice intake SQLite database and create schemas if not present."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    conn = get_db()
    cursor = conn.cursor()
    
    # 1. call_sessions: logs caller metadata, transcription, symptoms, and JSON of extracted medicines
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS call_sessions (
        session_id TEXT PRIMARY KEY,
        caller_phone TEXT,
        transcript TEXT,
        transcript_en TEXT,
        overall_confidence TEXT,
        symptoms_json TEXT,
        duration_mentioned TEXT,
        severity_mentioned TEXT,
        body_parts_mentioned_json TEXT,
        medicines_json TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # 2. resolution_log: records executed lookups and calculations for auditing
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS resolution_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT,
        input_name TEXT,
        matched_brand TEXT,
        composition TEXT,
        nppa_ceiling_price REAL,
        ja_generic_name TEXT,
        ja_mrp REAL,
        savings_course REAL,
        nearest_kendra_name TEXT,
        allergy_triggered INTEGER DEFAULT 0,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(session_id) REFERENCES call_sessions(session_id)
    )
    """)

    # 3. voice_audio_cache: caches ElevenLabs TTS output by session/call_sid
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS voice_audio_cache (
        call_sid   TEXT PRIMARY KEY,
        audio_data BLOB NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("[database] Voice intake database initialized.")
