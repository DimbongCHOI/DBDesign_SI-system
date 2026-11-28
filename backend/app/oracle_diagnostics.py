"""Developer-only, read-only diagnostics for the final Oracle schema."""

import argparse
import re
import sys

import oracledb

from .database import OracleCheckError, describe_oracle_error, oracle_cursor

# Names from database/schema/01 and database/schema/03.
EXPECTED_TABLES = (
    "직원", "기술", "발주처", "직무", "평가회차", "평가항목",
    "개발자", "마케팅직원", "경영관리직원", "연구개발직원", "계정",
    "보유기술", "외부경력", "고객사담당자", "프로젝트", "프로젝트요구기술",
    "프로젝트인력계획", "투입요청", "프로젝트투입", "고객평가의뢰",
    "평가유형가중치", "프로젝트평가", "고객평가", "PM평가", "동료평가",
    "자기평가", "평가항목결과",
)
EXPECTED_TRIGGERS = (
    "DBP_TR_EMP", "DBP_TR_DEV", "DBP_TR_MARKETING", "DBP_TR_MANAGEMENT",
    "DBP_TR_RESEARCH", "DBP_TR_CAREER", "DBP_TR_JOB", "DBP_TR_PROJECT",
    "DBP_TR_PLAN", "DBP_TR_ASSIGN", "DBP_TR_REQUEST", "DBP_TR_CUSTOMER_CONTACT",
    "DBP_TR_CUSTOMER_REQ", "DBP_TR_ROUND", "DBP_TR_WEIGHTS", "DBP_TR_EVAL",
    "DBP_TR_CUSTOMER_EVAL", "DBP_TR_PM_EVAL", "DBP_TR_PEER_EVAL",
    "DBP_TR_SELF_EVAL", "DBP_TR_RESULT", "DBP_TR_CRITERIA",
)
COUNT_TABLES = (
    "직원", "개발자", "프로젝트", "프로젝트투입", "투입요청",
    "프로젝트평가", "평가항목결과",
)
# Additional lookup tables used by the two planned demos.
SELECT_TABLES = COUNT_TABLES + (
    "경영관리직원", "직무", "기술", "보유기술", "프로젝트요구기술",
    "평가회차", "평가항목", "평가유형가중치",
)
SCHEMA_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_$#]{0,127}")


def _report_objects(
    cursor: oracledb.Cursor, owner: str, owner_session: bool
) -> tuple[set[str], bool]:
    cursor.execute(
        """
        SELECT object_type, object_name, status
        FROM all_objects
        WHERE owner = :owner
          AND object_type IN ('TABLE', 'PACKAGE', 'PACKAGE BODY', 'TRIGGER')
        """,
        owner=owner,
    )
    objects = {(kind, name): status for kind, name, status in cursor}

    cursor.execute(
        "SELECT trigger_name, status FROM all_triggers WHERE owner = :owner",
        owner=owner,
    )
    trigger_states = dict(cursor.fetchall())

    unavailable = "없음" if owner_session else "미확인 (없거나 카탈로그 조회 권한 부족)"
    visible_tables = {name for name in EXPECTED_TABLES if ("TABLE", name) in objects}
    print(f"업무 테이블 {len(visible_tables)}/{len(EXPECTED_TABLES)}개 확인")
    missing = [name for name in EXPECTED_TABLES if name not in visible_tables]
    if missing:
        print(f"  {unavailable} — {', '.join(missing)}")
    complete = not missing

    for kind in ("PACKAGE", "PACKAGE BODY"):
        status = objects.get((kind, "DBP_BR"))
        print(f"DBP_BR {kind} — {status or unavailable}")
        if status != "VALID":
            complete = False

    found_triggers = sum(
        ("TRIGGER", name) in objects or name in trigger_states for name in EXPECTED_TRIGGERS
    )
    print(f"업무 트리거 {found_triggers}/{len(EXPECTED_TRIGGERS)}개 확인")
    for name in EXPECTED_TRIGGERS:
        validity = objects.get(("TRIGGER", name))
        enabled = trigger_states.get(name)
        if validity is None and enabled is None:
            print(f"  {name} — {unavailable}")
        else:
            print(f"  {name} — {validity or '유효 상태 미확인'} / {enabled or '활성 상태 미확인'}")
        if validity != "VALID" or enabled != "ENABLED":
            complete = False

    return visible_tables, complete


def _report_select_access(
    cursor: oracledb.Cursor, owner: str, visible_tables: set[str]
) -> bool:
    print("시연 업무 테이블 SELECT 권한 및 주요 데이터 건수")
    complete = True
    for table in SELECT_TABLES:
        # The owner passed validation and table names are fixed by the DDL allowlist.
        target = f'"{owner}"."{table}"'
        try:
            if table in COUNT_TABLES:
                cursor.execute(f"SELECT COUNT(*) FROM {target}")
                row = cursor.fetchone()
                if row is None:
                    print(f"  {table} — COUNT(*) 결과 없음")
                    complete = False
                    continue
                print(f"  {table} — SELECT 가능, {row[0]}건")
            else:
                cursor.execute(f"SELECT 1 FROM {target} WHERE 1 = 0")
                print(f"  {table} — SELECT 가능")
        except oracledb.Error as exc:
            error = describe_oracle_error(exc)
            if error.code in {"ORA-01031", "ORA-00942"} and table in visible_tables:
                error = OracleCheckError("SELECT 권한 부족", error.code)
            print(f"  {table} — {error}")
            complete = False
    return complete


def _inspect(cursor: oracledb.Cursor, schema: str | None) -> bool:
    cursor.execute(
        "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'), "
        "SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM DUAL"
    )
    session = cursor.fetchone()
    if session is None:
        raise OracleCheckError("Oracle 접속 세션 정보를 확인할 수 없음")
    user, current_schema = session
    owner = schema or current_schema
    if not SCHEMA_NAME.fullmatch(owner):
        raise OracleCheckError("검증할 Oracle 스키마 이름의 형식 확인 필요")

    print(f"접속 사용자 {user} / 현재 스키마 {current_schema} / 검증 대상 {owner}")
    tables, objects_ok = _report_objects(cursor, owner, owner == user)
    access_ok = _report_select_access(cursor, owner, tables)
    return objects_ok and access_ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Oracle 구축 스키마 읽기 전용 진단")
    parser.add_argument("--schema", help="검증할 Oracle 스키마 이름 (기본값 현재 스키마)")
    args = parser.parse_args(argv)
    if args.schema is not None and not SCHEMA_NAME.fullmatch(args.schema):
        parser.error("--schema에는 Oracle 일반 식별자를 사용하세요")
    owner = args.schema.upper() if args.schema else None

    try:
        with oracle_cursor() as cursor:
            complete = _inspect(cursor, owner)
    except OracleCheckError as exc:
        print(f"Oracle 진단 실패 — {exc}", file=sys.stderr)
        return 1
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
