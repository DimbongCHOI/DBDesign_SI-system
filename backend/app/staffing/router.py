from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from . import service
from .auth import authenticate
from .repository import Repository
from .schemas import Actor, Approval, AssignmentInput, Candidate, CreateRequest, Job, Project, RequestDetail, RequestId, RequestSummary, Status
from .session import demo_cursor

router = APIRouter(prefix="/api", tags=["인력 충원"])
Authenticated = Annotated[Actor, Depends(authenticate)]


@router.get("/staffing/session")
def session(actor: Authenticated, response: Response) -> Actor:
    with demo_cursor() as cursor:
        verified_actor = service.require_actor(Repository(cursor), actor)
    response.headers["Cache-Control"] = "no-store"
    return verified_actor


@router.get("/projects/active")
def active_projects(actor: Authenticated) -> list[Project]:
    with demo_cursor() as cursor:
        repo = Repository(cursor)
        service.require_actor(repo, actor)
        return repo.projects(actor.employee_id if actor.role == "pm" else None)


@router.get("/staffing/jobs")
def jobs(actor: Authenticated) -> list[Job]:
    with demo_cursor() as cursor:
        repo = Repository(cursor)
        service.require_actor(repo, actor, "pm")
        return repo.jobs()


@router.get("/staffing-requests")
def requests(actor: Authenticated, status: Status | None = None) -> list[RequestSummary]:
    with demo_cursor() as cursor:
        repo = Repository(cursor)
        service.require_actor(repo, actor)
        return repo.requests(actor.employee_id if actor.role == "pm" else None, status)


@router.get("/staffing-requests/{request_id}")
def detail(request_id: RequestId, actor: Authenticated, response: Response) -> RequestDetail:
    with demo_cursor() as cursor:
        repo = Repository(cursor)
        service.require_actor(repo, actor)
        request = service.get_request(repo, request_id, actor)
    response.headers["Cache-Control"] = "no-store"
    return request


@router.post("/staffing-requests")
def create(data: CreateRequest, actor: Authenticated) -> RequestDetail:
    if actor.role != "pm":
        raise HTTPException(403, "담당 PM만 충원 요청을 등록할 수 있습니다.")
    with demo_cursor(write=True) as cursor:
        return service.create(Repository(cursor), actor, data)


@router.post("/staffing-requests/{request_id}/approve")
def approve(request_id: RequestId, data: Approval, actor: Authenticated) -> RequestDetail:
    if actor.role != "manager":
        raise HTTPException(403, "경영관리직원만 승인할 수 있습니다.")
    with demo_cursor(write=True) as cursor:
        return service.approve(Repository(cursor), actor, request_id, data)


@router.get("/staffing-requests/{request_id}/candidates")
def candidates(request_id: RequestId, actor: Authenticated) -> list[Candidate]:
    if actor.role != "manager":
        raise HTTPException(403, "경영관리직원만 추천 후보를 조회할 수 있습니다.")
    with demo_cursor() as cursor:
        return service.candidate_list(Repository(cursor), actor, request_id)


@router.post("/staffing-requests/{request_id}/assign")
def assign(request_id: RequestId, data: AssignmentInput, actor: Authenticated) -> RequestDetail:
    if actor.role != "manager":
        raise HTTPException(403, "경영관리직원만 배정할 수 있습니다.")
    with demo_cursor(write=True) as cursor:
        return service.assign(Repository(cursor), actor, request_id, data)
