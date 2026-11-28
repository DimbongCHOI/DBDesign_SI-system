"""Opt-in SELECT-only comparison against actual demo assignment history."""

import os
from collections import defaultdict
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.staffing.session import demo_cursor

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_ORACLE_ASSIGNMENT_TESTS") != "1",
    reason="RUN_ORACLE_ASSIGNMENT_TESTS=1일 때 시연 Oracle SELECT 검증",
)


def test_demo_assignments_match_read_only_history_and_calendar_date_rules(monkeypatch):
    monkeypatch.setenv("DEMO_ALLOW_WRITES", "false")
    token = os.getenv("DEMO_MANAGER_TOKEN")
    assert token, "로컬 시연 경영관리직원 토큰이 필요합니다."
    fields = ("assignment_id", "project_id", "project_name", "employee_id", "employee_name",
              "job_name", "rate", "start_date", "end_date")
    with demo_cursor(write=False) as cursor:
        cursor.execute("""
            SELECT a.투입번호, a.프로젝트번호, p.프로젝트명, a.직원번호, e.직원명,
                   j.직무명, a.투입률, a.투입시작일, a.투입종료일
            FROM DBPROJECT_DEMO.프로젝트투입 a
            JOIN DBPROJECT_DEMO.프로젝트 p ON p.프로젝트번호 = a.프로젝트번호
            JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = a.직원번호
            JOIN DBPROJECT_DEMO.직무 j ON j.직무번호 = a.직무번호
        """)
        history = [dict(zip(fields, record, strict=True)) for record in cursor]
    assert history

    def expected(day, name=None):
        rows = [
            row for row in history
            if row["start_date"].date() <= day
            and (row["end_date"] is None or row["end_date"].date() >= day)
            and (name is None or name.lower() in row["project_name"].lower())
        ]
        rows.sort(key=lambda row: (row["project_id"], row["employee_id"], row["start_date"], row["assignment_id"]))
        return rows

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}

    def compare(day, name=None):
        params = {"reference_date": day.isoformat()}
        if name is not None:
            params["project_name"] = name
        response = client.get("/api/assignments", params=params, headers=headers)
        assert response.status_code == 200
        result = response.json()
        rows = expected(day, name or None)
        assert result["reference_date"] == day.isoformat()
        assert result["project_name"] == (name or None)
        assert result["count"] == len(rows)
        assert result["rows"] == [
            {**row, "start_date": row["start_date"].isoformat(),
             "end_date": row["end_date"].isoformat() if row["end_date"] is not None else None}
            for row in rows
        ]
        return result["rows"]

    reference = date(2026, 9, 16)
    all_rows = compare(reference)
    assert all_rows and any(row["end_date"] is None for row in all_rows)
    names = compare(reference, "민원")
    assert 0 < len(names) < len(all_rows)
    assert compare(reference, "") == all_rows
    assert compare(reference, "' OR 1=1 --") == []
    assert compare(reference, "%_") == []

    projects = defaultdict(set)
    for row in all_rows:
        projects[row["employee_id"]].add(row["project_id"])
    assert any(len(ids) > 1 for ids in projects.values())

    bounded = next(row for row in history if row["end_date"] is not None)
    start = bounded["start_date"].date()
    end = bounded["end_date"].date()
    key = bounded["assignment_id"]
    assert any(row["assignment_id"] == key for row in compare(start))
    assert any(row["assignment_id"] == key for row in compare(end))
    assert all(row["assignment_id"] != key for row in compare(start - timedelta(days=1)))
    assert all(row["assignment_id"] != key for row in compare(end + timedelta(days=1)))
    assert compare(date(1900, 1, 1)) == []

    print(f"URQ005 demo SELECT: {reference} all={len(all_rows)}, partial={len(names)}, "
          "boundaries, open end, multiple projects and empty results verified")
