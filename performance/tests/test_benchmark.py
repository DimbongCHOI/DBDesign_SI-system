import os
import sqlite3
from contextlib import closing
from decimal import Decimal
from unittest.mock import MagicMock, Mock

import pytest

from performance import benchmark as cli, oracle
from performance.queries import (
    BASELINE_PATH, INDEX_NAME, MV_NAME, baseline_sql, compare_rows, equivalent, mv_sql, sql_file,
)

BINDS = {"round_id": 1001, "employee_id": None}


def test_projection_changes_only_the_evaluation_scores_cte():
    base = baseline_sql()
    assert base.replace("DBPROJECT_PERF.", "DBPROJECT_DEMO.") == BASELINE_PATH.read_text(encoding="utf-8")
    alternate = mv_sql(base)
    assert alternate.split("), type_scores AS (")[1] == base.split("), type_scores AS (")[1]
    assert alternate.split("), evaluation_scores AS (")[0] == base.split("), evaluation_scores AS (")[0]
    assert "DBPROJECT_PERF.PERF_EVALUATION_AVG_MV" in alternate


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


def test_runtime_collection_checks_sql_identity_and_does_not_double_count_plan_steps():
    statement = baseline_sql()
    cursor = MagicMock()
    cursor.fetchone.return_value = ("sql_id", 0)
    cursor.execute.return_value = cursor
    cursor.fetchall.side_effect = [
        [(statement, 123)], [(11, 3, 0, 4)],
        [("TABLE ACCESS", "FULL", "DBPROJECT_PERF", "프로젝트평가", None, "회차번호=:round_id")],
        [("SELECT STATEMENT",), ("TABLE ACCESS FULL",)],
    ]
    result = oracle.runtime_stats(cursor, statement, include_plan=True)
    assert result["buffers"] == 14 and result["reads"] == 0 and result["actual_rows"] == 4
    assert result["plan"] == "SELECT STATEMENT\nTABLE ACCESS FULL"
    assert result["operations"][0]["object"] == "프로젝트평가"

    cursor.fetchall.side_effect = [[("other select", 123)]]
    missing = oracle.runtime_stats(cursor, statement, include_plan=True)
    assert all(missing[field] is None for field in ("plan", "buffers", "reads", "actual_rows"))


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
    reads = Mock(return_value={"buffers": None, "reads": 0, "actual_rows": 1, "plan": "plan", "operations": []})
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


def test_abc_workflow_validates_runtime_plans_and_publishes_sanitized_json(monkeypatch):
    connection = MagicMock()
    environment = {
        "shape": {"evaluations": 1}, "oracle_version": "fixture", "round": {"id": 1001},
    }
    reference = [(1001, "E2025001", "가상", "PM")]

    def phase(object_name):
        return {"first": {"elapsed_ms": 10}, "median": {"elapsed_ms": 5, "buffers": 3, "reads": 0},
                "last_plan": "actual simulated plan", "stable": True, "rows": 1,
                "repeats": [{}] * 10,
                "last_operations": [{"owner": "DBPROJECT_PERF", "object": object_name}]}, reference

    monkeypatch.setattr(cli, "prepare", Mock(side_effect=[environment, environment]))
    monkeypatch.setattr(cli, "index_inventory", Mock(return_value=[]))
    monkeypatch.setattr(cli, "measure", Mock(side_effect=[
        phase("프로젝트평가"), phase(INDEX_NAME), phase(MV_NAME),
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
    public = cli.public_payload([report])
    assert [stage["name"] for stage in public["runs"][0]["stages"]] == ["baseline", "index", "mv"]
    assert "binds" not in public["runs"][0] and "last_plan" not in str(public)
    report["comparisons"]["mv"]["same_order"] = False
    with pytest.raises(oracle.ExperimentError, match="결과 동일성"):
        cli.public_payload([report])


@pytest.mark.skipif(os.getenv("RUN_ORACLE_PERF_TESTS") != "1", reason="실험 DB 조회 검증은 명시적으로 활성화")
def test_isolated_oracle_baseline_returns_four_rows_per_employee():
    round_id = int(os.getenv("PERF_TEST_ROUND_ID", "1"))
    with oracle.connect_perf() as connection:
        environment = oracle.prepare(connection, round_id, need_clean=False)
        with connection.cursor() as cursor:
            rows = oracle.result_rows(cursor, baseline_sql(), {"round_id": round_id, "employee_id": None})
        assert rows and len(rows) == 4 * environment["shape"]["employees"]
        assert equivalent(compare_rows(rows, rows))
