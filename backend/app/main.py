"""FastAPI app scaffold. No business queries are implemented yet."""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .database import check_database

app = FastAPI(title="DBDesign SI System", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "dbdesign-si-backend"}


@app.get("/api/health/database")
def database_health() -> dict[str, str]:
    try:
        if not check_database():
            raise RuntimeError("Oracle did not return an expected value")
    except Exception as exc:
        # Avoid sending connection details or credentials to the client.
        raise HTTPException(
            status_code=503,
            detail="Oracle database is unavailable or not configured.",
        ) from exc

    return {"status": "ok", "database": "oracle"}
