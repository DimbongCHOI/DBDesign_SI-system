"""FastAPI application and service health endpoints."""

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .assignments.router import router as assignment_router
from .database import OracleCheckError, check_database
from .demo import router as demo_router
from .evaluations.router import router as evaluation_router
from .staffing.router import router as staffing_router

logger = logging.getLogger(__name__)

app = FastAPI(title="DBDesign SI System", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(staffing_router)
app.include_router(evaluation_router)
app.include_router(assignment_router)
app.include_router(demo_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "dbdesign-si-backend"}


@app.get("/api/health/database")
def database_health() -> dict[str, str]:
    try:
        if not check_database():
            raise OracleCheckError("Oracle 연결 확인 쿼리의 응답값 불일치")
    except OracleCheckError as exc:
        logger.warning("Oracle 상태 확인 실패 (%s)", exc)
    except Exception as exc:
        logger.error("Oracle 상태 확인 중 예기치 않은 오류 (%s)", type(exc).__name__)
    else:
        return {"status": "ok", "database": "oracle"}

    raise HTTPException(
        status_code=503,
        detail="Oracle database is unavailable or not configured.",
    ) from None
