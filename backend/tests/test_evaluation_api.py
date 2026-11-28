from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import oracledb
import pytest
from fastapi.testclient import TestClient

from app.database import OracleCheckError
from app.evaluations.repository import BASELINE_SQL
from app.main import app
from app.staffing import session

client = TestClient(app)
ROUNDS = "/api/evaluations/rounds"
ROUND = (1, 2026, "상반기", "N")
EMPLOYEE = "E2025001"
MANAGER = {"Authorization": "Bearer " + "m" * 40}
PM = {"Authorization": "Bearer " + "p" * 40}
COLUMNS = (
    "round_id", "employee_id", "employee_name", "evaluation_type", "average_score",
    "evaluation_count", "scored_evaluation_count", "item_count", "base_weight", "applied_weight",
    "effective_weight", "weighted_sum", "score", "display_score", "score_status",
)


@pytest.fixture
def demo(monkeypatch):
    for key, value in {
        "DEMO_ALLOW_WRITES": "true",
        "DEMO_PM_EMPLOYEE_ID": EMPLOYEE,
        "DEMO_MANAGER_EMPLOYEE_ID": "E2025081",
        "DEMO_PM_TOKEN": "p" * 40,
        "DEMO_MANAGER_TOKEN": "m" * 40,
    }.items():
        monkeypatch.setenv(key, value)
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.fetchone.side_effect = [session.DEMO_IDENTITY, (1,), ROUND]
    cursor.description = [SimpleNamespace(name=name.upper()) for name in COLUMNS]
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor
    connect = Mock(return_value=connection)
    monkeypatch.setattr(session, "get_connection", connect)
    return SimpleNamespace(cursor=cursor, connection=connection, connect=connect)


@pytest.mark.parametrize("path", [
    ROUNDS, ROUNDS + "/1/weights", ROUNDS + "/1/scores", ROUNDS + f"/1/scores/{EMPLOYEE}",
])
def test_evaluation_endpoints_require_manager_token_before_connecting(demo, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers=PM).status_code == 403
    demo.connect.assert_not_called()


def test_manager_must_be_an_active_management_employee(demo):
    demo.cursor.fetchone.side_effect = [session.DEMO_IDENTITY, None]
    assert client.get(ROUNDS, headers=MANAGER).status_code == 403
    assert "경영관리직원" in demo.cursor.execute.call_args.args[0]
    assert demo.cursor.execute.call_args.kwargs == {"employee_id": "E2025081", "role": "manager"}
    demo.connection.__exit__.assert_called_once()


def test_manager_can_read_rounds_and_flag_without_opening_write_transaction(demo):
    demo.cursor.__iter__.return_value = [ROUND, (2, 2026, "하반기", "Y")]
    response = client.get(ROUNDS, headers=MANAGER)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == [
        {"round_id": 1, "year": 2026, "half": "상반기", "confirmed": False},
        {"round_id": 2, "year": 2026, "half": "하반기", "confirmed": True},
    ]
    demo.connect.assert_called_once_with(demo=True)
    demo.connection.commit.assert_not_called()
    demo.cursor.__exit__.assert_called_once()
    demo.connection.__exit__.assert_called_once()
    assert all(call.args[0].lstrip().startswith("SELECT") for call in demo.cursor.execute.call_args_list)


def test_weights_use_database_values_and_distinguish_zero_from_missing(demo):
    demo.cursor.fetchall.return_value = [("고객", 20), ("PM", 0), ("동료", 80)]
    result = client.get(ROUNDS + "/1/weights", headers=MANAGER)
    assert result.status_code == 200
    assert result.json()["weights"] == [
        {"evaluation_type": "PM", "weight": 0}, {"evaluation_type": "고객", "weight": 20},
        {"evaluation_type": "동료", "weight": 80}, {"evaluation_type": "자기", "weight": None},
    ]
    assert demo.cursor.execute.call_args.kwargs == {"round_id": 1}


@pytest.mark.parametrize("path", [ROUNDS + "/999/weights", ROUNDS + "/999/scores",
                                  ROUNDS + f"/999/scores/{EMPLOYEE}"])
def test_unknown_round_returns_404_without_score_query(demo, path):
    demo.cursor.fetchone.side_effect = [session.DEMO_IDENTITY, (1,), None]
    result = client.get(path, headers=MANAGER)
    assert result.status_code == 404
    assert result.json()["detail"] == "평가회차를 찾을 수 없습니다."
    assert all(call.args[0] != BASELINE_SQL for call in demo.cursor.execute.call_args_list)


def test_unknown_employee_and_empty_list_have_distinct_responses(demo):
    demo.cursor.__iter__.return_value = []
    result = client.get(ROUNDS + "/1/scores/E9999999", headers=MANAGER)
    assert result.status_code == 404
    assert result.json()["detail"] == "직원을 찾을 수 없습니다."
    demo.cursor.fetchone.side_effect = [session.DEMO_IDENTITY, (1,), ROUND]
    result = client.get(ROUNDS + "/1/scores", headers=MANAGER)
    assert result.status_code == 200 and result.json()["scores"] == []


@pytest.mark.parametrize("path", [ROUNDS + "/1%20OR%201=1/scores",
                                  ROUNDS + "/1/scores/E2025001%27%20OR%201=1"])
def test_invalid_path_ids_are_rejected_without_execution(demo, path):
    assert client.get(path, headers=MANAGER).status_code == 422
    assert all(call.args[0] != BASELINE_SQL for call in demo.cursor.execute.call_args_list)


def test_original_schema_is_rejected_and_connection_errors_are_sanitized(demo):
    demo.cursor.fetchone.side_effect = [("DBPROJECT", "DBPROJECT", None)]
    original = client.get(ROUNDS, headers=MANAGER)
    assert original.status_code == 503
    demo.cursor.execute.assert_called_once_with(session.IDENTITY_SQL)
    demo.connect.side_effect = OracleCheckError("private internal connection information")
    result = client.get(ROUNDS, headers=MANAGER)
    assert result.status_code == 503
    assert "private" not in result.text


def test_driver_query_error_hides_oracle_details_and_closes_resources(demo):
    def execute(sql, **binds):
        if sql == BASELINE_SQL:
            raise oracledb.DatabaseError(
                SimpleNamespace(full_code="ORA-00942", message="internal schema or credential detail")
            )
    demo.cursor.execute.side_effect = execute
    result = client.get(ROUNDS + "/1/scores", headers=MANAGER)
    assert result.status_code == 503
    assert "ORA-" not in result.text and "credential" not in result.text
    demo.connection.commit.assert_not_called()
    demo.cursor.__exit__.assert_called_once()
    demo.connection.__exit__.assert_called_once()


def test_score_detail_serializes_exact_decimals_binds_ids_and_only_exposes_fields_needed(demo):
    demo.cursor.__iter__.return_value = [
        (1, EMPLOYEE, "테스트직원", kind, average, count, count, count * 2, 25,
         25 if count else None, 75, Decimal("300"), Decimal("4"), Decimal("4"), "scored")
        for kind, average, count in [
            ("PM", Decimal("4.125"), 1), ("고객", None, 0),
            ("동료", Decimal("3.875"), 1), ("자기", Decimal("4"), 1)
        ]
    ]
    response = client.get(ROUNDS + f"/1/scores/{EMPLOYEE}", headers=MANAGER)
    assert response.status_code == 200
    body = response.json()
    employee = body["employee"]
    assert body["missing_types"] == ["고객"]
    assert employee["type_scores"][0]["average_score"] == "4.125"
    assert employee["type_scores"][1]["average_score"] is None
    assert employee["display_score"] == "4"
    assert set(employee) == {
        "employee_id", "employee_name", "type_scores", "effective_weight", "weighted_sum",
        "score", "display_score", "score_status",
    }
    assert all(field not in BASELINE_SQL for field in ("주민등록번호", "비밀번호해시", "평가내용", "전화번호", "이메일"))
    demo.cursor.execute.assert_called_with(BASELINE_SQL, round_id=1, employee_id=EMPLOYEE)
    demo.connection.commit.assert_not_called()
