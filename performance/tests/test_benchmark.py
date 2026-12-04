import os
import sqlite3
from contextlib import closing
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from performance import benchmark as cli, oracle
from performance.index_rewrite import employee_variants
from performance.queries import (
    BASELINE_PATH, INDEX_NAME, LARGE_OWNER, MV_NAME, PERF_OWNER, REWRITE_OWNER,
    baseline_sql, compare_rows, equivalent, experiment_scope, mv_sql, sql_file, tagged_sql,
)

BINDS = {"round_id": 1001, "employee_id": None}


def test_employee_rewrite_only_changes_roster_filter_and_evaluation_input():
    with experiment_scope(REWRITE_OWNER):
        base = baseline_sql()
        variants = employee_variants(base)
    original_tail = base.split("), type_scores AS (", 1)[1]
    assert variants["original"] == base
    assert variants["or_only"] == base.replace(":employee_id IS NULL OR ", "")
    optimized = variants["optimized"]
    assert optimized.split("), type_scores AS (", 1)[1] == original_tail
    assert f"FROM {REWRITE_OWNER}.프로젝트평가 p" in optimized
    assert "p.회차번호 = :round_id" in optimized and "p.피평가자직원번호 = :employee_id" in optimized


def test_large_session_retargets_sql_and_never_falls_back_to_medium_credentials(monkeypatch):
    monkeypatch.setattr(oracle, "load_dotenv", Mock())
    monkeypatch.setattr(oracle.oracledb, "enable_thin_mode", Mock())
    connect = Mock()
    monkeypatch.setattr(oracle.oracledb, "connect", connect)
    for key, value in {"USER": PERF_OWNER, "PASSWORD": "medium-fixture", "DSN": "medium-fixture"}.items():
        monkeypatch.setenv(f"PERF_ORACLE_{key}", value)
        monkeypatch.delenv(f"PERF_LARGE_ORACLE_{key}", raising=False)
    with pytest.raises(oracle.ExperimentError), oracle.connect_perf(LARGE_OWNER):
        pytest.fail("A large session was opened with medium credentials")
    connect.assert_not_called()

    for key, value in {"USER": LARGE_OWNER, "PASSWORD": "large-fixture", "DSN": "large-fixture"}.items():
        monkeypatch.setenv(f"PERF_LARGE_ORACLE_{key}", value)
    conn = MagicMock()
    connect.return_value = conn
    cursor = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (LARGE_OWNER, LARGE_OWNER, None)
    with oracle.connect_perf(LARGE_OWNER):
        statements = (
            baseline_sql(), mv_sql(baseline_sql()), sql_file("index_candidate.sql"),
            sql_file("create_evaluation_mv.sql"), oracle.owner_sql(oracle.REFRESH_SQL),
        )
        assert all(f"{LARGE_OWNER}." in sql and f"{PERF_OWNER}." not in sql for sql in statements)
        snapshot_cursor = MagicMock()
        oracle.cursor_snapshot(snapshot_cursor, statements[0])
        assert snapshot_cursor.execute.call_args.args[1]["owner"] == LARGE_OWNER
    connect.assert_called_once_with(user=LARGE_OWNER, password="large-fixture", dsn="large-fixture", tcp_connect_timeout=5)
    assert f"{PERF_OWNER}." in baseline_sql()


def test_projection_changes_only_the_evaluation_scores_cte():
    base = baseline_sql()
    assert base.replace("DBPROJECT_PERF.", "DBPROJECT_DEMO.") == BASELINE_PATH.read_text(encoding="utf-8")
    alternate = mv_sql(base)
    assert alternate.split("), type_scores AS (")[1] == base.split("), type_scores AS (")[1]
    assert alternate.split("), evaluation_scores AS (")[0] == base.split("), evaluation_scores AS (")[0]
    assert "DBPROJECT_PERF.PERF_EVALUATION_AVG_MV" in alternate


def test_tag_padding_preserves_sql_and_aligns_oracle_utf8_text_boundary():
    prefix = "/* phase4-fixture */\n"
    source = "a" * (999 - len(prefix)) + "점수"
    with pytest.raises(UnicodeDecodeError):
        (prefix + source).encode()[:1000].decode()
    tagged = tagged_sql(source, "fixture")
    tagged.encode()[:1000].decode()
    assert tagged.split("\n", 1)[1] == source


def test_exact_comparison_distinguishes_order_row_count_and_nulls():
    pm = (1, "E2025001", "가상", "PM", Decimal("3.333333333333333333333333333333333334"))
    own = (1, "E2025001", "가상", "자기", None)
    reordered = compare_rows([pm, own], [own, pm])
    assert reordered["same_multiset"] and not reordered["same_order"]
    assert not equivalent(compare_rows([pm, own], [pm, own, own]))
    assert not equivalent(compare_rows([pm, own], [pm, own[:-1] + (Decimal(0),)]))
    assert not equivalent(compare_rows([pm, pm], [pm, pm]))
    assert equivalent(compare_rows([pm, own], [pm, own]))


def test_index_and_materialized_queries_match_synthetic_edge_cases_and_refresh():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            ATTACH ':memory:' AS DBPROJECT_PERF;
            CREATE TABLE dual (d);
            INSERT INTO dual VALUES (1);
            CREATE TABLE DBPROJECT_PERF.직원 (직원번호 TEXT PRIMARY KEY, 직원명 TEXT);
            INSERT INTO DBPROJECT_PERF.직원 VALUES ('E2025001','가상1'),('E2025002','가상2'),
                ('E2025003','가상3'),('E2025004','가상4'),('E2025005','가상5');
            CREATE TABLE DBPROJECT_PERF.평가회차 (회차번호 INTEGER PRIMARY KEY);
            INSERT INTO DBPROJECT_PERF.평가회차 VALUES (1001),(1002);
            CREATE TABLE DBPROJECT_PERF.프로젝트평가
                (평가번호 INTEGER PRIMARY KEY,회차번호 INTEGER,피평가자직원번호 TEXT,평가유형 TEXT);
            INSERT INTO DBPROJECT_PERF.프로젝트평가 VALUES
                (1,1001,'E2025001','PM'),(2,1001,'E2025001','PM'),(3,1001,'E2025001','동료'),
                (4,1001,'E2025002','자기'),(5,1001,'E2025003','고객'),(6,1001,'E2025004','동료'),
                (7,1002,'E2025001','자기');
            CREATE TABLE DBPROJECT_PERF.평가항목결과
                (평가번호 INTEGER,평가항목번호 INTEGER,평점 INTEGER,PRIMARY KEY (평가번호,평가항목번호));
            INSERT INTO DBPROJECT_PERF.평가항목결과 VALUES (1,1,5),(1,2,4),(2,1,4),
                (3,1,3),(4,1,3),(5,1,2),(7,1,5);
            CREATE TABLE DBPROJECT_PERF.평가유형가중치
                (회차번호 INTEGER,평가유형 TEXT,가중치 INTEGER,PRIMARY KEY (회차번호,평가유형));
            INSERT INTO DBPROJECT_PERF.평가유형가중치 VALUES
                (1001,'PM',65),(1001,'고객',0),(1001,'동료',25),(1001,'자기',10);
        """)
        base = baseline_sql()
        read = lambda statement: db.execute(statement, BINDS).fetchall()
        a = read(base)
        assert len(a) == 20
        assert {row[-1] for row in a} == {"scored", "self_only", "zero_weight", "no_items", "no_evaluation"}
        db.execute("CREATE INDEX DBPROJECT_PERF.PERF_EVAL_ROUND_EMP_IX ON 프로젝트평가 (회차번호, 피평가자직원번호)")
        assert equivalent(compare_rows(a, read(base)))
        definition = sql_file("create_evaluation_mv.sql").split("\nAS\n", 1)[1]
        db.execute("CREATE TABLE DBPROJECT_PERF.PERF_EVALUATION_AVG_MV AS " + definition)
        materialized = mv_sql(base)
        assert equivalent(compare_rows(a, read(materialized)))

        # The SQLite fixture models stored rows; Oracle refresh remains a separate integration step.
        db.execute("UPDATE DBPROJECT_PERF.평가항목결과 SET 평점=3 WHERE 평가번호=2")
        modified = read(base)
        assert modified != a and read(materialized) == a
        db.execute("DELETE FROM DBPROJECT_PERF.PERF_EVALUATION_AVG_MV")
        db.execute("INSERT INTO DBPROJECT_PERF.PERF_EVALUATION_AVG_MV " + definition)
        assert equivalent(compare_rows(modified, read(materialized)))


@pytest.mark.parametrize("identity", [
    ("DBPROJECT", "DBPROJECT", None), ("DBPROJECT_DEMO", "DBPROJECT_DEMO", None),
    ("DBPROJECT_PERF", "DBPROJECT", None), ("DBPROJECT_PERF", "DBPROJECT_PERF", "PROXY"),
])
def test_guard_stops_other_schemas_before_any_experiment_operation(monkeypatch, identity):
    monkeypatch.setattr(oracle, "load_dotenv", Mock())
    for key, value in {"USER": "DBPROJECT_PERF", "PASSWORD": "local-fixture", "DSN": "fixture"}.items():
        monkeypatch.setenv(f"PERF_ORACLE_{key}", value)
    conn = MagicMock()
    conn.__enter__.return_value = conn
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = identity
    monkeypatch.setattr(oracle.oracledb, "enable_thin_mode", Mock())
    monkeypatch.setattr(oracle.oracledb, "connect", Mock(return_value=conn))
    with pytest.raises(oracle.ExperimentError, match="실제 비프록시"):
        with oracle.connect_perf():
            pytest.fail("A mismatched schema was exposed")
    cursor.execute.assert_called_once_with(oracle.IDENTITY_SQL)
    conn.commit.assert_not_called()


def test_missing_perf_credentials_never_use_demo_credentials(monkeypatch):
    monkeypatch.setattr(oracle, "load_dotenv", Mock())
    connect = Mock()
    monkeypatch.setattr(oracle.oracledb, "connect", connect)
    for key in ("USER", "PASSWORD", "DSN"):
        monkeypatch.delenv(f"PERF_ORACLE_{key}", raising=False)
        monkeypatch.setenv(f"DEMO_ORACLE_{key}", "fixture")
    with pytest.raises(oracle.ExperimentError):
        with oracle.connect_perf():
            pytest.fail("Connected without performance configuration")
    connect.assert_not_called()


SQL_ID = "abcde12345678"
TAGGED = "/* phase4-test */\n" + baseline_sql()
PLAN_LINES = [(f"SQL_ID  {SQL_ID}, child number 2",), ("Plan hash value: 123",), ("TABLE ACCESS FULL",)]


def runtime_cursor(previous, *responses):
    cursor = MagicMock()
    cursor.fetchone.return_value = previous
    cursor.execute.return_value = cursor
    cursor.fetchall.side_effect = responses
    return cursor


def cached_cursor(*, child=2, address="AA", text=TAGGED, executions=1, full_fetches=1, loads=1):
    return (SQL_ID, child, address, "fixture time", loads, text, 123, executions, full_fetches)


def test_runtime_collection_checks_sql_identity_and_does_not_double_count_plan_steps():
    cursor = runtime_cursor(
        (SQL_ID, 2), [cached_cursor()], [(0, 1, 11, 3, 0, 4), (1, 1, 99, 3, 1, 4)],
        [(1, "TABLE ACCESS", "FULL", "DBPROJECT_PERF", "프로젝트평가", None, "회차번호=:round_id")],
        PLAN_LINES,
    )
    result, _ = oracle.runtime_stats(cursor, TAGGED, {}, include_plan=True)
    assert result["buffers"] == 14 and result["reads"] == 0 and result["actual_rows"] == 4
    assert result["plan"] == "\n".join(line for line, in PLAN_LINES)
    assert result["operations"][0]["object"] == "프로젝트평가"
    assert result["operations"][0]["starts"] == 1
    assert (result["sql_id"], result["child"], result["plan_hash"]) == (SQL_ID, 2, 123)
    assert result["cursor_source"] == "session_previous"
    call = cursor.execute.call_args_list[2]
    assert call.args[1]["address"] == "AA"
    assert call.args[1]["plan_hash"] == 123


@pytest.mark.parametrize("previous", [None, (SQL_ID, 0), ("other12345678", 0)])
def test_execution_delta_identifies_the_child_when_previous_sql_is_missing_or_stale(previous):
    before = {
        oracle.CursorKey(SQL_ID, 0, "AB"): oracle.CursorSample(123, 10, 10, ("fixture time", 1)),
        oracle.CursorKey(SQL_ID, 2, "AA"): oracle.CursorSample(123, 4, 4, ("fixture time", 1)),
    }
    cursor = runtime_cursor(
        previous, [cached_cursor(child=0, address="AB", executions=10, full_fetches=10),
                   cached_cursor(executions=5, full_fetches=5)],
        [(0, 1, 11, 3, 0, 4)],
    )
    result, _ = oracle.runtime_stats(cursor, TAGGED, before, include_plan=False)
    assert (result["sql_id"], result["child"], result["cursor_source"]) == (SQL_ID, 2, "tagged_full_fetch")


@pytest.mark.parametrize("count", [1, 11])
def test_reloaded_child_can_be_identified_with_reset_or_cumulative_counters(count):
    before = {oracle.CursorKey(SQL_ID, 2, "AA"): oracle.CursorSample(123, 10, 10, ("fixture time", 1))}
    cursor = runtime_cursor(
        (SQL_ID, 2), [cached_cursor(loads=2, executions=count, full_fetches=count)], [(0, 1, 2, 0, 0, 4)],
    )
    result, _ = oracle.runtime_stats(cursor, TAGGED, before, include_plan=False)
    assert result["cursor_source"] == "session_previous"
    assert result["child"] == 2


@pytest.mark.parametrize(("candidates", "issue"), [
    ([], "cursor_not_in_v_sql"),
    ([cached_cursor(text=TAGGED + " WHERE 1=0")], "sql_text_mismatch"),
    ([cached_cursor(executions=1, full_fetches=0)], "cursor_execution_unconfirmed"),
    ([cached_cursor(), cached_cursor(child=1, address="AB")], "cursor_execution_ambiguous"),
])
def test_runtime_collection_rejects_unverifiable_cursor(candidates, issue):
    cursor = runtime_cursor(None, candidates)
    result, _ = oracle.runtime_stats(cursor, TAGGED, {}, include_plan=True)
    assert result["stats_issue"] == issue
    assert all(result[field] is None for field in ("sql_id", "child", "plan", "buffers", "reads"))


@pytest.mark.parametrize(("operations", "display", "issue"), [
    ([], None, "cursor_plan_missing"),
    ([(0, "SELECT STATEMENT", None, None, None, None, None)], [], "display_cursor_unverified"),
    ([(0, "SELECT STATEMENT", None, None, None, None, None)], [("User has no SELECT privilege on V$SQL",)], "permission_denied"),
    ([(0, "SELECT STATEMENT", None, None, None, None, None)], [(f"SQL_ID  {SQL_ID}, child number 0",), ("Plan hash value: 123",)], "display_cursor_unverified"),
    ([(0, "SELECT STATEMENT", None, None, None, None, None)], [(f"SQL_ID  {SQL_ID}, child number 2",), ("Plan hash value: 456",)], "display_cursor_unverified"),
])
def test_runtime_collection_rejects_missing_plan_or_wrong_display(operations, display, issue):
    cursor = runtime_cursor((SQL_ID, 2), [cached_cursor()], [(0, 1, None, None, None, 4)], operations, display)
    result, _ = oracle.runtime_stats(cursor, TAGGED, {}, include_plan=True)
    assert result["stats_issue"] == issue and result["plan"] is None
    assert result["sql_id"] == SQL_ID and result["buffers"] is None and result["reads"] is None


def test_runtime_collection_names_view_when_oracle_denies_access():
    cursor = runtime_cursor((SQL_ID, 2), oracle.oracledb.DatabaseError(SimpleNamespace(full_code="ORA-00942")))
    result, _ = oracle.runtime_stats(cursor, TAGGED, {}, include_plan=True)
    assert (result["stats_issue"], result["stats_step"], result["stats_error"]) == ("permission_denied", "V$SQL", "ORA-00942")


@pytest.mark.parametrize(("object_name", "operation", "owner", "starts", "valid"), [
    ("프로젝트평가", "TABLE ACCESS", "DBPROJECT_PERF", 1, True),
    ("EXISTING_EVAL_IX", "INDEX", "DBPROJECT_PERF", 1, True),
    ("OTHER_IX", "INDEX", "DBPROJECT_PERF", 1, False),
    ("프로젝트평가", "TABLE ACCESS", "DBPROJECT", 1, False),
    ("프로젝트평가", "TABLE ACCESS", "DBPROJECT_PERF", 0, False),
    ("프로젝트평가", "TABLE ACCESS", "DBPROJECT_PERF", None, False),
    ("프로젝트평가", "VIEW", "DBPROJECT_PERF", 1, False),
])
def test_baseline_recognizes_executed_table_or_matching_index_only(object_name, operation, owner, starts, valid):
    stage = {"last_operations": [{"object": object_name, "operation": operation, "owner": owner, "starts": starts}]}
    indexes = [{"name": "EXISTING_EVAL_IX", "table": "프로젝트평가"}, {"name": "OTHER_IX", "table": "직원"}]
    assert bool(cli.access_steps(stage, "프로젝트평가", indexes)) is valid


@pytest.mark.parametrize("issue", ["permission_denied", "unrelated_object"])
def test_apply_stops_before_ddl_on_an_unverified_baseline(monkeypatch, issue):
    connection = MagicMock()
    last = {"sql_id": SQL_ID, "child": 2, "plan_hash": 123}
    plan = "\n".join(line for line, in PLAN_LINES)
    if issue == "permission_denied":
        last.update(stats_issue=issue, stats_step="V$SESSION", stats_error="ORA-00942")
        plan = None
    stage = {"last_plan": plan, "repeats": [last],
             "last_operations": [{"owner": "DBPROJECT_PERF", "object": "직원",
                                  "operation": "TABLE ACCESS", "starts": 1}]}
    monkeypatch.setattr(cli, "prepare", Mock(return_value={"round": {"confirmed": False}}))
    monkeypatch.setattr(cli, "index_inventory", Mock(return_value=[]))
    monkeypatch.setattr(cli, "measure", Mock(return_value=(stage, [])))
    ddl = Mock()
    monkeypatch.setattr(cli, "timed", ddl)
    report = {"verified": False, "stages": {}, "comparisons": {}, "maintenance": {}}
    error = "ORA-00942" if issue == "permission_denied" else "프로젝트평가"
    with pytest.raises(oracle.ExperimentError, match=error):
        cli.benchmark(connection, BINDS, 10, True, report)
    ddl.assert_not_called()
    assert report["verified"] is False and set(report["stages"]) == {"baseline"}


def test_repeat_measurement_excludes_first_and_preserves_unavailable_statistics(monkeypatch):
    connection = MagicMock()
    query = MagicMock()
    query.execute.return_value = query
    query.fetchall.return_value = [(1, "E2025001", "가상", "PM")]
    stats = MagicMock()
    query.__enter__.return_value = query
    stats.__enter__.return_value = stats
    connection.cursor.side_effect = [query, stats]
    times = [(0, .1)] + [(i, i + .001 * i) for i in range(1, 11)]
    ticks = iter(value for pair in times for value in pair)
    monkeypatch.setattr(oracle, "perf_counter", lambda: next(ticks))
    monkeypatch.setattr(oracle, "cursor_snapshot", Mock(return_value=({}, False)))
    reads = Mock(return_value=({"buffers": None, "reads": 0, "actual_rows": 1, "plan": "plan", "operations": []}, {}))
    monkeypatch.setattr(oracle, "runtime_stats", reads)
    sample, rows = oracle.measure(connection, "SELECT mock", BINDS, 10)
    assert sample["first"]["elapsed_ms"] == pytest.approx(100)
    assert sample["median"]["elapsed_ms"] == pytest.approx(5.5)
    assert sample["median"]["buffers"] is None and sample["median"]["reads"] == 0
    assert sample["samples_with_metrics"]["buffers"] == 0
    assert len(sample["repeats"]) == 10 and sample["stable"] and len(rows) == 1
    assert [index for index, call in enumerate(reads.call_args_list) if call.kwargs["include_plan"]] == [0, 10]


def test_refresh_probe_commits_change_and_restore_and_verifies_both_rowsets(monkeypatch):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.rowcount = 1
    before = [(1, "E2025001", "가상", "PM", Decimal(4))]
    after = [(1, "E2025001", "가상", "PM", Decimal(3))]
    monkeypatch.setattr(oracle, "fetch", Mock(return_value=[(12, 1, 4)]))
    monkeypatch.setattr(oracle, "result_rows", Mock(side_effect=[after, before, after, before, before]))
    refresh = Mock(side_effect=[7, 8])
    monkeypatch.setattr(oracle, "timed", refresh)
    result = {}
    oracle.refresh_probe(connection, "mock baseline", "mock mv", BINDS, before, result)
    assert all(result[key] for key in cli.REFRESH_CHECKS)
    assert result["refresh_ms"] == 7 and result["restore_refresh_ms"] == 8
    assert "probe_recovery" not in result and connection.commit.call_count == 2 and refresh.call_count == 2
    assert [item.kwargs["new_rating"] for item in cursor.execute.call_args_list] == [3, 4]


def test_refresh_preflight_compiles_the_actual_package_without_invoking_it():
    cursor = Mock()
    oracle.check_refresh_call(cursor)
    cursor.execute.assert_called_once_with(f"BEGIN IF FALSE THEN {oracle.REFRESH_CALL} END IF; END;")
    assert oracle.REFRESH_SQL == f"BEGIN {oracle.REFRESH_CALL} END;"
    assert oracle.REFRESH_CALL.startswith("SYS.DBMS_SNAPSHOT.REFRESH(")


@pytest.mark.parametrize("location", ["line 1, column 21", "줄 1, 열21"])
def test_oracle_operation_error_keeps_safe_location_and_suberrors(location):
    secret = "employee=real-name password=secret-value user@private-host:1521 token=private-token"
    message = (
        f"ORA-06550: {location}:\nPLS-00201: 'SYS.DBMS_MVIEW' must be declared ({secret})\n"
        f"ORA-01031: insufficient privileges ({secret})"
    )
    error = oracle.oracledb.DatabaseError(SimpleNamespace(full_code="ORA-06550", message=message))
    with pytest.raises(oracle.OracleOperationError) as exc:
        with oracle.oracle_operation("MV", "갱신 사전 점검"):
            raise error
    assert exc.value.__suppress_context__
    diagnostic = exc.value.diagnostic
    assert diagnostic["stage"] == "MV" and diagnostic["operation"] == "갱신 사전 점검"
    assert diagnostic["details"][0]["line"] == 1 and diagnostic["details"][0]["column"] == 21
    assert "SYS.DBMS_MVIEW" in str(exc.value) and "PLS-00201" in str(exc.value)
    assert [item["code"] for item in diagnostic["details"]] == ["ORA-06550", "PLS-00201", "ORA-01031"]
    serialized = str(exc.value) + str(diagnostic)
    assert all(value not in serialized for value in ("real-name", "secret-value", "private-host", "private-token"))


def test_refresh_probe_retains_first_error_and_separately_records_failed_mv_restoration(monkeypatch):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.rowcount = 1
    before = [(1, "E2025001", "가상", "PM", Decimal(4))]
    after = [(1, "E2025001", "가상", "PM", Decimal(3))]
    monkeypatch.setattr(oracle, "fetch", Mock(return_value=[(12, 1, 4)]))
    monkeypatch.setattr(oracle, "result_rows", Mock(side_effect=[after, before]))
    first = SimpleNamespace(full_code="ORA-06550", message="ORA-06550: line 1, column 21:\nPLS-00201: missing")
    second = SimpleNamespace(full_code="ORA-12008", message="ORA-12008: refresh failure")
    refresh = Mock(side_effect=[oracle.oracledb.DatabaseError(first), oracle.oracledb.DatabaseError(second)])
    monkeypatch.setattr(oracle, "timed", refresh)
    record = {}
    with pytest.raises(oracle.OracleOperationError, match="변경 평점으로 전체 갱신") as exc:
        oracle.refresh_probe(connection, "mock baseline", "mock mv", BINDS, before, record)
    assert exc.value.diagnostic["code"] == "ORA-06550"
    assert record["restore_error"]["code"] == "ORA-12008"
    assert record["restore_error"]["operation"] == "원복 후 전체 갱신"
    assert record["probe_recovery"]["original"] == 4 and connection.commit.call_count == 2
    assert not record.get("restored")


def test_apply_checks_refresh_package_before_measuring_or_creating_objects(monkeypatch):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.execute.side_effect = [
        None, None, oracle.oracledb.DatabaseError(SimpleNamespace(
            full_code="ORA-06550", message="ORA-06550: line 1, column 21:\nPLS-00201: missing",
        )),
    ]
    monkeypatch.setattr(cli, "prepare", Mock(return_value={"round": {"confirmed": False}}))
    monkeypatch.setattr(cli, "index_inventory", Mock(return_value=[]))
    measure = Mock()
    ddl = Mock()
    monkeypatch.setattr(cli, "measure", measure)
    monkeypatch.setattr(cli, "timed", ddl)
    report = {"verified": False, "stages": {}, "comparisons": {}, "maintenance": {}}
    with pytest.raises(oracle.OracleOperationError, match="갱신 호출 사전 컴파일"):
        cli.benchmark(connection, BINDS, 10, True, report)
    measure.assert_not_called()
    ddl.assert_not_called()


def test_abc_workflow_validates_runtime_plans_and_publishes_sanitized_json(monkeypatch):
    connection = MagicMock()
    environment = {
        "shape": {"evaluations": 1}, "oracle_version": "fixture", "round": {"id": 1001},
    }
    reference = [(1001, "E2025001", "가상", "PM")]

    def phase(object_name, operation):
        return {"first": {"elapsed_ms": 10}, "median": {"elapsed_ms": 5, "buffers": 3, "reads": 0},
                "last_plan": "\n".join(line for line, in PLAN_LINES), "stable": True, "rows": 1,
                "repeats": [{"sql_id": SQL_ID, "child": 2, "plan_hash": 123}] * 10,
                "last_operations": [{"owner": "DBPROJECT_PERF", "object": object_name,
                                     "operation": operation, "starts": 1}]}, reference

    monkeypatch.setattr(cli, "prepare", Mock(side_effect=[environment, environment]))
    monkeypatch.setattr(cli, "index_inventory", Mock(return_value=[]))
    monkeypatch.setattr(cli, "measure", Mock(side_effect=[
        phase("프로젝트평가", "TABLE ACCESS"), phase(INDEX_NAME, "INDEX"), phase(MV_NAME, "MAT_VIEW ACCESS"),
    ]))
    monkeypatch.setattr(cli, "fetch", Mock(side_effect=[[(1,)], [(16384,)]]))
    monkeypatch.setattr(cli, "timed", Mock(return_value=7))

    def refresh(connection, base, mv, binds, reference, maintenance):
        maintenance.update({key: True for key in cli.REFRESH_CHECKS}, refresh_ms=12)

    monkeypatch.setattr(cli, "refresh_probe", refresh)
    report = {
        "schema_version": 1, "schema": "DBPROJECT_PERF", "verified": False,
        "created_at": "2000-01-01", "binds": BINDS, "stages": {}, "comparisons": {}, "maintenance": {},
    }
    cli.benchmark(connection, BINDS, 10, True, report)
    assert report["verified"] and report["index_candidate"]["used"] and report["mv_used"]
    assert cli.measure.call_args_list[0].args[1] == cli.measure.call_args_list[1].args[1]
    assert cli.measure.call_args_list[0].args[2] == cli.measure.call_args_list[1].args[2]
    public = cli.public_payload([report])
    assert [stage["name"] for stage in public["runs"][0]["stages"]] == ["baseline", "index", "mv"]
    assert "binds" not in public["runs"][0] and "last_plan" not in str(public)
    correct_plan = report["stages"]["mv"]["last_plan"]
    report["stages"]["mv"]["last_plan"] = correct_plan.replace("child number 2", "child number 3")
    with pytest.raises(oracle.ExperimentError, match="반복 실행"):
        cli.public_payload([report])
    report["stages"]["mv"]["last_plan"] = correct_plan
    report["stages"]["mv"]["last_operations"][0]["starts"] = 0
    with pytest.raises(oracle.ExperimentError, match="실제 객체 접근"):
        cli.public_payload([report])
    report["stages"]["mv"]["last_operations"][0]["starts"] = 1
    report["comparisons"]["mv"]["same_order"] = False
    with pytest.raises(oracle.ExperimentError, match="결과 동일성"):
        cli.public_payload([report])


@pytest.mark.skipif(os.getenv("RUN_ORACLE_PERF_TESTS") != "1", reason="실험 DB 조회 검증은 명시적으로 활성화")
def test_isolated_oracle_baseline_returns_four_rows_per_employee():
    round_id = int(os.getenv("PERF_TEST_ROUND_ID", "1"))
    owner = os.getenv("PERF_TEST_SCHEMA", PERF_OWNER)
    with oracle.connect_perf(owner) as connection:
        environment = oracle.prepare(connection, round_id, need_clean=False)
        with connection.cursor() as cursor:
            oracle.check_refresh_call(cursor)
            rows = oracle.result_rows(cursor, baseline_sql(), {"round_id": round_id, "employee_id": None})
        assert rows and len(rows) == 4 * environment["shape"]["employees"]
        assert all(len(row) == 15 for row in rows)
        assert equivalent(compare_rows(rows, rows))
