"""Bind-only Oracle query for historical developer assignment records."""
from datetime import date, datetime, time

import oracledb

from .schemas import AssignmentRecord

# Use day-granularity inclusive start/end dates. Avoid filtering by CURRENT staff
# or project status: this report deliberately includes historical assignments.
ASSIGNMENT_SQL = """
    SELECT a.투입번호 AS assignment_id,
           p.프로젝트번호 AS project_id, p.프로젝트명 AS project_name,
           e.직원번호 AS employee_id, e.직원명 AS employee_name,
           j.직무명 AS job_name, a.투입률 AS rate,
           a.투입시작일 AS start_date, a.투입종료일 AS end_date
    FROM DBPROJECT_DEMO.프로젝트투입 a
    JOIN DBPROJECT_DEMO.프로젝트 p ON p.프로젝트번호 = a.프로젝트번호
    JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = a.직원번호
    JOIN DBPROJECT_DEMO.직무 j ON j.직무번호 = a.직무번호
    WHERE a.투입시작일 < TRUNC(:reference_date) + 1
      AND (a.투입종료일 IS NULL OR a.투입종료일 >= TRUNC(:reference_date))
      AND (:project_name IS NULL OR INSTR(LOWER(p.프로젝트명), LOWER(:project_name)) > 0)
    ORDER BY p.프로젝트번호, e.직원번호, a.투입시작일, a.투입번호
"""


class AssignmentRepository:
    def __init__(self, cursor: oracledb.Cursor):
        self.cursor = cursor

    def list_at(self, reference_date: date, project_name: str | None) -> list[AssignmentRecord]:
        self.cursor.execute(
            ASSIGNMENT_SQL,
            reference_date=datetime.combine(reference_date, time.min),
            project_name=project_name,
        )
        columns = [column.name.lower() for column in self.cursor.description]
        return [
            AssignmentRecord(**dict(zip(columns, row, strict=True)))
            for row in self.cursor.fetchall()
        ]
