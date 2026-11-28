from datetime import date, datetime, time

import oracledb

from .schemas import AssignmentRow

ASSIGNMENTS_SQL = """
    SELECT a.투입번호 AS assignment_id, p.프로젝트번호 AS project_id,
           p.프로젝트명 AS project_name, e.직원번호 AS employee_id, e.직원명 AS employee_name,
           j.직무명 AS job_name, a.투입률 AS rate,
           a.투입시작일 AS start_date, a.투입종료일 AS end_date
    FROM DBPROJECT_DEMO.프로젝트투입 a
    JOIN DBPROJECT_DEMO.프로젝트 p ON p.프로젝트번호 = a.프로젝트번호
    JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = a.직원번호
    JOIN DBPROJECT_DEMO.직무 j ON j.직무번호 = a.직무번호
    WHERE a.투입시작일 <= :day_end
      AND (a.투입종료일 IS NULL OR a.투입종료일 >= :reference_date)
      AND (:project_name IS NULL OR INSTR(LOWER(p.프로젝트명), LOWER(:project_name)) > 0)
    ORDER BY p.프로젝트번호, e.직원번호, a.투입시작일, a.투입번호
"""


def find_assignments(
    cursor: oracledb.Cursor, reference_date: date, project_name: str | None
) -> list[AssignmentRow]:
    # Oracle DATE has second precision. The inclusive last second also handles 9999-12-31.
    cursor.execute(
        ASSIGNMENTS_SQL,
        reference_date=datetime.combine(reference_date, time.min),
        day_end=datetime.combine(reference_date, time(23, 59, 59)),
        project_name=project_name,
    )
    columns = [column.name.lower() for column in cursor.description]
    return [AssignmentRow(**dict(zip(columns, row, strict=True))) for row in cursor]
