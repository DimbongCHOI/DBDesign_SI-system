"""Oracle session isolation and runtime statistics for a developer CLI."""

import os
import re
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter

import oracledb
from dotenv import load_dotenv

from .queries import INDEX_NAME, MV_NAME, PERF_OWNER, compare_rows, equivalent

IDENTITY_SQL = """
    SELECT SYS_CONTEXT('USERENV','SESSION_USER'),
           SYS_CONTEXT('USERENV','CURRENT_SCHEMA'),
           SYS_CONTEXT('USERENV','PROXY_USER')
    FROM DUAL
"""
KEY_TABLES = ("직원", "평가회차", "프로젝트평가", "평가항목결과", "평가유형가중치")


class ExperimentError(RuntimeError):
    """Safe, operator-facing error."""


@contextmanager
def connect_perf():
    load_dotenv(Path(__file__).with_name(".env"), interpolate=False, encoding="utf-8-sig")
    user = os.getenv("PERF_ORACLE_USER")
    secret = os.getenv("PERF_ORACLE_PASSWORD")
    dsn = os.getenv("PERF_ORACLE_DSN")
    if (user or "").strip() != PERF_OWNER or not secret or not dsn:
        raise ExperimentError("PERF_ORACLE_USER=DBPROJECT_PERF 및 별도 비밀번호·DSN이 필요합니다.")
    oracledb.enable_thin_mode()
    with oracledb.connect(user=PERF_OWNER, password=secret, dsn=dsn, tcp_connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(IDENTITY_SQL)
            if cursor.fetchone() != (PERF_OWNER, PERF_OWNER, None):
                raise ExperimentError("실제 비프록시 DBPROJECT_PERF 세션만 허용됩니다.")
        yield connection


def fetch(cursor, statement: str, **binds) -> list[tuple]:
    return cursor.execute(statement, binds).fetchall()


def prepare(connection, round_id: int, *, need_clean: bool) -> dict:
    with connection.cursor() as cursor:
        table_count, fk_count, triggers, packages, invalid = fetch(cursor, """
            SELECT (SELECT COUNT(*) FROM USER_TABLES WHERE table_name <> :mv_name),
                   (SELECT COUNT(*) FROM USER_CONSTRAINTS WHERE constraint_type='R'
                    AND status='ENABLED' AND validated='VALIDATED'),
                   (SELECT COUNT(*) FROM USER_TRIGGERS WHERE trigger_name LIKE 'DBP_TR_%' AND status='ENABLED'),
                   (SELECT COUNT(*) FROM USER_OBJECTS WHERE object_name='DBP_BR'
                    AND object_type IN ('PACKAGE','PACKAGE BODY') AND status='VALID'),
                   (SELECT COUNT(*) FROM USER_OBJECTS WHERE object_name LIKE 'DBP_TR_%' AND status <> 'VALID')
            FROM DUAL
        """, mv_name=MV_NAME)[0]
        if (table_count, fk_count, triggers, packages, invalid) != (27, 38, 22, 2, 0):
            raise ExperimentError("실험 스키마의 구축 01→02→03 및 검증 상태를 확인하세요.")
        if any(fetch(cursor, """
            SELECT 1 FROM USER_CONSTRAINTS WHERE constraint_type IN ('P','U','R','C')
              AND (status <> 'ENABLED' OR validated <> 'VALIDATED')
        """)):
            raise ExperimentError("비활성 또는 미검증 제약조건을 확인하세요.")
        cursor.callproc("DBPROJECT_PERF.DBP_BR.CHECK_ALL")
        if need_clean and fetch(cursor, """
            SELECT object_name FROM USER_OBJECTS WHERE object_name IN (:ix_name, :mv_name)
        """, ix_name=INDEX_NAME, mv_name=MV_NAME):
            raise ExperimentError("기준선에 앞서 이전 실험 전용 인덱스·MV를 초기화하세요.")
        calendar = fetch(cursor, """
            SELECT 연도, 회차구분, 확정여부 FROM DBPROJECT_PERF.평가회차 WHERE 회차번호=:round_id
        """, round_id=round_id)
        if not calendar:
            raise ExperimentError("선택한 회차가 실험 스키마에 없습니다.")
        year, half, confirmed = calendar[0]
        shape = {
            "employees": fetch(cursor, "SELECT COUNT(*) FROM DBPROJECT_PERF.직원")[0][0],
            "rounds": fetch(cursor, "SELECT COUNT(*) FROM DBPROJECT_PERF.평가회차")[0][0],
            "evaluations": fetch(cursor, "SELECT COUNT(*) FROM DBPROJECT_PERF.프로젝트평가")[0][0],
            "items": fetch(cursor, "SELECT COUNT(*) FROM DBPROJECT_PERF.평가항목결과")[0][0],
            "round_evaluations": fetch(cursor, """
                SELECT COUNT(*) FROM DBPROJECT_PERF.프로젝트평가 WHERE 회차번호=:round_id
            """, round_id=round_id)[0][0],
            "round_items": fetch(cursor, """
                SELECT COUNT(*) FROM DBPROJECT_PERF.평가항목결과 i
                JOIN DBPROJECT_PERF.프로젝트평가 p ON p.평가번호=i.평가번호 WHERE p.회차번호=:round_id
            """, round_id=round_id)[0][0],
        }
        stats = [
            {"table": name, "num_rows": count, "last_analyzed": analyzed.isoformat() if analyzed else None,
             "stale": stale}
            for name, count, analyzed, stale in fetch(cursor, """
                SELECT table_name,num_rows,last_analyzed,stale_stats FROM USER_TAB_STATISTICS
                WHERE object_type='TABLE' ORDER BY table_name
            """) if name in KEY_TABLES
        ]
        return {
            "oracle_version": connection.version,
            "driver_version": oracledb.__version__,
            "round": {"id": round_id, "year": year, "half": half, "confirmed": confirmed == "Y"},
            "shape": shape,
            "table_statistics": stats,
            "constraints": {"foreign_keys": fk_count, "triggers": triggers},
        }


def index_inventory(cursor) -> list[dict]:
    indexes = {}
    for name, table, visibility, status, column in fetch(cursor, """
        SELECT i.index_name,i.table_name,i.visibility,i.status,c.column_name
        FROM USER_INDEXES i JOIN USER_IND_COLUMNS c ON c.index_name=i.index_name
        WHERE i.table_name IN ('프로젝트평가','평가항목결과','평가유형가중치',:mv_name)
        ORDER BY i.table_name,i.index_name,c.column_position
    """, mv_name=MV_NAME):
        item = indexes.setdefault(name, {
            "name": name, "table": table, "visibility": visibility, "status": status, "columns": [],
        })
        item["columns"].append(column)
    return list(indexes.values())


def number_as_decimal(cursor, metadata):
    if metadata.type_code is oracledb.DB_TYPE_NUMBER:
        return cursor.var(Decimal, arraysize=cursor.arraysize)
    return None


def runtime_stats(cursor, statement: str, *, include_plan: bool) -> dict:
    result = dict(buffers=None, reads=None, actual_rows=None, sql_id=None, child=None,
                  plan_hash=None, plan=None, operations=[])
    try:
        cursor.execute("""
            SELECT prev_sql_id, prev_child_number FROM V$SESSION
            WHERE sid=TO_NUMBER(SYS_CONTEXT('USERENV','SID'))
        """)
        key = cursor.fetchone()
        if not key or key[0] is None or key[1] is None:
            return result
        sql_id, child = key
        binds = {"sql_id": sql_id, "child": child}
        matched = fetch(cursor, """
            SELECT sql_fulltext, plan_hash_value FROM V$SQL
            WHERE sql_id=:sql_id AND child_number=:child AND parsing_schema_name='DBPROJECT_PERF'
        """, **binds)
        if len(matched) != 1:
            return result
        sql_text, plan_hash = matched[0]
        if isinstance(sql_text, oracledb.LOB):
            sql_text = sql_text.read()
        if sql_text.strip() != statement.strip():
            return result
        result.update(sql_id=sql_id, child=child, plan_hash=plan_hash)
        root = fetch(cursor, """
            SELECT last_cr_buffer_gets,last_cu_buffer_gets,last_disk_reads,last_output_rows
            FROM V$SQL_PLAN_STATISTICS_ALL
            WHERE sql_id=:sql_id AND child_number=:child AND id=0 AND last_starts>0
        """, **binds)
        if len(root) == 1:
            consistent, current, reads, rows = root[0]
            result.update(buffers=None if consistent is None and current is None else (consistent or 0)+(current or 0),
                          reads=reads, actual_rows=rows)
        if include_plan:
            result["operations"] = [
                {"operation": operation, "options": options, "owner": owner, "object": name,
                 "access_predicates": access, "filter_predicates": predicate}
                for operation, options, owner, name, access, predicate in fetch(cursor, """
                    SELECT operation,options,object_owner,object_name,access_predicates,filter_predicates FROM V$SQL_PLAN
                    WHERE sql_id=:sql_id AND child_number=:child ORDER BY id
                """, **binds)
            ]
            lines = fetch(cursor, """
                SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR(
                    :sql_id,:child,'ALLSTATS LAST +ALIAS -PROJECTION'))
            """, **binds)
            result["plan"] = "\n".join(line or "" for line, in lines) if lines else None
    except oracledb.Error as exc:
        result["stats_issue"] = safe_code(exc)
    return result


def safe_code(exc) -> str:
    details = exc.args[0] if exc.args else None
    code = getattr(details, "full_code", None)
    return code if isinstance(code, str) and re.fullmatch(r"(?:ORA-\d{5}|DPY-\d{4})", code) else "Oracle 오류"


def measured_median(samples: list[dict], field: str) -> float | None:
    values = [sample[field] for sample in samples if sample[field] is not None]
    return median(values) if values else None


def measure(connection, statement: str, binds: dict, repeats: int) -> tuple[dict, list[tuple]]:
    with connection.cursor() as query, connection.cursor() as stats:
        query.arraysize = 200
        query.outputtypehandler = number_as_decimal
        samples = []
        reference = None
        stable = True
        for number in range(repeats + 1):
            started = perf_counter()
            rows = query.execute(statement, binds).fetchall()
            elapsed = (perf_counter() - started) * 1000
            info = runtime_stats(stats, statement, include_plan=number in (0, repeats))
            if info["actual_rows"] is not None and info["actual_rows"] != len(rows):
                info["stats_issue"] = "반환 행 수와 루트 통계 불일치"
                for field in ("buffers", "reads", "actual_rows"):
                    info[field] = None
            samples.append({"elapsed_ms": elapsed, "rows": len(rows), **info})
            if reference is None:
                reference = rows
            else:
                stable = stable and rows == reference
        warm = samples[1:]
        medians = {field: measured_median(warm, field) for field in ("elapsed_ms", "buffers", "reads", "actual_rows")}
        measured = {field: sum(sample[field] is not None for sample in warm) for field in medians}
        return {
            "first": samples[0], "repeats": warm, "median": medians, "samples_with_metrics": measured,
            "stable": stable, "rows": len(reference), "last_plan": samples[-1]["plan"],
            "last_operations": samples[-1]["operations"],
        }, reference


def result_rows(cursor, sql: str, binds: dict) -> list[tuple]:
    cursor.outputtypehandler = number_as_decimal
    try:
        return cursor.execute(sql, binds).fetchall()
    finally:
        cursor.outputtypehandler = None


def timed(cursor, sql: str) -> float:
    started = perf_counter()
    cursor.execute(sql)
    return (perf_counter() - started) * 1000


REFRESH_SQL = """
    BEGIN SYS.DBMS_MVIEW.REFRESH('DBPROJECT_PERF.PERF_EVALUATION_AVG_MV', 'C', atomic_refresh=>TRUE); END;
"""


def refresh_probe(connection, base: str, materialized: str, binds: dict, reference: list[tuple], record: dict) -> None:
    with connection.cursor() as cursor:
        row = fetch(cursor, """
            SELECT i.평가번호,i.평가항목번호,i.평점
            FROM DBPROJECT_PERF.평가항목결과 i
            JOIN DBPROJECT_PERF.프로젝트평가 p ON p.평가번호=i.평가번호
            JOIN DBPROJECT_PERF.평가회차 r ON r.회차번호=p.회차번호
            WHERE p.회차번호=:round_id AND (:employee_id IS NULL OR p.피평가자직원번호=:employee_id)
              AND r.확정여부='N' AND i.평점 BETWEEN 2 AND 4
            ORDER BY i.평가번호,i.평가항목번호 FETCH FIRST 1 ROW ONLY
        """, **binds)
        if not row:
            raise ExperimentError("갱신 검증에는 선택 범위의 미확정 2~4점 항목이 필요합니다.")
        evaluation_id, item_id, original = row[0]
        changed = 3 if original != 3 else 4
        target = {"evaluation_id": evaluation_id, "item_id": item_id}
        update = """
            UPDATE DBPROJECT_PERF.평가항목결과 SET 평점=:new_rating
            WHERE 평가번호=:evaluation_id AND 평가항목번호=:item_id AND 평점=:old_rating
        """
        record["probe_recovery"] = {**target, "original": original, "probe": changed}
        cursor.execute(update, **target, old_rating=original, new_rating=changed)
        if cursor.rowcount != 1:
            connection.rollback()
            raise ExperimentError("갱신 검증 항목이 변경되었습니다.")
        try:
            connection.commit()
            updated = result_rows(cursor, base, binds)
            old_mv = result_rows(cursor, materialized, binds)
            record["saw_source_change"] = updated != reference and old_mv == reference
            record["refresh_ms"] = timed(cursor, REFRESH_SQL)
            record["matches_after_refresh"] = equivalent(compare_rows(updated, result_rows(cursor, materialized, binds)))
        finally:
            cursor.execute(update, **target, old_rating=changed, new_rating=original)
            if cursor.rowcount != 1:
                connection.rollback()
                raise ExperimentError("실험 항목 복구를 확인하세요. 비공개 보고서의 probe_recovery를 참고하세요.")
            connection.commit()
            record["restore_refresh_ms"] = timed(cursor, REFRESH_SQL)
            record["restored"] = (
                result_rows(cursor, base, binds) == reference and result_rows(cursor, materialized, binds) == reference
            )
            if record["restored"]:
                del record["probe_recovery"]
