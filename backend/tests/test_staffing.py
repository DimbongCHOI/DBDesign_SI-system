from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import oracledb
import pytest
from fastapi.testclient import TestClient

from app.database import OracleCheckError, get_connection
from app import demo as demo_module
from app.evaluations.schemas import EVALUATION_TYPES, EvaluationRound, Weight
from app.main import app
from app.staffing import router, session
from app.staffing.recommendation import peak_workload
from app.staffing.repository import Repository
from app.staffing.schemas import Actor, Approval, Assignment, Job, Project, RequestDetail, RequestSummary

client = TestClient(app)
PM = "E2025001"
MANAGER = "E2025081"
DEVELOPER = "E2025021"
SECOND = "E2025022"
PROJECT = "P2026021"
REQUEST_ID = 1000000
START = datetime(2026, 11, 21)
END = datetime(2026, 12, 31)
CREATE = {
    "project_id": PROJECT, "job_id": 3, "requested_count": 3, "requested_rate": 50,
    "start_date": "2026-11-21", "end_date": "2026-12-31", "reason": "시연 요청",
}
APPROVE = {"approved_count": 2, "approved_rate": 20}
ASSIGN = {"employee_id": DEVELOPER, "start_date": CREATE["start_date"], "end_date": CREATE["end_date"]}
BASE = "/api/staffing-requests"


def detail(status="요청", *employees):
    approvals = status != "요청"
    assignments = [
        Assignment(assignment_id=REQUEST_ID + index, employee_id=employee, employee_name="개발자",
                   start_date=START, end_date=END, rate=20)
        for index, employee in enumerate(employees)
    ]
    return RequestDetail(
        request_id=REQUEST_ID, project_id=PROJECT, project_name="시연 프로젝트",
        requester_id=PM, requester_name="프로젝트 PM", job_id=3, job_name="분석자",
        requested_count=3, requested_rate=50, start_date=START, end_date=END,
        reason="시연 요청", status=status, requested_at=START, approver_id=MANAGER if approvals else None,
        approver_name="승인 담당자" if approvals else None, approved_at=START if approvals else None,
        approved_count=2 if approvals else None, approved_rate=20 if approvals else None,
        approval_note="일부 승인" if approvals else None, assigned_count=len(assignments),
        assignments=assignments,
    )


@pytest.fixture
def demo(monkeypatch):
    for key, value in {
        "DEMO_ALLOW_WRITES": "true",
        "DEMO_PM_EMPLOYEE_ID": PM,
        "DEMO_MANAGER_EMPLOYEE_ID": MANAGER,
        "DEMO_PM_TOKEN": "p" * 40,
        "DEMO_MANAGER_TOKEN": "m" * 40,
    }.items():
        monkeypatch.setenv(key, value)
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.fetchone.return_value = session.DEMO_IDENTITY
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value = cursor
    connect = Mock(return_value=conn)
    repo = Mock(spec=Repository)
    repo.actor_is_active.return_value = True
    repo.request_project.return_value = PROJECT
    repo.lock_project.return_value = True
    repo.lock_request.return_value = True
    repo.pm_project_window.return_value = (START, END)
    repo.duplicate_request.return_value = None
    repo.create.return_value = REQUEST_ID
    repo.requirements.return_value = [(1, "필수", "중급"), (3, "우대", "고급")]
    repo.developers.return_value = [
        (DEVELOPER, "개발자 1", "고급", 1, "Java", "상", 60),
        (DEVELOPER, "개발자 1", "고급", 3, "Git", "상", 36),
        (SECOND, "개발자 2", "중급", 1, "Java", "중", 30),
    ]
    repo.workloads.return_value = []
    monkeypatch.setattr(session, "get_connection", connect)
    monkeypatch.setattr(router, "Repository", Mock(return_value=repo))
    return SimpleNamespace(
        cursor=cursor, conn=conn, connect=connect, repo=repo,
        pm={"Authorization": "Bearer " + "p" * 40},
        manager={"Authorization": "Bearer " + "m" * 40},
    )


def test_authentication_and_role_are_enforced_before_connect(demo, monkeypatch):
    assert client.get(BASE).status_code == 401
    assert client.get(BASE, headers={"Authorization": "Bearer " + "x" * 40}).status_code == 401
    assert client.post(BASE, headers=demo.manager, json=CREATE).status_code == 403
    assert client.post(f"{BASE}/{REQUEST_ID}/approve", headers=demo.pm, json=APPROVE).status_code == 403
    monkeypatch.delenv("DEMO_PM_TOKEN")
    assert client.post(BASE, headers=demo.pm, json=CREATE).status_code == 503
    demo.connect.assert_not_called()


def test_project_and_request_reads_scope_pm_and_release_resources(demo):
    demo.repo.projects.return_value = [
        Project(project_id=PROJECT, name="시연 프로젝트", start_date=START, end_date=END, pm_id=PM, pm_name="PM")
    ]
    demo.repo.jobs.return_value = [Job(job_id=3, name="분석자")]
    demo.repo.requests.return_value = [detail()]
    demo.repo.request.return_value = detail()
    assert client.get("/api/projects/active", headers=demo.pm).json()[0]["pm_id"] == PM
    assert client.get("/api/staffing/jobs", headers=demo.pm).json() == [{"job_id": 3, "name": "분석자"}]
    assert client.get(BASE, params={"status": "요청"}, headers=demo.pm).json()[0]["status"] == "요청"
    assert client.get(f"{BASE}/{REQUEST_ID}", headers=demo.pm).json()["assignments"] == []
    demo.repo.requests.assert_called_once_with(PM, "요청")
    demo.repo.request.assert_called_once_with(REQUEST_ID, PM)
    demo.conn.commit.assert_not_called()
    assert demo.conn.__exit__.call_count == 4


def test_demo_readiness_requires_authentication_and_verified_demo_schema(demo):
    path = "/api/demo/readiness"
    assert client.get(path).status_code == 401
    demo.connect.assert_not_called()
    demo.cursor.fetchone.return_value = ("DBPROJECT", "DBPROJECT", None)
    assert client.get(path, headers=demo.manager).status_code == 503
    assert demo.cursor.execute.call_count == 1
    demo.conn.commit.assert_not_called()


def test_demo_readiness_rejects_inactive_actor(demo, monkeypatch):
    monkeypatch.setattr(demo_module, "Repository", Mock(return_value=demo.repo))
    demo.repo.actor_is_active.return_value = False
    assert client.get("/api/demo/readiness", headers=demo.manager).status_code == 403
    demo.repo.projects.assert_not_called()
    demo.conn.commit.assert_not_called()


def test_demo_readiness_scopes_projects_and_protects_evaluation_data(demo, monkeypatch):
    monkeypatch.setenv("DEMO_ALLOW_WRITES", "false")
    monkeypatch.setattr(demo_module, "Repository", Mock(return_value=demo.repo))
    demo.repo.projects.side_effect = [[object()], []]
    demo.repo.jobs.return_value = [object()]
    demo.repo.skilled_developer_count.return_value = 12
    evaluations = Mock()
    evaluations.rounds.return_value = [
        EvaluationRound(round_id=index, year=2026, half="상반기", confirmed=False)
        for index in range(1, 4)
    ]
    evaluations.weights.side_effect = [
        [Weight(evaluation_type=kind, weight=value) for kind, value in zip(EVALUATION_TYPES, weights, strict=True)]
        for weights in ((0, 50, 30, 20), (40, 30, 30, None), (40, 30, 20, 0))
    ]
    evaluation_repo = Mock(return_value=evaluations)
    monkeypatch.setattr(demo_module, "EvaluationRepository", evaluation_repo)

    path = "/api/demo/readiness"
    pm = client.get(path, headers=demo.pm)
    assert pm.status_code == 200 and pm.headers["cache-control"] == "no-store"
    assert pm.json() == {
        "role": "pm", "active_projects": 1, "jobs": 1, "skilled_developers": None, "evaluation": None,
    }
    evaluation_repo.assert_not_called()
    demo.repo.skilled_developer_count.assert_not_called()
    demo.repo.projects.assert_called_once_with(PM)

    manager = client.get(path, headers=demo.manager)
    assert manager.status_code == 200 and manager.headers["cache-control"] == "no-store"
    assert manager.json() == {
        "role": "manager", "active_projects": 0, "jobs": 1, "skilled_developers": 12,
        "evaluation": {"rounds": 3, "weighted_rounds": 1},
    }
    demo.repo.projects.assert_called_with(None)
    demo.conn.commit.assert_not_called()
    assert demo.conn.__exit__.call_count == demo.cursor.__exit__.call_count == 2


def test_pm_cannot_read_another_pms_request(demo):
    demo.repo.request.return_value = None
    assert client.get(f"{BASE}/{REQUEST_ID}", headers=demo.pm).status_code == 403


@pytest.mark.parametrize("path, actor, payload", [
    (BASE, "pm", CREATE),
    (f"{BASE}/{REQUEST_ID}/approve", "manager", APPROVE),
    (f"{BASE}/{REQUEST_ID}/assign", "manager", ASSIGN),
])
@pytest.mark.parametrize("identity", [
    ("DBPROJECT", "DBPROJECT", None),
    ("DBPROJECT_DEMO", "DBPROJECT", None),
    ("DBPROJECT", "DBPROJECT_DEMO", None),
    ("DBPROJECT_DEMO", "DBPROJECT_DEMO", "PROXY_ACCOUNT"),
    None,
])
def test_every_write_rejects_unverified_or_original_schema(demo, identity, path, actor, payload):
    demo.cursor.fetchone.return_value = identity
    assert client.post(path, headers=getattr(demo, actor), json=payload).status_code == 503
    demo.cursor.execute.assert_called_once_with(session.IDENTITY_SQL)
    demo.cursor.callproc.assert_not_called()
    assert demo.repo.mock_calls == []
    demo.conn.commit.assert_not_called()
    demo.conn.__exit__.assert_called_once()


def test_write_switch_is_off_by_default(demo, monkeypatch):
    monkeypatch.delenv("DEMO_ALLOW_WRITES")
    assert client.post(BASE, headers=demo.pm, json=CREATE).status_code == 503
    demo.connect.assert_not_called()


def test_demo_connection_never_falls_back_to_original_credentials(monkeypatch):
    connect = Mock()
    monkeypatch.setattr(oracledb, "connect", connect)
    for name, value in {"USER": "DBPROJECT", "PASSWORD": "fixture", "DSN": "fixture"}.items():
        monkeypatch.setenv("ORACLE_" + name, value)
        monkeypatch.setenv("DEMO_ORACLE_" + name, value)
    with pytest.raises(OracleCheckError, match="시연 Oracle 접속 계정"):
        get_connection(demo=True)
    monkeypatch.delenv("DEMO_ORACLE_USER")
    with pytest.raises(OracleCheckError, match="DEMO_ORACLE_USER"):
        get_connection(demo=True)
    connect.assert_not_called()


def test_create_checks_pm_assignment_and_employment(demo):
    demo.repo.pm_project_window.return_value = None
    assert client.post(BASE, headers=demo.pm, json=CREATE).status_code == 403
    demo.repo.actor_is_active.return_value = False
    assert client.post(f"{BASE}/{REQUEST_ID}/approve", headers=demo.manager, json=APPROVE).status_code == 403
    demo.repo.create.assert_not_called()
    demo.repo.approve.assert_not_called()
    assert demo.conn.rollback.call_count == 2


def test_request_uses_authenticated_pm_and_deduplicates_replay(demo):
    demo.repo.request.return_value = detail()
    assert client.post(BASE, headers=demo.pm, json={**CREATE, "employee_id": MANAGER}).status_code == 422
    assert client.post(BASE, headers=demo.pm, json=CREATE).json()["status"] == "요청"
    assert demo.repo.create.call_args.args[0].employee_id == PM
    demo.repo.duplicate_request.return_value = REQUEST_ID
    assert client.post(BASE, headers=demo.pm, json=CREATE).json()["request_id"] == REQUEST_ID
    demo.repo.create.assert_called_once()
    assert demo.conn.commit.call_count == 2


def test_manager_can_partially_approve_and_reads_package_state(demo):
    demo.repo.request.side_effect = [detail(), detail("충원중"), detail("충원중")]
    response = client.post(f"{BASE}/{REQUEST_ID}/approve", headers=demo.manager, json=APPROVE)
    assert response.status_code == 200 and response.json()["status"] == "충원중"
    assert response.json()["approver_id"] == MANAGER
    assert response.json()["approved_count"] == 2
    assert client.post(f"{BASE}/{REQUEST_ID}/approve", headers=demo.manager, json=APPROVE).status_code == 200
    demo.repo.approve.assert_called_once()


@pytest.mark.parametrize("approval", [
    {"approved_count": 4, "approved_rate": 20},
    {"approved_count": 1, "approved_rate": 100},
    {"approved_count": 1, "approved_rate": 25},
])
def test_invalid_approval_never_calls_package(demo, approval):
    demo.repo.request.return_value = detail()
    assert client.post(f"{BASE}/{REQUEST_ID}/approve", headers=demo.manager, json=approval).status_code == 422
    demo.repo.approve.assert_not_called()
    demo.conn.commit.assert_not_called()


def test_recommendation_excludes_missing_skill_insufficient_grade_and_midperiod_peak(demo):
    demo.repo.request.return_value = detail("충원중")
    demo.repo.developers.return_value += [
        ("E2025023", "필수기술 없음", "특급", 3, "Git", "상", 60),
        ("E2025024", "최소등급 미달", "초급", 1, "Java", "상", 60),
    ]
    demo.repo.workloads.return_value = [
        (DEVELOPER, START, None, 50),
        (DEVELOPER, datetime(2026, 12, 1), datetime(2026, 12, 15), 50),
        (SECOND, datetime(2026, 12, 3), None, 50),
    ]
    result = client.get(f"{BASE}/{REQUEST_ID}/candidates", headers=demo.manager)
    assert result.status_code == 200
    assert [row["employee_id"] for row in result.json()] == [SECOND]
    assert result.json()[0]["minimum_remaining_rate"] == 50
    demo.conn.commit.assert_not_called()


def test_workload_boundaries_are_inclusive_and_open_end_is_counted():
    boundary = datetime(2026, 12, 1)
    assert peak_workload(START, END, [(START, boundary, 50), (boundary, None, 50)]) == 100
    assert peak_workload(START, END, [(datetime(2025, 1, 1), None, 50)]) == 50


def test_assignment_reads_partial_and_completed_oracle_state_and_rejects_duplicate(demo):
    partial = detail("충원중", DEVELOPER)
    complete = detail("충원완료", DEVELOPER, SECOND)
    demo.repo.request.side_effect = [detail("충원중"), partial, partial, partial, complete, complete]
    path = f"{BASE}/{REQUEST_ID}/assign"

    first = client.post(path, headers=demo.manager, json=ASSIGN).json()
    assert (first["status"], first["assigned_count"]) == ("충원중", 1)
    assert client.post(path, headers=demo.manager, json=ASSIGN).status_code == 409
    last = client.post(path, headers=demo.manager, json={**ASSIGN, "employee_id": SECOND}).json()
    assert (last["status"], last["assigned_count"]) == ("충원완료", 2)
    assert last["approver_id"] == first["approver_id"] == MANAGER
    assert last["approved_at"] == first["approved_at"]
    assert client.post(path, headers=demo.manager, json={**ASSIGN, "employee_id": "E2025023"}).status_code == 409
    assert demo.repo.assign.call_count == 2
    assert demo.conn.commit.call_count == 2
    assert demo.conn.rollback.call_count == 2


def test_demo_staffing_workflow_from_role_login_to_completion(demo):
    expect_partial = detail("충원중", DEVELOPER)
    expect_complete = detail("충원완료", DEVELOPER, SECOND)
    open_approval = detail("충원중")
    demo.repo.request.side_effect = [
        detail(), detail(), open_approval, open_approval, open_approval, expect_partial,
        expect_partial, expect_partial, expect_complete, expect_complete, expect_complete,
    ]
    request_path = f"{BASE}/{REQUEST_ID}"

    assert client.get("/api/staffing/session", headers=demo.pm).json() == {"role": "pm", "employee_id": PM}
    request = client.post(BASE, headers=demo.pm, json=CREATE)
    assert request.status_code == 200 and request.json()["status"] == "요청"
    assert client.get("/api/staffing/session", headers=demo.manager).json() == {"role": "manager", "employee_id": MANAGER}
    assert client.post(request_path + "/approve", json=APPROVE).status_code == 401
    assert client.post(request_path + "/approve", headers=demo.pm, json=APPROVE).status_code == 403
    approved = client.post(request_path + "/approve", headers=demo.manager, json=APPROVE).json()
    assert (approved["approval_note"], approved["approved_count"], approved["approved_rate"]) == ("일부 승인", 2, 20)
    candidates = client.get(request_path + "/candidates", headers=demo.manager).json()
    assert [candidate["employee_id"] for candidate in candidates] == [DEVELOPER, SECOND]
    first = client.post(request_path + "/assign", headers=demo.manager, json=ASSIGN).json()
    assert (first["status"], first["assigned_count"]) == ("충원중", 1)
    assert client.post(request_path + "/assign", headers=demo.manager, json=ASSIGN).status_code == 409
    second = client.post(request_path + "/assign", headers=demo.manager, json={**ASSIGN, "employee_id": SECOND}).json()
    assert (second["status"], second["assigned_count"]) == ("충원완료", 2)
    assert client.get(request_path + "/candidates", headers=demo.manager).status_code == 409
    historical = client.post(request_path + "/approve", headers=demo.manager, json=APPROVE).json()
    assert historical == second
    demo.repo.approve.assert_called_once()
    assert demo.repo.assign.call_count == 2


def test_assignment_rechecks_availability_and_period_before_insert(demo):
    demo.repo.request.return_value = detail("충원중")
    demo.repo.workloads.return_value = [(DEVELOPER, datetime(2026, 12, 1), None, 100)]
    path = f"{BASE}/{REQUEST_ID}/assign"
    assert client.post(path, headers=demo.manager, json={**ASSIGN, "start_date": "2026-11-01"}).status_code == 422
    assert client.post(path, headers=demo.manager, json=ASSIGN).status_code == 409
    demo.repo.assign.assert_not_called()


def test_failed_oracle_write_rolls_back_and_hides_raw_error(demo):
    demo.repo.request.return_value = detail("충원중")
    demo.repo.assign.side_effect = oracledb.DatabaseError(
        SimpleNamespace(full_code="ORA-20509", message="private driver message")
    )
    result = client.post(f"{BASE}/{REQUEST_ID}/assign", headers=demo.manager, json=ASSIGN)
    assert result.status_code == 409
    assert "100%" in result.json()["detail"]
    assert "private driver message" not in result.text
    demo.conn.commit.assert_not_called()
    demo.conn.rollback.assert_called_once()
    demo.conn.__exit__.assert_called_once()


def test_assignment_unique_index_conflict_rolls_back_and_hides_identifier(demo):
    demo.repo.request.return_value = detail("충원중")
    demo.repo.assign.side_effect = oracledb.IntegrityError(SimpleNamespace(
        full_code="ORA-00001", message="unique constraint (DEMO_RESTORE_CHECK.UQ_ASSIGN_REQ_EMP) violated",
    ))
    response = client.post(f"{BASE}/{REQUEST_ID}/assign", headers=demo.manager, json=ASSIGN)
    assert response.status_code == 409
    assert response.json() == {"detail": "이미 저장된 데이터와 충돌합니다."}
    demo.repo.assign.assert_called_once()
    demo.conn.rollback.assert_called_once()
    demo.conn.commit.assert_not_called()


def test_repository_join_binds_and_uses_original_approval_signature():
    cursor = MagicMock()
    repo = Repository(cursor)
    cursor.description = [(name.upper(),) for name in RequestSummary.model_fields]
    cursor.__iter__.return_value = [
        tuple(getattr(detail(), key) for key in RequestSummary.model_fields)
    ]
    result = repo.requests(PM, "요청")
    statement = cursor.execute.call_args.args[0]
    assert "JOIN DBPROJECT_DEMO.프로젝트" in statement and "JOIN DBPROJECT_DEMO.직무" in statement
    assert PM not in statement
    assert cursor.execute.call_args.kwargs == {"requester": PM, "status": "요청"}
    assert result[0].request_id == REQUEST_ID
    repo.approve(Actor(employee_id=MANAGER, role="manager"), REQUEST_ID, Approval(**APPROVE))
    cursor.callproc.assert_called_once_with("DBPROJECT_DEMO.DBP_BR.APPROVE_REQUEST", [MANAGER, REQUEST_ID, 2, 20])
