import os
import sys
import logging
from contextlib import asynccontextmanager
from pathlib import Path
import json

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("prescriptiq")

# CORS setup (resolved before app creation so lifespan can use origins)
allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
env_mode = os.getenv("ENV", "development")

if allowed_origins_env:
    origins = [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
else:
    origins = ["*"] if env_mode == "development" else []


@asynccontextmanager
async def lifespan(app_: "FastAPI"):
    """Replaces the deprecated on_event(startup/shutdown) pattern."""
    print("PrescriptIQ API started", flush=True)
    logger.info("PrescriptIQ API started")
    yield
    logger.info("PrescriptIQ API shutting down")


app = FastAPI(title="PrescriptIQ API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    # Log exception traceback server-side
    logger.exception(f"Unhandled exception occurred: {exc}")
    
    # Return structured error JSON to the client
    # If it is a FastAPI HTTPException, we can use its status code and message
    if isinstance(exc, HTTPException):
        status_code = exc.status_code
        message = exc.detail
        code = "VALIDATION_ERROR" if status_code == 422 else "INTERNAL_ERROR"
    else:
        status_code = 500
        message = "An unexpected error occurred. Please try again."
        code = "INTERNAL_ERROR"

    return JSONResponse(
        status_code=status_code,
        content={
            "error": True,
            "code": code,
            "message": message,
            "recoverable": True,
            "fallback_action": "retry"
        }
    )

# GET /health
@app.get("/health")
def health():
    db_path = Path("data/prescriptiq.db")
    db_ready = db_path.exists()
    return {
        "status": "ok",
        "version": "1.0.0",
        "env": os.getenv("ENV", "development"),
        "db_ready": db_ready
    }

# Import routers and functions after setting up app to avoid circular dependencies
from routers.schedule import router as schedule_router
from routers.history import router as history_router
from lib.card_generator import generate_transparency_card_pdf
from lib.kendra_lookup import find_nearest_kendras

app.include_router(schedule_router, prefix="/api")
app.include_router(history_router, prefix="/api")

# POST /api/card/generate
@app.post("/api/card/generate")
async def generate_card(request: Request):
    """
    POST /api/card/generate
    Input: { session_id, prescription_id, prescription_data, nearest_kendras }
    Returns raw PDF bytes.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    
    prescription_data = body.get("prescription_data", {})
    nearest_kendras = body.get("nearest_kendras", [])
    
    # Merge nearest_kendras into prescription_data for the PDF generator
    pdf_input = dict(prescription_data)
    pdf_input["nearest_kendras"] = nearest_kendras
    
    try:
        pdf_bytes = generate_transparency_card_pdf(pdf_input)
    except Exception as e:
        logger.exception("Failed to generate PDF")
        raise HTTPException(status_code=500, detail=f"Failed to generate transparency card: {str(e)}")
    
    prescription_id = body.get("prescription_id", "unknown")
    headers = {
        "Content-Disposition": f'attachment; filename="prescriptiq-card-{prescription_id}.pdf"',
        "Content-Type": "application/pdf"
    }
    return Response(content=pdf_bytes, headers=headers)

# GET /api/demo/{demo_name}
@app.get("/api/demo/{demo_name}")
def get_demo(demo_name: str):
    """
    GET /api/demo/{demo_name}
    Returns a pre-built demo prescription record. demo_name: fever, hypertension, diabetes.
    Loads from data/demo/demo_{demo_name}.json and appends nearest_kendras.
    """
    if demo_name not in ["fever", "hypertension", "diabetes"]:
        raise HTTPException(status_code=404, detail=f"Demo {demo_name} not found")
    
    demo_file = Path("data") / "demo" / f"demo_{demo_name}.json"
    if not demo_file.exists():
        raise HTTPException(status_code=404, detail=f"Demo data file for {demo_name} not found on disk")
    
    try:
        with open(demo_file, "r") as f:
            data = json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading demo data file: {str(e)}")
    
    # Append nearest_kendras by calling find_nearest_kendras("400028", n=3)
    try:
        data["nearest_kendras"] = find_nearest_kendras("400028", n=3)
    except Exception as e:
        logger.warning(f"Could not fetch nearest kendras for demo: {e}")
        data["nearest_kendras"] = []
        
    return data
