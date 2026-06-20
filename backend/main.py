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

# CORS setup
allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
env_mode = os.getenv("ENV", "development")

if allowed_origins_env:
    origins = [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
else:
    # Development: allow all local ports
    # Production: allow common Vercel and Railway domains (override with ALLOWED_ORIGINS env var)
    if env_mode == "development":
        origins = ["*"]
    else:
        origins = [
            "https://prescriptiq.vercel.app",
            "https://prescriptiq-frontend.vercel.app",
            "https://*.vercel.app",
            "https://rait-acm-kleosicemen-production.up.railway.app",
            "http://localhost:3000",
            "http://localhost:5173",
        ]


@asynccontextmanager
async def lifespan(app_: "FastAPI"):
    """Startup: compute Merkle anchors for all datasets. Shutdown: log."""
    logger.info("PrescriptIQ API starting up...")

    # Compute Merkle roots for NPPA + JA + Medicines datasets
    # This runs in a thread to not block the event loop
    try:
        from lib.merkle import compute_and_store_all_anchors
        anchors = compute_and_store_all_anchors()
        for name, anchor in anchors.items():
            logger.info(
                f"[Merkle] {name}: root={anchor['root_hash'][:16]}... "
                f"({anchor['entry_count']} entries)"
            )
    except Exception as e:
        logger.warning(f"[Merkle] Anchor computation failed (non-fatal): {e}")

    logger.info("PrescriptIQ API started — all systems ready")
    yield
    logger.info("PrescriptIQ API shutting down")


app = FastAPI(
    title="PrescriptIQ API",
    version="1.0.0",
    description=(
        "Prescription transparency API. Resolves brand drugs to composition, "
        "Jan Aushadhi generics, NPPA ceiling prices, and cost projections. "
        "All outputs are traceable to public government data sources."
    ),
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Global error handler — structured errors, never raw tracebacks
# ---------------------------------------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled exception: {exc}")
    if isinstance(exc, HTTPException):
        status_code = exc.status_code
        message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        code = "VALIDATION_ERROR" if status_code == 422 else "HTTP_ERROR"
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


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    db_path = Path("data/prescriptiq.db")
    ja_path = Path("data/jan_aushadhi.json")
    anchors_path = Path("data/merkle_anchors.json")

    ja_count = 0
    if ja_path.exists():
        try:
            with open(ja_path, "r") as f:
                ja_data = json.load(f)
            ja_count = ja_data.get("total_entries", len(ja_data.get("jan_aushadhi", [])))
        except Exception:
            pass

    return {
        "status": "ok",
        "version": "1.0.0",
        "env": os.getenv("ENV", "development"),
        "db_ready": db_path.exists(),
        "ja_entries": ja_count,
        "merkle_anchors_ready": anchors_path.exists(),
    }


@app.get("/debug/groq")
def debug_groq():
    """Temporary: verify Groq API key and model availability."""
    import os
    from groq import Groq
    api_key = os.getenv("GROQ_API_KEY", "")
    key_present = bool(api_key)
    key_prefix = api_key[:10] + "..." if api_key else "NOT SET"
    try:
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model="meta-llama/llama-4-scout-17b-16e-instruct",
            messages=[{"role": "user", "content": "say hi"}],
            max_tokens=5
        )
        return {
            "key_present": key_present,
            "key_prefix": key_prefix,
            "groq_ok": True,
            "reply": response.choices[0].message.content
        }
    except Exception as e:
        return {
            "key_present": key_present,
            "key_prefix": key_prefix,
            "groq_ok": False,
            "error": str(e)
        }


# ---------------------------------------------------------------------------
# Register all routers
# ---------------------------------------------------------------------------
from routers.schedule import router as schedule_router
from routers.history import router as history_router
from routers.history_analytics import router as history_analytics_router
from routers.ocr import router as ocr_router
from routers.voice import router as voice_router
from routers.resolve import router as resolve_router
from routers.whatsapp import router as whatsapp_router
from routers.diagnostics import router as diagnostics_router
from routers.icmr import router as icmr_router
from lib.card_generator import generate_transparency_card_pdf
from lib.kendra_lookup import find_nearest_kendras
from lib.merkle import get_anchor

app.include_router(schedule_router, prefix="/api")
app.include_router(history_router, prefix="/api")
app.include_router(history_analytics_router, prefix="/api")
app.include_router(ocr_router, prefix="/api")
app.include_router(voice_router, prefix="/api")
app.include_router(resolve_router, prefix="/api")
app.include_router(whatsapp_router, prefix="/api")
app.include_router(diagnostics_router, prefix="/api")
app.include_router(icmr_router, prefix="/api")


# ---------------------------------------------------------------------------
# Card generation endpoint
# ---------------------------------------------------------------------------
@app.post("/api/card/generate")
async def generate_card(request: Request):
    """
    POST /api/card/generate
    Generates the PrescriptIQ Transparency Card as a PDF.
    Input: { prescription_data, nearest_kendras }
    Returns: PDF binary
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    prescription_data = body.get("prescription_data", {})
    nearest_kendras = body.get("nearest_kendras", [])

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


# ---------------------------------------------------------------------------
# Image Export Endpoint
# ---------------------------------------------------------------------------
@app.post("/api/card/image")
async def generate_card_image(request: Request):
    """
    POST /api/card/image
    FR-12b: Generates the transparency card as a PNG image for WhatsApp sharing.
    Accepts the same JSON body as /api/card/generate.
    Returns: PNG binary
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    prescription_data = body.get("prescription_data", {})
    nearest_kendras = body.get("nearest_kendras", [])

    pdf_input = dict(prescription_data)
    pdf_input["nearest_kendras"] = nearest_kendras

    try:
        pdf_bytes = generate_transparency_card_pdf(pdf_input)
    except Exception as e:
        logger.exception("Failed to generate PDF for image conversion")
        raise HTTPException(status_code=500, detail=f"Failed to generate card: {str(e)}")

    # Convert the first page of the PDF to PNG
    try:
        import fitz  # PyMuPDF
        doc = fitz.open("pdf", pdf_bytes)
        page = doc[0]
        # Render at 2x resolution (144 DPI) for clarity
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        png_bytes = pix.tobytes("png")
    except ImportError:
        logger.error("PyMuPDF (fitz) is not installed. Cannot export image.")
        raise HTTPException(status_code=501, detail="Image export not configured on server.")
    except Exception as e:
        logger.exception("Failed to convert PDF to PNG")
        raise HTTPException(status_code=500, detail=f"Image conversion failed: {str(e)}")

    prescription_id = body.get("prescription_id", "unknown")
    headers = {
        "Content-Disposition": f'attachment; filename="prescriptiq-card-{prescription_id}.png"',
        "Content-Type": "image/png"
    }
    return Response(content=png_bytes, headers=headers)


# ---------------------------------------------------------------------------
# Bioequivalence Badge endpoint
# ---------------------------------------------------------------------------
@app.get("/api/badges/{salt_normalized}")
def get_badge(salt_normalized: str):
    """
    GET /api/badges/{salt_normalized}
    Returns a single WHO-GMP / CDSCO trust badge.
    """
    from lib.badge_lookup import get_badge_for_salt
    badge = get_badge_for_salt(salt_normalized)
    if not badge:
        return JSONResponse(
            status_code=404,
            content={
                "error": True,
                "code": "DRUG_NOT_FOUND",
                "message": "No certification record found for this composition.",
                "recoverable": True,
                "fallback_action": "none"
            }
        )
    return badge


# ---------------------------------------------------------------------------
# Market Outlier Context endpoint
# ---------------------------------------------------------------------------
@app.get("/api/market-context/{salt_normalized}")
def get_market_context_endpoint(salt_normalized: str, price: float = None):
    """
    GET /api/market-context/{salt_normalized}?price={prescribed_price}
    Returns the market price outlier context for a given composition.
    """
    if price is None or price <= 0:
        return JSONResponse(
            status_code=422,
            content={
                "error": True,
                "code": "VALIDATION_ERROR",
                "message": "A valid 'price' query parameter is required.",
                "recoverable": True,
                "fallback_action": "none"
            }
        )
    from lib.market_outlier import get_market_context
    result = get_market_context(salt_normalized, price)
    return {"market_context": result}


from schemas import InteractionsCheckRequest, InteractionCheckResult

# ---------------------------------------------------------------------------
# Drug-Drug Interaction standalone endpoint
# ---------------------------------------------------------------------------
@app.post("/api/interactions/check", response_model=InteractionCheckResult)
async def check_drug_interactions(request: InteractionsCheckRequest):
    """
    POST /api/interactions/check
    Checks for drug-drug interactions for a list of normalized salt names.
    """
    from schemas import InteractionCheckResult, DrugInteraction
    from lib.rxnorm_client import check_interactions
    
    # Custom validation for non-string elements inside salts
    if not isinstance(request.salts, list):
        return JSONResponse(
            status_code=422,
            content={
                "error": True,
                "code": "VALIDATION_ERROR",
                "message": "The 'salts' field must be a list.",
                "recoverable": True,
                "fallback_action": "none"
            }
        )
        
    for item in request.salts:
        if not isinstance(item, str):
            return JSONResponse(
                status_code=422,
                content={
                    "error": True,
                    "code": "VALIDATION_ERROR",
                    "message": "All items in 'salts' must be strings.",
                    "recoverable": True,
                    "fallback_action": "none"
                }
            )

    # If the list is empty, return a trivial 200 result
    if not request.salts:
        return InteractionCheckResult(
            checked_pairs=0,
            interactions_found=[],
            unresolved_salts=[],
            data_tier="live_rxnorm",
            methodology_note="Checked against the RxNorm public drug interaction database (U.S. National Library of Medicine)."
        )

    try:
        raw_result = await check_interactions(request.salts)
        return InteractionCheckResult(
            checked_pairs=raw_result["checked_pairs"],
            interactions_found=[
                DrugInteraction(
                    salt_a=i["salt_a"],
                    salt_b=i["salt_b"],
                    severity=i["severity"],
                    description=i["description"],
                    source=i["source"],
                    data_tier=i["data_tier"]
                )
                for i in raw_result.get("interactions_found", [])
            ],
            unresolved_salts=raw_result.get("unresolved_salts", []),
            data_tier=raw_result["data_tier"],
            methodology_note=raw_result["methodology_note"]
        )
    except Exception as e:
        logger.exception("Failed to check interactions standalone")
        raise HTTPException(status_code=500, detail=f"Failed to check interactions: {str(e)}")




# ---------------------------------------------------------------------------
# Demo prescription endpoint
# ---------------------------------------------------------------------------
@app.get("/api/demo/{demo_name}")
def get_demo(demo_name: str):
    """
    GET /api/demo/{demo_name}
    Returns pre-built demo prescription records.
    demo_name: fever | hypertension | diabetes
    """
    if demo_name not in ["fever", "hypertension", "diabetes"]:
        raise HTTPException(status_code=404, detail=f"Demo '{demo_name}' not found")

    demo_file = Path("data") / "demo" / f"demo_{demo_name}.json"
    if not demo_file.exists():
        raise HTTPException(status_code=404, detail=f"Demo data file for '{demo_name}' not found")

    try:
        with open(demo_file, "r") as f:
            data = json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading demo data: {str(e)}")

    # Append nearest kendras for Mumbai pincode (demo default)
    try:
        data["nearest_kendras"] = find_nearest_kendras("400028", n=3)
    except Exception as e:
        logger.warning(f"Could not fetch nearest kendras for demo: {e}")
        data["nearest_kendras"] = []

    return data


# ---------------------------------------------------------------------------
# Merkle data integrity endpoint
# ---------------------------------------------------------------------------
@app.get("/api/merkle/{dataset_name}")
def get_merkle_anchor(dataset_name: str):
    """
    GET /api/merkle/{dataset_name}
    Returns the Merkle root anchor for a dataset.
    dataset_name: nppa_prices | jan_aushadhi | medicines

    Used by judges to verify data integrity:
    "This price figure is cryptographically verifiable against the dataset
    whose Merkle root was computed from NPPA IPDMS March 2025 data."
    """
    valid_datasets = ["nppa_prices", "jan_aushadhi", "medicines", "cghs_diagnostics"]
    if dataset_name not in valid_datasets:
        raise HTTPException(
            status_code=404,
            detail=f"Dataset '{dataset_name}' not found. Valid options: {valid_datasets}"
        )

    anchor = get_anchor(dataset_name)
    if not anchor:
        raise HTTPException(
            status_code=503,
            detail="Merkle anchors not yet computed. The server may still be starting up."
        )

    return {
        **anchor,
        "verification_instructions": (
            f"To verify any entry: compute SHA-256(json.dumps(entry, sort_keys=True)), "
            f"apply the proof path, and confirm the result equals root_hash. "
            f"This proves the entry is included in the {anchor['source_version']} dataset "
            f"anchored at {anchor['computed_at']}."
        )
    }

@app.get("/api/merkle/{dataset_name}/proof")
def get_dataset_entry_proof(dataset_name: str, key: str, value: str):
    """
    GET /api/merkle/{dataset_name}/proof?key=...&value=...
    Retrieves the Merkle inclusion proof for a specific database entry.

    This provides a concrete, verifiable, and auditable verification trail.
    
    Examples:
    /api/merkle/jan_aushadhi/proof?key=drug_code&value=JA-1
    /api/merkle/nppa_prices/proof?key=salt_normalized&value=paracetamol
    /api/merkle/medicines/proof?key=id&value=MED001
    """
    from lib.merkle import get_proof_for_entry
    
    valid_datasets = ["nppa_prices", "jan_aushadhi", "medicines", "cghs_diagnostics"]
    if dataset_name not in valid_datasets:
        raise HTTPException(
            status_code=404,
            detail=f"Dataset '{dataset_name}' not found."
        )
        
    proof_data = get_proof_for_entry(dataset_name, key, value)
    if not proof_data:
        raise HTTPException(
            status_code=404,
            detail=f"Entry with {key}='{value}' not found in {dataset_name}, or anchor missing."
        )
        
    return proof_data


# ---------------------------------------------------------------------------
# Medicine Autocomplete Endpoint
# ---------------------------------------------------------------------------
@app.get("/api/medicines/autocomplete")
def autocomplete_medicines(q: str = ""):
    """
    GET /api/medicines/autocomplete?q={query}
    Queries the medicines database table for autocomplete suggestions.
    """
    import sqlite3
    from pathlib import Path

    DB_PATH = Path("data/prescriptiq.db")
    if not DB_PATH.exists():
        DB_PATH = Path("backend") / DB_PATH

    results = []
    if q.strip():
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            # Perform case-insensitive search using brand_name_normalized
            cursor.execute("""
                SELECT DISTINCT brand_name FROM medicines 
                WHERE brand_name_normalized LIKE ? 
                LIMIT 10
            """, (f"%{q.lower().strip()}%",))
            rows = cursor.fetchall()
            results = [r[0] for r in rows]
            conn.close()
        except Exception as e:
            logger.error(f"Error in autocomplete: {e}")

    return {"results": results}


# ---------------------------------------------------------------------------
# API index
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    return {
        "product": "PrescriptIQ API",
        "version": "1.0.0",
        "description": "Prescription transparency layer — public information only",
        "disclaimer": (
            "This API surfaces publicly available government data. "
            "It does not constitute medical advice or a recommendation to substitute any medicine."
        ),
        "endpoints": {
            "POST /api/ocr": "Extract medicines from prescription image",
            "POST /api/voice": "Transcribe patient voice + extract symptoms",
            "POST /api/resolve": "Full brand→generic resolution pipeline",
            "POST /api/diagnostics": "CGHS ceiling rate lookup for diagnostic tests",
            "POST /api/card/generate": "Generate transparency card PDF",
            "POST /api/card/image": "Generate transparency card PNG",
            "POST /api/schedule/create": "Parse prescription into medicine schedule",
            "POST /api/history/save": "Save anonymized prescription record",
            "POST /api/webhook/whatsapp": "WhatsApp prescription bot (Twilio)",
            "GET /api/demo/{name}": "Demo prescription data (fever|hypertension|diabetes)",
            "GET /api/merkle/{dataset}": "Data integrity Merkle root (nppa_prices|jan_aushadhi|medicines|cghs_diagnostics)",
            "GET /health": "Health check + system status",
            "GET /docs": "OpenAPI documentation",
        }
    }
