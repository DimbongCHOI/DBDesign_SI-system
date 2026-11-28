from datetime import datetime, time

from fastapi import HTTPException

from . import recommendation
from .repository import Repository
from .schemas import Actor, Approval, AssignmentInput, Candidate, CreateRequest, RequestDetail, Role


def require_actor(repo: Repository, actor: Actor, role: Role | None = None) -> Actor:
    if (role is not None and actor.role != role) or not repo.actor_is_active(actor):
        raise HTTPException(403, "재직 중인 해당 업무 담당자만 이용할 수 있습니다.")
    return actor


def get_request(repo: Repository, request_id: int, actor: Actor) -> RequestDetail:
    request = repo.request(request_id, actor.employee_id if actor.role == "pm" else None)
    if request is None:
        if actor.role == "pm" and repo.request_project(request_id) is not None:
            raise HTTPException(403, "본인이 등록한 요청만 조회할 수 있습니다.")
        raise HTTPException(404, "충원 요청을 찾을 수 없습니다.")
    return request


def create(repo: Repository, actor: Actor, data: CreateRequest) -> RequestDetail:
    if not repo.lock_project(data.project_id):
        raise HTTPException(404, "프로젝트를 찾을 수 없습니다.")
    repo.lock_employees(actor.employee_id)
    require_actor(repo, actor, "pm")
    window = repo.pm_project_window(data.project_id, actor.employee_id)
    if window is None:
        raise HTTPException(403, "진행 중인 해당 프로젝트의 담당 PM만 요청할 수 있습니다.")
    start = datetime.combine(data.start_date, time.min)
    end = datetime.combine(data.end_date, time.min)
    if not window[0] <= start <= end <= window[1]:
        raise HTTPException(422, "요청기간은 프로젝트 계획 기간 안이어야 합니다.")
    existing = repo.duplicate_request(actor, data)
    return get_request(repo, existing if existing is not None else repo.create(actor, data), actor)


def _lock_for_processing(
    repo: Repository, actor: Actor, request_id: int, candidate_id: str | None = None
) -> RequestDetail:
    project_id = repo.request_project(request_id)
    if project_id is None or not repo.lock_project(project_id):
        raise HTTPException(404, "충원 요청을 찾을 수 없습니다.")
    repo.lock_employees(actor.employee_id, candidate_id)
    require_actor(repo, actor, "manager")
    if not repo.lock_request(request_id, project_id):
        raise HTTPException(409, "요청이 변경되었습니다. 다시 조회해 주세요.")
    return get_request(repo, request_id, actor)


def approve(repo: Repository, actor: Actor, request_id: int, data: Approval) -> RequestDetail:
    current = _lock_for_processing(repo, actor, request_id)
    if current.status != "요청":
        if (
            current.status in {"충원중", "충원완료"}
            and current.approver_id == actor.employee_id
            and current.approved_count == data.approved_count
            and current.approved_rate == data.approved_rate
        ):
            return current
        raise HTTPException(409, "이미 처리된 요청입니다.")
    if data.approved_count > current.requested_count or data.approved_rate > current.requested_rate:
        raise HTTPException(422, "승인 인원과 투입률은 요청값 이하여야 합니다.")
    repo.approve(actor, request_id, data)
    return get_request(repo, request_id, actor)


def _require_open_approval(current: RequestDetail) -> None:
    if (
        current.status != "충원중"
        or current.approved_count is None
        or current.approved_rate is None
        or current.assigned_count >= current.approved_count
    ):
        raise HTTPException(409, "추가 배정이 가능한 충원중 요청만 처리할 수 있습니다.")


def candidate_list(repo: Repository, actor: Actor, request_id: int) -> list[Candidate]:
    require_actor(repo, actor, "manager")
    current = get_request(repo, request_id, actor)
    _require_open_approval(current)
    return recommendation.candidates(repo, current, current.start_date, current.end_date)


def assign(repo: Repository, actor: Actor, request_id: int, data: AssignmentInput) -> RequestDetail:
    current = _lock_for_processing(repo, actor, request_id, data.employee_id)
    if any(assignment.employee_id == data.employee_id for assignment in current.assignments):
        raise HTTPException(409, "해당 개발자는 이 요청에 이미 배정되었습니다.")
    _require_open_approval(current)
    start = datetime.combine(data.start_date, time.min)
    end = datetime.combine(data.end_date, time.min)
    if not current.start_date <= start <= end <= current.end_date:
        raise HTTPException(422, "투입기간은 승인 요청의 기간 안이어야 합니다.")
    eligible = recommendation.candidates(repo, current, start, end, data.employee_id)
    if not any(candidate.employee_id == data.employee_id for candidate in eligible):
        raise HTTPException(409, "개발자의 재직 상태, 요구기술 또는 가용 투입률이 변경되었습니다.")
    repo.assign(current, data)
    return get_request(repo, request_id, actor)
