"""Oracle session isolation and runtime statistics for a developer CLI."""

import os
import re
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import NamedTuple

import oracledb
from dotenv import load_dotenv

from .queries import (
    INDEX_NAME, LARGE_OWNER, MV_NAME, PERF_OWNER, PERF_OWNERS,
    compare_rows, equivalent, experiment_owner, experiment_scope, owner_sql,
)

IDENTITY_SQL = """
    SELECT SYS_CONTEXT('USERENV','SESSION_USER'),
           SYS_CONTEXT('USERENV','CURRENT_SCHEMA'),
           SYS_CONTEXT('USERENV','PROXY_USER')
    FROM DUAL
"""
KEY_TABLES = ("직원", "평가회차", "프로젝트평가", "평가항목결과", "평가유형가중치")


class ExperimentError(RuntimeError):
    """Safe, operator-facing error."""


class OracleOperationError(ExperimentError):
    def __init__(self, stage: str, operation: str, exc: oracledb.Error):
        code = safe_code(exc)
        details = oracle_error_details(exc)
        self.diagnostic = {"code": code, "stage": stage, "operation": operation, "details": details}
        summary = " / ".join(
            f"{item['code']} {item['message']}" for item in details if item["code"] != code
        )
        suffix = f" · {summary}" if summary else ""
        description = f" {ERROR_DETAILS[code]}" if code in ERROR_DETAILS else ""
        first_location = next((item for item in details if "line" in item), None)
        location = f" · 줄 {first_location['line']}, 열 {first_location['column']}" if first_location else ""
        super().__init__(f"{stage} / {operation} · {code}{description}{location}{suffix}")


@contextmanager
def oracle_operation(stage: str, operation: str):
    try:
        yield
    except oracledb.Error as exc:
        raise OracleOperationError(stage, operation, exc) from None


@contextmanager
def connect_perf(owner: str = PERF_OWNER):
    if owner not in PERF_OWNERS:
        raise ExperimentError("지원하는 실험 스키마를 지정하세요.")
    env_file, prefix = (".env.large", "PERF_LARGE_ORACLE") if owner == LARGE_OWNER else (".env", "PERF_ORACLE")
    load_dotenv(Path(__file__).with_name(env_file), interpolate=False, encoding="utf-8-sig")
    user = os.getenv(f"{prefix}_USER")
    secret = os.getenv(f"{prefix}_PASSWORD")
    dsn = os.getenv(f"{prefix}_DSN")
    if (user or "").strip() != owner or not secret or not dsn:
        raise ExperimentError(f"{prefix}_USER={owner} 및 별도 비밀번호·DSN이 필요합니다.")
    oracledb.enable_thin_mode()
    with oracledb.connect(user=owner, password=secret, dsn=dsn, tcp_connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(IDENTITY_SQL)
            if cursor.fetchone() != (owner, owner, None):
                raise ExperimentError(f"실제 비프록시 {owner} 세션만 허용됩니다.")
        with experiment_scope(owner):
            yield connection


def fetch(cursor, statement: str, **binds) -> list[tuple]:
    return cursor.execute(owner_sql(statement), binds).fetchall()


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
        cursor.callproc(owner_sql("DBPROJECT_PERF.DBP_BR.CHECK_ALL"))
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


class CursorKey(NamedTuple):
    sql_id: str
    child: int
    address: str


class CursorSample(NamedTuple):
    plan_hash: int
    executions: int
    full_fetches: int
    load: tuple[str, int]


def cursor_snapshot(cursor, statement: str) -> tuple[dict[CursorKey, CursorSample], bool]:
    matches = {}
    different_text = False
    for sql_id, child, address, load_time, loads, sql_text, plan_hash, executions, full_fetches in fetch(cursor, """
        SELECT sql_id,child_number,RAWTOHEX(child_address),last_load_time,loads,
               sql_fulltext,plan_hash_value,executions,end_of_fetch_count
        FROM SYS.V_$SQL
        WHERE sql_text LIKE :prefix AND parsing_schema_name=:owner
    """, prefix=statement.partition("\n")[0] + "%", owner=experiment_owner()):
        if isinstance(sql_text, oracledb.LOB):
            sql_text = sql_text.read()
        if sql_text.strip() != statement.strip():
            different_text = True
            continue
        matches[CursorKey(sql_id, child, address)] = CursorSample(plan_hash, executions, full_fetches, (load_time, loads))
    return matches, different_text


def cursor_just_fetched(before: dict[CursorKey, CursorSample], after: dict[CursorKey, CursorSample]):
    completed = []
    for key, current in after.items():
        prior = before.get(key)
        current_counts = (current.executions, current.full_fetches)
        if prior is None or (current.load != prior.load and current_counts == (1, 1)):
            delta = current_counts
        else:
            delta = (current.executions - prior.executions, current.full_fetches - prior.full_fetches)
        if delta == (1, 1):
            completed.append(key)
        elif delta != (0, 0):
            return []
    return completed


def formatted_plan_matches(plan: str, sql_id: str, child: int, plan_hash: int) -> bool:
    identity = re.search(r"(?i)\bSQL[ _]ID\s*:?\s+([a-z0-9]{13}),\s*child number\s*:?\s+(\d+)\b", plan)
    hash_match = re.search(r"(?im)^\s*Plan hash value:\s*(\d+)\b", plan)
    return bool(identity and hash_match and plan_hash and identity.groups() == (sql_id, str(child))
                and int(hash_match[1]) == plan_hash)


def runtime_stats(cursor, statement: str, before: dict | None, *, include_plan: bool) -> tuple[dict, dict | None]:
    result = dict(buffers=None, reads=None, actual_rows=None, sql_id=None, child=None,
                  plan_hash=None, plan=None, operations=[], cursor_source=None,
                  previous_sql_id=None, previous_child=None)
    after = None
    step = "V$SESSION"
    try:
        cursor.execute("""
            SELECT prev_sql_id, prev_child_number FROM SYS.V_$SESSION
            WHERE sid=TO_NUMBER(SYS_CONTEXT('USERENV','SID'))
        """)
        previous = cursor.fetchone() or (None, None)
        result.update(previous_sql_id=previous[0], previous_child=previous[1])

        step = "V$SQL"
        after, different_text = cursor_snapshot(cursor, statement)
        if not after:
            result["stats_issue"] = "sql_text_mismatch" if different_text else "cursor_not_in_v_sql"
            result["stats_step"] = step
            return result, after
        if before is None:
            result["stats_issue"] = "cursor_snapshot_missing"
            result["stats_step"] = step
            return result, after
        completed = cursor_just_fetched(before, after)
        if len(completed) != 1:
            result["stats_issue"] = "cursor_execution_ambiguous" if completed else "cursor_execution_unconfirmed"
            result["stats_step"] = step
            return result, after

        key = completed[0]
        plan_hash = after[key].plan_hash
        result.update(sql_id=key.sql_id, child=key.child, plan_hash=plan_hash,
                      cursor_source="session_previous" if key[:2] == previous else "tagged_full_fetch")
        binds = {"sql_id": key.sql_id, "child": key.child, "address": key.address, "plan_hash": plan_hash}
        step = "V$SQL_PLAN_STATISTICS_ALL"
        stats = fetch(cursor, """
            SELECT id,last_starts,last_cr_buffer_gets,last_cu_buffer_gets,last_disk_reads,last_output_rows
            FROM SYS.V_$SQL_PLAN_STATISTICS_ALL
            WHERE sql_id=:sql_id AND child_number=:child AND child_address=HEXTORAW(:address)
              AND plan_hash_value=:plan_hash AND (id=0 OR :include_operations=1)
        """, include_operations=int(include_plan), **binds)
        root = [row[2:] for row in stats if row[0] == 0 and (row[1] or 0) > 0]
        if len(root) == 1:
            consistent, current, reads, rows = root[0]
            result.update(buffers=consistent + current if consistent is not None and current is not None else None,
                          reads=reads, actual_rows=rows)
        if include_plan:
            step = "V$SQL_PLAN"
            planned = fetch(cursor, """
                SELECT id,operation,options,object_owner,object_name,access_predicates,filter_predicates
                FROM SYS.V_$SQL_PLAN
                WHERE sql_id=:sql_id AND child_number=:child AND child_address=HEXTORAW(:address)
                  AND plan_hash_value=:plan_hash ORDER BY id
            """, **binds)
            if not planned:
                result["stats_issue"] = "cursor_plan_missing"
                result["stats_step"] = step
                return result, after
            starts = {row[0]: row[1] for row in stats}
            result["operations"] = [
                {"id": id_, "operation": operation, "options": options, "owner": owner, "object": name,
                 "access_predicates": access, "filter_predicates": predicate, "starts": starts.get(id_)}
                for id_, operation, options, owner, name, access, predicate in planned
            ]
            step = "DBMS_XPLAN.DISPLAY_CURSOR"
            lines = fetch(cursor, """
                SELECT plan_table_output FROM TABLE(SYS.DBMS_XPLAN.DISPLAY_CURSOR(
                    :sql_id,:child,'ALLSTATS LAST +ALIAS -PROJECTION'))
            """, sql_id=key.sql_id, child=key.child)
            plan = "\n".join(line or "" for line, in lines)
            if formatted_plan_matches(plan, key.sql_id, key.child, plan_hash):
                result["plan"] = plan
            else:
                result["stats_issue"] = ("permission_denied" if re.search(r"no (?:select|read) privilege", plan, re.I)
                                         else "display_cursor_unverified")
                result["stats_step"] = step
                return result, after
        if not root:
            result["stats_issue"] = "last_root_stats_unavailable"
            result["stats_step"] = "V$SQL_PLAN_STATISTICS_ALL"
    except oracledb.Error as exc:
        code = safe_code(exc)
        result.update(stats_issue="permission_denied" if code in {"ORA-00942", "ORA-01031"} else "oracle_error",
                      stats_step=step, stats_error=code)
    return result, after


def safe_code(exc) -> str:
    details = exc.args[0] if exc.args else None
    code = getattr(details, "full_code", None)
    return code if isinstance(code, str) and re.fullmatch(r"(?:ORA-\d{5}|DPY-\d{4})", code) else "Oracle 오류"


ERROR_DETAILS = {
    "ORA-06550": "PL/SQL 컴파일 오류",
    "PLS-00201": "PL/SQL 식별자를 해석할 수 없습니다",
    "PLS-00302": "패키지 구성 요소를 찾을 수 없습니다",
    "PLS-00306": "프로시저 인자 개수 또는 자료형이 일치하지 않습니다",
    "ORA-00942": "객체가 없거나 조회할 수 없습니다",
    "ORA-01031": "실행에 필요한 권한이 없습니다",
    "ORA-04043": "지정된 객체를 찾을 수 없습니다",
    "ORA-06508": "호출할 PL/SQL 프로그램을 찾을 수 없습니다",
    "ORA-06512": "PL/SQL 호출 스택",
    "ORA-12008": "Materialized View 갱신 중 하위 오류 발생",
}


def oracle_error_details(exc: oracledb.Error) -> list[dict]:
    error = exc.args[0] if exc.args else None
    raw = getattr(error, "message", "") or ""
    details = []
    for match in re.finditer(r"\b(?:ORA|PLS)-\d{5}\b", raw):
        code = match[0]
        item = {"code": code, "message": ERROR_DETAILS.get(code, "Oracle이 추가 오류를 반환했습니다")}
        tail = raw[match.end():].split("\n", 1)[0]
        if code == "ORA-06550":
            # Oracle localizes the labels preceding these two numeric coordinates.
            position = re.match(r"\D*(\d+)\s*,\s*\D*(\d+)", tail)
            if position:
                item.update(line=int(position[1]), column=int(position[2]))
        if code == "PLS-00201":
            identifier = re.search(r"'(SYS\.DBMS_(?:MVIEW|SNAPSHOT|STATS|XPLAN)(?:\.REFRESH)?)'", tail)
            if identifier:
                item["message"] += f" ({identifier[1]})"
        if item not in details:
            details.append(item)
    return details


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
        try:
            before, _ = cursor_snapshot(stats, statement)
        except oracledb.Error:
            before = None
        for number in range(repeats + 1):
            started = perf_counter()
            rows = query.execute(statement, binds).fetchall()
            elapsed = (perf_counter() - started) * 1000
            info, before = runtime_stats(stats, statement, before, include_plan=number in (0, repeats))
            if info["actual_rows"] is not None and info["actual_rows"] != len(rows):
                info["stats_issue"] = "output_rows_mismatch"
                for field in ("buffers", "reads", "actual_rows", "plan"):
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
    cursor.execute(owner_sql(sql))
    return (perf_counter() - started) * 1000


# DBMS_MVIEW is Oracle's public synonym. Use the actual SYS package explicitly.
REFRESH_CALL = "SYS.DBMS_SNAPSHOT.REFRESH('DBPROJECT_PERF.PERF_EVALUATION_AVG_MV', 'C', atomic_refresh=>TRUE);"
REFRESH_SQL = f"BEGIN {REFRESH_CALL} END;"


def check_refresh_call(cursor) -> None:
    with oracle_operation("MV", "갱신 호출 사전 컴파일"):
        cursor.execute(owner_sql(f"BEGIN IF FALSE THEN {REFRESH_CALL} END IF; END;"))


def refresh_probe(connection, base: str, materialized: str, binds: dict, reference: list[tuple], record: dict) -> None:
    with connection.cursor() as cursor:
        with oracle_operation("MV", "갱신 검증용 평점 조회"):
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
        with oracle_operation("MV", "검증용 평점 변경"):
            cursor.execute(owner_sql(update), **target, old_rating=original, new_rating=changed)
        if cursor.rowcount != 1:
            connection.rollback()
            raise ExperimentError("갱신 검증 항목이 변경되었습니다.")
        def restore() -> None:
            cursor.execute(owner_sql(update), **target, old_rating=changed, new_rating=original)
            if cursor.rowcount != 1:
                connection.rollback()
                raise ExperimentError("실험 항목 복구를 확인하세요. 비공개 보고서의 probe_recovery를 참고하세요.")
            connection.commit()

        run_failed = False
        try:
            with oracle_operation("MV", "변경 커밋 및 갱신 전 결과 조회"):
                connection.commit()
                updated = result_rows(cursor, base, binds)
                old_mv = result_rows(cursor, materialized, binds)
                record["saw_source_change"] = updated != reference and old_mv == reference
            with oracle_operation("MV", "변경 평점으로 전체 갱신"):
                record["refresh_ms"] = timed(cursor, REFRESH_SQL)
            with oracle_operation("MV", "갱신 결과 비교"):
                record["matches_after_refresh"] = equivalent(compare_rows(
                    updated, result_rows(cursor, materialized, binds),
                ))
        except BaseException:
            run_failed = True
            raise
        finally:
            try:
                with oracle_operation("MV", "원본 평점 복원"):
                    restore()
                with oracle_operation("MV", "원복 후 전체 갱신"):
                    record["restore_refresh_ms"] = timed(cursor, REFRESH_SQL)
                with oracle_operation("MV", "원복 결과 비교"):
                    record["restored"] = (
                        result_rows(cursor, base, binds) == reference
                        and result_rows(cursor, materialized, binds) == reference
                    )
                if record["restored"]:
                    del record["probe_recovery"]
            except ExperimentError as exc:
                record["restore_error"] = exc.diagnostic if isinstance(exc, OracleOperationError) else {"message": str(exc)}
                if not run_failed:
                    raise
