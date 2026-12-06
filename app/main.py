"""Creates the FastAPI app and adds the routers. Run it with: uvicorn app.main:app --reload"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.errors import add_error_handlers
from app.middleware import BodySizeLimit, RequestLog, setup_logging
from app.routers import health, patients, sessions

app = FastAPI(
    title="Remini API",
    description="Back end for Remini, the adaptive reminiscence platform.",
    version="0.1.0",
)

# Every error uses the shape in docs/API_CONTRACT.md.
add_error_handlers(app)

# One log line per request, and the 1 MB body limit (BE-07). The last one added runs first,
# so every request is logged, including one refused for its size.
setup_logging()
app.add_middleware(BodySizeLimit)
app.add_middleware(RequestLog)

# One router per area. New areas are added here, e.g. patients.router, sessions.router.
app.include_router(health.router)
app.include_router(patients.router)
app.include_router(sessions.router)

# Photo files: image_url in the database is a file name inside media/.
MEDIA_DIR = Path(__file__).resolve().parent.parent / "media"
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")
