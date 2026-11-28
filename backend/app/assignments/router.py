from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ..staffing.auth import authenticate
from ..staffing.repository import Repository as StaffRepository
from ..staffing.schemas import Actor
from ..staffing.service import require_actor
from ..staffing.session import demo_cursor
from .repository import find_assignments
from .schemas import AssignmentResult

router = APIRouter(prefix="/api/assignments", tags=["특정 시점 투입 현황"])


@router.get("")
def assignments(
    actor: Annotated[Actor, Depends(authenticate)],
    response: Response,
    reference_date: Annotated[str, Query(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")],
    project_name: Annotated[str | None, Query(max_length=200)] = None,
) -> AssignmentResult:
    if actor.role != "manager":
        raise HTTPException(403, "경영관리직원만 투입 현황을 조회할 수 있습니다.")
    try:
        day = date.fromisoformat(reference_date)
    except ValueError:
        raise HTTPException(422, "유효한 기준일을 입력해 주세요.") from None
    name = (project_name or "").strip() or None
    with demo_cursor(write=False) as cursor:
        require_actor(StaffRepository(cursor), actor, "manager")
        rows = find_assignments(cursor, day, name)
    response.headers["Cache-Control"] = "no-store"
    return AssignmentResult(reference_date=day, project_name=name, count=len(rows), rows=rows)
