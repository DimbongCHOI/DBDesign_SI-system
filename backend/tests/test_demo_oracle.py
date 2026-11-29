"""Opt-in Phase 5 integration against DBPROJECT_DEMO using authenticated GETs."""

import os

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_ORACLE_DEMO_TESTS") != "1",
    reason="RUN_ORACLE_DEMO_TESTS=1일 때 시연 Oracle 읽기 전용 검증",
)


def test_both_roles_can_check_demo_readiness_and_manager_can_read_completed_history(monkeypatch):
    monkeypatch.setenv("DEMO_ALLOW_WRITES", "false")
    client = TestClient(app)
    readiness_path = "/api/demo/readiness"
    assert client.get(readiness_path).status_code == 401
    tokens = {role: os.getenv(f"DEMO_{role.upper()}_TOKEN", "") for role in ("pm", "manager")}
    assert all(tokens.values()), "Oracle 통합 테스트에는 두 역할의 시연 토큰이 필요합니다."

    for role, token in tokens.items():
        headers = {"Authorization": f"Bearer {token}"}
        session = client.get("/api/staffing/session", headers=headers)
        assert session.status_code == 200 and session.json()["role"] == role
        response = client.get(readiness_path, headers=headers)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        data = response.json()
        assert data["role"] == role
        assert data["jobs"] > 0 and data["active_projects"] >= 0
        if role == "pm":
            assert data["skilled_developers"] is None and data["evaluation"] is None
            assert client.get("/api/evaluations/rounds", headers=headers).status_code == 403
        else:
            assert data["skilled_developers"] > 0
            assert data["evaluation"]["rounds"] >= data["evaluation"]["weighted_rounds"] > 0
            history = client.get("/api/staffing-requests/1000000", headers=headers)
            assert history.status_code == 200
            request = history.json()
            assert (request["status"], request["approved_count"], request["assigned_count"]) == ("충원완료", 2, 2)
            assert len({assignment["employee_id"] for assignment in request["assignments"]}) == 2
            assert client.get("/api/staffing-requests/1000000/candidates", headers=headers).status_code == 409
