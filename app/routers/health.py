from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Server check only: answers when the server is running. Doesn't touch the database.

    Useful when the tablet can't reach the backend; the app screens don't use it.
    """
    return HealthResponse(status="ok")
