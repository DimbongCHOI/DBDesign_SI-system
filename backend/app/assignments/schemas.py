"""Public DTOs for an assignment roster at a requested calendar date."""
from datetime import date, datetime

from pydantic import BaseModel


class AssignmentRecord(BaseModel):
    assignment_id: int
    project_id: str
    project_name: str
    employee_id: str
    employee_name: str
    job_name: str
    rate: int
    start_date: datetime
    end_date: datetime | None


class AssignmentResult(BaseModel):
    reference_date: date
    project_name: str | None
    count: int
    rows: list[AssignmentRecord]
