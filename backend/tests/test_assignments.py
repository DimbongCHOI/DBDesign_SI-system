"""Unit/API regression checks for read-only historical assignments."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.assignments.repository import ASSIGNMENT_SQL
from app.main import app
from app.staffing import session

client = TestClient(app)
PATH = "/api/assignments"
MANAGER = {"Authorization": "Bearer " + "m" * 40}
PM = {"Authorization": "Bearer " + "p" * 40}
COLUMNS = ("assignment_id", "project_id", "project_name", "employee_id",
           "employee_name", "job_name", "rate", "start_date", "end_date")


@pytest.fixture
def demo(monkeypatch):
    for key, val in {
        "DEMO_PM_EMPLOYEE_ID": "E2025001",
        "DEMO_MANAGER_EMPLOYEE_ID": "E2025081",
        "DEMO_PM_TOKEN": "p" * 40,
        "DEMO_MANAGER_TOKEN": "m" * 40,
        "DEMO_ALLOW_WRITES": "false",
    }.items():
        monkeypatch.setenv(key, val)
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.fetchone.side_effect = [session.DEMO_IDENTITY, (1,)]
    cursor.description = [SimpleNamespace(name=c.upper()) for c in COLUMNS]
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor
    connect = Mock(return_value=connection)
    monkeypatch.setattr(session, "get_connection", connect)
    return SimpleNamespace(cursor=cursor, connection=connection, connect=connect)


def test_missing_or_pm_token_cannot_read_history(demo):
    assert client.get(PATH + "?reference_date=2026-09-16").status_code == 401
    assert client.get(PATH + "?reference_date=2026-09-16", headers=PM).status_code == 403
    demo.connect.assert_not_called()


def test_manager_uses_bind_select_and_inclusive_date_window(demo):
    demo.cursor.fetchall.return_value = [
        (100, "P2026021", "민원 처리 자동분류", "E2022031", "김서현", "분석자", 20,
         datetime(2026, 9, 16, 8, 10), datetime(2026, 9, 16)),
    ]
    result = client.get(PATH + "?reference_date=2026-09-16&project_name=%EB%AF%BC%EC%9B%90", headers=MANAGER)
    assert result.status_code == 200
    assert result.headers["Cache-Control"] == "no-store"
    data = result.json()
    assert data["reference_date"] == "2026-09-16"
    assert data["project_name"] == "민원"
    assert data["count"] == len(data["rows"]) == 1
    assert data["rows"][0]["project_id"] == "P2026021"
    assert data["rows"][0]["end_date"].startswith("2026-09-16")
    assert demo.cursor.execute.call_args.args[0] == ASSIGNMENT_SQL
    args = demo.cursor.execute.call_args.kwargs
    assert args["reference_date"] == datetime(2026, 9, 16)
    assert args["project_name"] == "민원"
    assert "TRUNC(:reference_date) + 1" in ASSIGNMENT_SQL
    assert "a.투입종료일 IS NULL" in ASSIGNMENT_SQL
    assert "INSTR(LOWER(p.프로젝트명), LOWER(:project_name))" in ASSIGNMENT_SQL
    demo.connection.commit.assert_not_called()
    demo.connection.__exit__.assert_called_once()


def test_empty_result_and_whitespace_filter(demo):
    demo.cursor.fetchall.return_value = []
    response = client.get(PATH + "?reference_date=2026-09-16&project_name=%20%20", headers=MANAGER)
    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert response.json()["count"] == 0
    assert demo.cursor.execute.call_args.kwargs["project_name"] is None


@pytest.mark.parametrize("query", [
    "", "?reference_date=oops", "?reference_date=2026-02-30",
    "?reference_date=2026-09-16&project_name=" + "a" * 201,
])
def test_bad_query_is_422_without_database_access(demo, query):
    assert client.get(PATH + query, headers=MANAGER).status_code == 422
    demo.connect.assert_not_called()


def test_manager_must_still_be_active(demo):
    demo.cursor.fetchone.side_effect = [session.DEMO_IDENTITY, None]
    result = client.get(PATH + "?reference_date=2026-09-16", headers=MANAGER)
    assert result.status_code == 403
    assert not demo.cursor.fetchall.called


def test_rejects_connection_to_original_dbproject(demo):
    demo.cursor.fetchone.side_effect = [("DBPROJECT", "DBPROJECT", None)]
    result = client.get(PATH + "?reference_date=2026-09-16", headers=MANAGER)
    assert result.status_code == 503
    assert demo.cursor.execute.call_args.args[0] == session.IDENTITY_SQL
    demo.connection.commit.assert_not_called()


def test_sql_does_not_expose_sensitive_columns_or_use_unbound_user_values():
    for secret in ("주민등록번호", "전화번호", "이메일", "비밀번호해시"):
        assert secret not in ASSIGNMENT_SQL
    assert ":project_name" in ASSIGNMENT_SQL
    assert ":reference_date" in ASSIGNMENT_SQL
    assert "SYSDATE" not in ASSIGNMENT_SQL
