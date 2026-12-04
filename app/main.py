"""Creates the FastAPI app and adds the routers. Run it with: uvicorn app.main:app --reload"""

from fastapi import FastAPI

from app.routers import health, sessions

app = FastAPI(
    title="Remini API",
    description="Back end for Remini, the adaptive reminiscence platform.",
    version="0.1.0",
)

# One router per area. New areas are added here, e.g. patients.router, sessions.router.
app.include_router(health.router)
app.include_router(sessions.router)
