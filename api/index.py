# Vercel entry point: serves the FastAPI app in backend/ as one Python function.
# Every /api/* request is rewritten here (see vercel.json); the app sees the original path.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from main import app  # noqa: E402,F401
