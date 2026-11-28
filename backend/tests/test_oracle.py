from types import SimpleNamespace
from unittest.mock import MagicMock

import oracledb
import pytest
from fastapi.testclient import TestClient

from app import oracle_diagnostics
from app.main import app


client = TestClient(app)


def driver_error(code: str) -> oracledb.DatabaseError:
    return oracledb.DatabaseError(
        SimpleNamespace(full_code=code, message="private-user fixture-password private-dsn")
    )


@pytest.fixture
def oracle_driver(monkeypatch):
    monkeypatch.setenv("ORACLE_USER", "private-user")
    monkeypatch.setenv("ORACLE_PASSWORD", "fixture-password")
    monkeypatch.setenv("ORACLE_DSN", "private-dsn")
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor
    connect = MagicMock(return_value=connection)
    monkeypatch.setattr(oracledb, "connect", connect)
    return SimpleNamespace(connect=connect, connection=connection, cursor=cursor)


def test_database_health_connects_in_thin_mode_and_closes_resources(oracle_driver):
    oracle_driver.cursor.fetchone.return_value = (1,)

    response = client.get("/api/health/database")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "oracle"}
    assert oracledb.is_thin_mode()
    oracle_driver.connect.assert_called_once_with(
        user="private-user", password="fixture-password", dsn="private-dsn", tcp_connect_timeout=5
    )
    oracle_driver.cursor.execute.assert_called_once_with("SELECT 1 FROM DUAL")
    oracle_driver.cursor.__exit__.assert_called_once()
    oracle_driver.connection.__exit__.assert_called_once()


def test_missing_settings_do_not_affect_service_health(monkeypatch, oracle_driver, caplog):
    monkeypatch.delenv("ORACLE_PASSWORD")

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health/database").status_code == 503
    assert "환경변수 미설정 (ORACLE_PASSWORD)" in caplog.text
    assert "fixture-password" not in caplog.text
    oracle_driver.connect.assert_not_called()


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        ("DPY-6005", "서버 또는 리스너에 접속할 수 없음"),
        ("DPY-6001", "PDB 서비스명이 등록되어 있지 않음"),
        ("ORA-01017", "계정 인증 실패"),
    ],
)
def test_connection_failure_keeps_driver_details_out_of_http_and_logs(
    oracle_driver, caplog, code, reason
):
    oracle_driver.connect.side_effect = driver_error(code)

    response = client.get("/api/health/database")

    assert response.status_code == 503
    assert response.json() == {"detail": "Oracle database is unavailable or not configured."}
    assert code in caplog.text
    assert reason in caplog.text
    assert code not in response.text
    for private in ("fixture-password", "private-user", "private-dsn"):
        assert private not in response.text
        assert private not in caplog.text


@pytest.mark.parametrize("step", ["execute", "fetchone"])
def test_query_failure_closes_both_resources(oracle_driver, caplog, step):
    getattr(oracle_driver.cursor, step).side_effect = driver_error("ORA-01031")

    response = client.get("/api/health/database")

    assert response.status_code == 503
    assert "ORA-01031" in caplog.text
    assert "fixture-password" not in caplog.text
    oracle_driver.cursor.__exit__.assert_called_once()
    oracle_driver.connection.__exit__.assert_called_once()


def seed_diagnostic_responses(cursor, *, user="DBPROJECT", omitted_table=None):
    cursor.fetchone.side_effect = [(user, user)] + [(7,)] * len(oracle_diagnostics.COUNT_TABLES)
    cursor.__iter__.return_value = [
        ("TABLE", name, "VALID") for name in oracle_diagnostics.EXPECTED_TABLES
        if name != omitted_table
    ] + [
        ("PACKAGE", "DBP_BR", "VALID"),
        ("PACKAGE BODY", "DBP_BR", "VALID"),
        *[("TRIGGER", name, "VALID") for name in oracle_diagnostics.EXPECTED_TRIGGERS],
    ]
    cursor.fetchall.return_value = [
        (name, "ENABLED") for name in oracle_diagnostics.EXPECTED_TRIGGERS
    ]


def test_cli_checks_objects_counts_and_permissions_with_select_only(oracle_driver, capsys):
    cursor = oracle_driver.cursor
    seed_diagnostic_responses(cursor)

    assert oracle_diagnostics.main([]) == 0
    report = capsys.readouterr().out

    assert "접속 사용자 DBPROJECT / 현재 스키마 DBPROJECT" in report
    assert "업무 테이블 27/27개 확인" in report
    assert "업무 트리거 22/22개 확인" in report
    assert "DBP_BR PACKAGE BODY — VALID" in report
    assert "DBP_TR_ASSIGN — VALID / ENABLED" in report
    for table in oracle_diagnostics.COUNT_TABLES:
        assert f"{table} — SELECT 가능, 7건" in report
    assert report.count("— SELECT 가능") == len(oracle_diagnostics.SELECT_TABLES)
    assert all(call.args[0].lstrip().startswith("SELECT ") for call in cursor.execute.call_args_list)
    oracle_driver.connection.commit.assert_not_called()
    cursor.__exit__.assert_called_once()
    oracle_driver.connection.__exit__.assert_called_once()


@pytest.mark.parametrize("visible", [True, False])
def test_cli_reports_select_failure_and_disabled_trigger(oracle_driver, capsys, visible):
    cursor = oracle_driver.cursor
    table = "평가유형가중치"
    seed_diagnostic_responses(cursor, user="APP_READER", omitted_table=None if visible else table)
    cursor.fetchall.return_value = [("DBP_TR_ASSIGN", "DISABLED")]

    def execute(statement, **kwargs):
        if f'"DBPROJECT"."{table}"' in statement:
            raise driver_error("ORA-00942")

    cursor.execute.side_effect = execute

    assert oracle_diagnostics.main(["--schema", "dbproject"]) == 2
    report = capsys.readouterr().out

    assert "검증 대상 DBPROJECT" in report
    assert "DBP_TR_ASSIGN — VALID / DISABLED" in report
    reason = "SELECT 권한 부족" if visible else "테이블이 없거나 SELECT 권한 부족"
    assert f"{table} — {reason} (ORA-00942)" in report
    assert "fixture-password" not in report
    assert cursor.execute.call_args_list[1].kwargs == {"owner": "DBPROJECT"}
    cursor.__exit__.assert_called_once()
    oracle_driver.connection.__exit__.assert_called_once()


def test_cli_rejects_invalid_schema_before_connecting(oracle_driver, capsys):
    with pytest.raises(SystemExit) as exc:
        oracle_diagnostics.main(["--schema", 'invalid" schema'])

    assert exc.value.code == 2
    assert "Oracle 일반 식별자" in capsys.readouterr().err
    oracle_driver.connect.assert_not_called()
