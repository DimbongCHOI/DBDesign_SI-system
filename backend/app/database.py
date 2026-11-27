"""Oracle connection helper. Read-only connection check only at this phase."""

import os
from pathlib import Path

import oracledb
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def get_connection() -> oracledb.Connection:
    """Return a fresh connection. Callers must close it."""
    required = ("ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_DSN")
    if not all(os.getenv(key) for key in required):
        raise RuntimeError("Oracle connection variables are not configured.")

    return oracledb.connect(
        user=os.environ["ORACLE_USER"],
        password=os.environ["ORACLE_PASSWORD"],
        dsn=os.environ["ORACLE_DSN"],
    )


def check_database() -> bool:
    """Return True only when the configured Oracle database responds."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM DUAL")
            row = cursor.fetchone()
            return row is not None and row[0] == 1
