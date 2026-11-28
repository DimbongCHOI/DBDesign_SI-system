"""Manager-authorized, read-only assignment history API."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ..staffing.auth import authenticate
from ..staffing.repository import Repository as StaffRepository
from ..staffing.schemas import Actor
from ..staffing.service import require_actor
from ..staffing.session import demo_cursor
from .repository import AssignmentRepository
from .schemas import AssignmentResult

router = APIRouter(prefix="/api/assignments", tags=["특정 시점 투입 현황"])
Authenticated = Annotated[Actor, Depends(authenticate)]


@router.get("", response_model=AssignmentResult)
def historical_assignments(
    reference_date: date,
    actor: Authenticated,
    response: Response,
    project_name: Annotated[str | None, Query(max_length=200)] = None,
) -> AssignmentResult:
    if actor.role != "manager":
        raise HTTPException(403, "경영관리직원만 전체 투입 이력을 조회할 수 있습니다.")
    response.headers["Cache-Control"] = "no-store"
    normalized_name = project_name.strip() or None if project_name is not None else None
    with demo_cursor(write=False) as cursor:
        require_actor(StaffRepository(cursor), actor, "manager")
        records = AssignmentRepository(cursor).list_at(reference_date, normalized_name)
    return AssignmentResult(
        reference_date=reference_date, project_name=normalized_name,
        count=len(records), rows=records,
    )
