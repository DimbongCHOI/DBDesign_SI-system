import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

import oracledb
from fastapi import HTTPException

from ..database import OracleCheckError, describe_oracle_error, get_connection

logger = logging.getLogger(__name__)

IDENTITY_SQL = """
    SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'),
           SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA'),
           SYS_CONTEXT('USERENV', 'PROXY_USER')
    FROM DUAL
"""
DEMO_IDENTITY = ("DBPROJECT_DEMO", "DBPROJECT_DEMO", None)
CONFLICTS = {
    "ORA-00001": "이미 저장된 데이터와 충돌합니다.",
    "ORA-00054": "다른 작업이 처리 중입니다. 잠시 뒤 다시 시도해 주세요.",
    "ORA-00060": "다른 작업과 충돌했습니다. 최신 상태를 확인해 주세요.",
    "ORA-30006": "다른 작업이 처리 중입니다. 잠시 뒤 다시 시도해 주세요.",
    "ORA-20505": "요청 시점의 프로젝트 담당 PM만 등록할 수 있습니다.",
    "ORA-20506": "현재 프로젝트에 충원 요청을 등록할 수 없습니다.",
    "ORA-20507": "해당 개발자를 현재 배정할 수 없습니다.",
    "ORA-20508": "투입기간이 프로젝트 기간을 벗어납니다.",
    "ORA-20509": "동시 투입률이 100%를 초과합니다.",
    "ORA-20510": "같은 기간에 PM이 중복 배정됩니다.",
    "ORA-20512": "투입 조건이 승인 요청과 일치하지 않습니다.",
    "ORA-20513": "승인 인원을 초과할 수 없습니다.",
    "ORA-20514": "완료 상태와 배정 인원이 일치하지 않습니다.",
    "ORA-20526": "현재 프로젝트에 인력을 배정할 수 없습니다.",
    "ORA-20540": "요청의 처리 상태가 변경되었습니다.",
    "ORA-20541": "승인 조건 또는 승인자 자격을 다시 확인해 주세요.",
}


@contextmanager
def demo_cursor(*, write: bool = False) -> Iterator[oracledb.Cursor]:
    if write and os.getenv("DEMO_ALLOW_WRITES") != "true":
        raise HTTPException(503, "시연 DB 쓰기가 비활성화되어 있습니다.")
    try:
        with get_connection(demo=True) as connection, connection.cursor() as cursor:
            cursor.execute(IDENTITY_SQL)
            if cursor.fetchone() != DEMO_IDENTITY:
                raise HTTPException(503, "승인된 시연 스키마를 확인할 수 없습니다.")
            try:
                yield cursor
                if write:
                    connection.commit()
            except Exception:
                if write:
                    try:
                        connection.rollback()
                    except oracledb.Error:
                        logger.warning("시연 DB 롤백 확인 실패")
                raise
    except oracledb.Error as exc:
        safe = describe_oracle_error(exc)
        logger.warning("시연 DB 작업 실패 (%s)", safe)
        if safe.code in CONFLICTS:
            raise HTTPException(409, CONFLICTS[safe.code]) from None
        if safe.code in {"ORA-01400", "ORA-01438", "ORA-02290", "ORA-02291", "ORA-12899"}:
            raise HTTPException(422, "입력값이 데이터베이스 제약조건을 충족하지 않습니다.") from None
        raise HTTPException(503, "시연 DB 작업을 완료하지 못했습니다.") from None
    except (OracleCheckError, OSError):
        logger.warning("시연 DB 접속 설정 또는 연결 확인 실패")
        raise HTTPException(503, "시연 DB 연결을 확인해 주세요.") from None
