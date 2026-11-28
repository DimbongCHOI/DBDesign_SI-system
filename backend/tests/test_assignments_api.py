from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import oracledb
import pytest
from fastapi.testclient import TestClient

from app.assignments.repository import ASSIGNMENTS_SQL
from app.assignments.schemas import AssignmentRow
from app.database import OracleCheckError
from app.main import app
from app.staffing import session

client = TestClient(app)
PATH = "/api/assignments"
DAY = {"reference_date": "2026-09-16"}
MANAGER = {"Authorization": "Bearer " + "m" * 40}
PM = {"Authorization": "Bearer " + "p" * 40}


@pytest.fixture
def demo(monkeypatch):
    for key, value in {
        "DEMO_ALLOW_WRITES": "false",
        "DEMO_PM_EMPLOYEE_ID": "E2025001", "DEMO_MANAGER_EMPLOYEE_ID": "E2025081",
        "DEMO_PM_TOKEN": "p" * 40, "DEMO_MANAGER_TOKEN": "m" * 40,
    }.items():
        monkeypatch.setenv(key, value)
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.fetchone.side_effect = [session.DEMO_IDENTITY, (1,)]
    cursor.description = [SimpleNamespace(name=field.upper()) for field in AssignmentRow.model_fields]
    cursor.__iter__.return_value = []
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value = cursor
    connect = Mock(return_value=conn)
    monkeypatch.setattr(session, "get_connection", connect)
    return SimpleNamespace(cursor=cursor, connection=conn, connect=connect)


@pytest.mark.parametrize(("headers", "status"), [
    ({}, 401), ({"Authorization": "Bearer " + "x" * 40}, 401), (PM, 403),
])
def test_access_control_before_connecting(demo, headers, status):
    response = client.get(PATH, params=DAY, headers=headers)
    assert response.status_code == status
    demo.connect.assert_not_called()


def test_manager_must_be_active_and_in_management_subtype(demo):
    demo.cursor.fetchone.side_effect = [session.DEMO_IDENTITY, None]
    assert client.get(PATH, params=DAY, headers=MANAGER).status_code == 403
    assert "경영관리직원" in demo.cursor.execute.call_args.args[0]
    assert "재직상태" in demo.cursor.execute.call_args.args[0]
    demo.connection.commit.assert_not_called()
    demo.connection.__exit__.assert_called_once()


@pytest.mark.parametrize("params", [
    {}, {"reference_date": "2026-02-30"}, {"reference_date": "20260916"},
    {"reference_date": "2026-09-16T00:00:00"}, {"reference_date": "2026-9-16"},
])
def test_bad_or_missing_date_returns_422_without_db_query(demo, params):
    assert client.get(PATH, params=params, headers=MANAGER).status_code == 422
    demo.connect.assert_not_called()


def test_manager_reads_exact_fields_and_preserves_assignment_rows(demo):
    demo.cursor.__iter__.return_value = [
        (11, "P2026021", "시연 프로젝트", "E2025021", "시연 직원", "분석자", 50,
         datetime(2026, 9, 16, 23, 59, 59), None),
        (12, "P2026022", "다른 프로젝트", "E2025021", "시연 직원", "PL", 50,
         datetime(2026, 9, 12, 12), datetime(2026, 9, 16)),
    ]
    response = client.get(PATH, params=DAY, headers=MANAGER)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()
    assert data["reference_date"] == DAY["reference_date"]
    assert data["project_name"] is None
    assert data["count"] == 2
    assert [row["assignment_id"] for row in data["rows"]] == [11, 12]
    assert all(set(row) == set(AssignmentRow.model_fields) for row in data["rows"])
    assert data["rows"][0]["start_date"] == "2026-09-16T23:59:59"
    assert data["rows"][0]["end_date"] is None
    assert data["rows"][1]["end_date"] == "2026-09-16T00:00:00"
    demo.connect.assert_called_once_with(demo=True)
    demo.cursor.execute.assert_called_with(
        ASSIGNMENTS_SQL, reference_date=datetime(2026, 9, 16),
        day_end=datetime(2026, 9, 16, 23, 59, 59), project_name=None,
    )
    for call in demo.cursor.execute.call_args_list:
        assert call.args[0].lstrip().startswith("SELECT")
    demo.connection.commit.assert_not_called()
    demo.cursor.__exit__.assert_called_once()
    demo.connection.__exit__.assert_called_once()


@pytest.mark.parametrize(("name", "bound"), [(" ", None), ("  민원  ", "민원"), ("' OR 1=1 --", "' OR 1=1 --")])
def test_empty_result_and_literal_bound_search_value(demo, name, bound):
    response = client.get(PATH, params={**DAY, "project_name": name}, headers=MANAGER)
    assert response.status_code == 200
    assert response.json() == {**DAY, "project_name": bound, "count": 0, "rows": []}
    statement = demo.cursor.execute.call_args.args[0]
    assert statement == ASSIGNMENTS_SQL
    assert demo.cursor.execute.call_args.kwargs["project_name"] == bound
    if bound is not None:
        assert bound not in statement


def test_last_representable_date_is_bound_without_overflow(demo):
    assert client.get(PATH, params={"reference_date": "9999-12-31"}, headers=MANAGER).status_code == 200
    assert demo.cursor.execute.call_args.kwargs["day_end"] == datetime(9999, 12, 31, 23, 59, 59)


def test_original_schema_is_blocked_before_business_select(demo):
    demo.cursor.fetchone.side_effect = [("DBPROJECT", "DBPROJECT", None)]
    assert client.get(PATH, params=DAY, headers=MANAGER).status_code == 503
    demo.cursor.execute.assert_called_once_with(session.IDENTITY_SQL)
    demo.connection.commit.assert_not_called()


def test_connection_failure_is_sanitized(demo):
    demo.connect.side_effect = OracleCheckError("internal connection text")
    response = client.get(PATH, params=DAY, headers=MANAGER)
    assert response.status_code == 503
    assert "internal" not in response.text


def test_failed_sql_does_not_expose_oracle_details_and_closes_resources(demo):
    def execute(statement, **binds):
        if statement == ASSIGNMENTS_SQL:
            raise oracledb.DatabaseError(
                SimpleNamespace(full_code="ORA-00942", message="internal SQL detail")
            )

    demo.cursor.execute.side_effect = execute
    response = client.get(PATH, params=DAY, headers=MANAGER)
    assert response.status_code == 503
    assert "internal" not in response.text and "ORA-" not in response.text
    demo.connection.commit.assert_not_called()
    demo.cursor.__exit__.assert_called_once()
    demo.connection.__exit__.assert_called_once()
