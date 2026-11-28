from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Role = Literal["pm", "manager"]
Rate = Literal[20, 50, 100]
Status = Literal["요청", "충원중", "충원완료", "반려"]
EmployeeId = Annotated[str, Field(pattern=r"^E[0-9]{7}$")]
ProjectId = Annotated[str, Field(pattern=r"^P[0-9]{7}$")]
RequestId = Annotated[int, Field(ge=1, le=999999999999)]
Headcount = Annotated[int, Field(strict=True, ge=1, le=9999)]


class Actor(BaseModel):
    employee_id: EmployeeId
    role: Role


class DatedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: date
    end_date: date

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def parse_calendar_date(cls, value: object) -> date:
        if type(value) is date:
            return value
        if isinstance(value, str) and len(value) == 10 and value[4] == value[7] == "-":
            return date.fromisoformat(value)
        raise ValueError("날짜는 YYYY-MM-DD 형식으로 입력해 주세요.")

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("종료일은 시작일 이후여야 합니다.")
        return self


class CreateRequest(DatedInput):
    project_id: ProjectId
    job_id: Annotated[int, Field(strict=True, ge=1, le=9999999999)]
    requested_count: Headcount
    requested_rate: Rate
    reason: Annotated[str, Field(max_length=500)] | None = None

    @model_validator(mode="after")
    def normalize_reason(self) -> Self:
        if self.reason is not None:
            self.reason = self.reason.strip() or None
        return self


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved_count: Headcount
    approved_rate: Rate


class AssignmentInput(DatedInput):
    employee_id: EmployeeId


class Project(BaseModel):
    project_id: str
    name: str
    start_date: datetime
    end_date: datetime
    pm_id: str | None
    pm_name: str | None


class Job(BaseModel):
    job_id: int
    name: str


class RequestSummary(BaseModel):
    request_id: int
    project_id: str
    project_name: str
    requester_id: str
    requester_name: str
    job_id: int
    job_name: str
    requested_count: int
    requested_rate: Rate
    start_date: datetime
    end_date: datetime
    reason: str | None
    status: Status
    requested_at: datetime
    approver_id: str | None
    approver_name: str | None
    approved_at: datetime | None
    approved_count: int | None
    approved_rate: Rate | None
    approval_note: str | None
    assigned_count: int


class Assignment(BaseModel):
    assignment_id: int
    employee_id: str
    employee_name: str
    start_date: datetime
    end_date: datetime | None
    rate: Rate


class RequestDetail(RequestSummary):
    assignments: list[Assignment]


class Skill(BaseModel):
    name: str
    proficiency: str
    experience_months: int


class Candidate(BaseModel):
    employee_id: str
    employee_name: str
    grade: str
    required_skills_met: bool
    preferred_skill_count: int
    skills: list[Skill]
    minimum_remaining_rate: int
    explanation: str
