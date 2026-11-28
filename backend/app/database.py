"""Oracle Thin connections and safe read-only connection checks."""

import logging
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import oracledb
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
oracledb.enable_thin_mode()
try:
    load_dotenv(
        Path(__file__).resolve().parents[1] / ".env",
        interpolate=False,
        encoding="utf-8-sig",
    )
except (OSError, UnicodeError):
    logger.warning("Oracle 로컬 .env 파일을 읽을 수 없습니다")

_REQUIRED_SETTINGS = ("ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_DSN")
_ERROR_REASONS = {
    "DPY-4000": "Oracle 접속 주소 또는 TNS 별칭 확인 필요",
    "ORA-12154": "Oracle 접속 주소 또는 TNS 별칭 확인 필요",
    "DPY-6001": "리스너에 PDB 서비스명이 등록되어 있지 않음",
    "ORA-12514": "리스너에 PDB 서비스명이 등록되어 있지 않음",
    "DPY-6005": "Oracle 서버 또는 리스너에 접속할 수 없음",
    "ORA-12170": "Oracle 연결 시간 초과",
    "ORA-12541": "Oracle 서버 또는 리스너에 접속할 수 없음",
    "ORA-01017": "Oracle 계정 인증 실패",
    "ORA-01045": "Oracle 계정에 접속 권한이 없음",
    "ORA-28000": "Oracle 계정 잠김",
    "ORA-28001": "Oracle 계정 비밀번호 만료",
    "ORA-01031": "Oracle 작업에 필요한 권한 부족",
    "ORA-00942": "테이블이 없거나 SELECT 권한 부족",
}


class OracleCheckError(RuntimeError):
    """A database error whose text is safe for server logs and the CLI."""

    def __init__(self, reason: str, code: str | None = None):
        self.code = code
        super().__init__(f"{reason} ({code})" if code else reason)


def describe_oracle_error(exc: oracledb.Error) -> OracleCheckError:
    details = exc.args[0] if exc.args else None
    code = getattr(details, "full_code", None)
    if not isinstance(code, str) or not re.fullmatch(r"(?:ORA-\d{5}|DPY-\d{4})", code):
        return OracleCheckError("Oracle 드라이버 작업 실패")
    return OracleCheckError(_ERROR_REASONS.get(code, "Oracle 작업 실패"), code)


def get_connection(*, demo: bool = False) -> oracledb.Connection:
    """Return a fresh connection. Callers must close it."""
    prefix = "DEMO_" if demo else ""
    settings = {prefix + key: os.getenv(prefix + key, "") for key in _REQUIRED_SETTINGS}
    missing = [key for key, value in settings.items() if not value.strip()]
    if missing:
        raise OracleCheckError(f"Oracle 환경변수 미설정 ({', '.join(missing)})")
    if demo and settings["DEMO_ORACLE_USER"] != "DBPROJECT_DEMO":
        raise OracleCheckError("시연 Oracle 접속 계정 확인 필요")

    try:
        return oracledb.connect(
            user=settings[prefix + "ORACLE_USER"],
            password=settings[prefix + "ORACLE_PASSWORD"],
            dsn=settings[prefix + "ORACLE_DSN"],
            tcp_connect_timeout=5,
        )
    except oracledb.Error as exc:
        raise describe_oracle_error(exc) from None
    except OSError:
        raise OracleCheckError("Oracle 서버 또는 리스너에 접속할 수 없음") from None
    except ValueError:
        raise OracleCheckError("Oracle 접속 설정 형식 확인 필요") from None


@contextmanager
def oracle_cursor() -> Iterator[oracledb.Cursor]:
    """Close both resources, including when a statement or fetch fails."""
    try:
        with get_connection() as connection, connection.cursor() as cursor:
            yield cursor
    except oracledb.Error as exc:
        raise describe_oracle_error(exc) from None
    except OSError:
        raise OracleCheckError("Oracle 서버 연결 또는 통신 실패") from None


def check_database() -> bool:
    """Return True only when the configured Oracle database responds."""
    with oracle_cursor() as cursor:
        cursor.execute("SELECT 1 FROM DUAL")
        return cursor.fetchone() == (1,)
