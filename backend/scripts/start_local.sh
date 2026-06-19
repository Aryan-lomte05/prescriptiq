#!/bin/bash
# Local development + ngrok fallback
python scripts/setup_db.py
python scripts/seed_data.py
uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
API_PID=$!
echo "API running at http://localhost:8000"
echo "Run: ngrok http 8000 --domain=prescriptiq.ngrok-free.app"
wait $API_PID
