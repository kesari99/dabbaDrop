from fastapi.responses import JSONResponse

from app.database.session import check_db_connection
from app.schemas import HealthResponse


def health() -> JSONResponse:
    """200 when the database answers, 503 when it doesn't."""
    db_ok = check_db_connection()
    body = HealthResponse(
        status="ok" if db_ok else "degraded",
        database="connected" if db_ok else "unreachable",
    )
    return JSONResponse(status_code=200 if db_ok else 503, content=body.model_dump())
