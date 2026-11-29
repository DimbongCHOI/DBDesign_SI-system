"""Authenticated, read-only checks for the two presentation workflows."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from .evaluations.repository import EvaluationRepository
from .staffing.auth import authenticate
from .staffing.repository import Repository
from .staffing.schemas import Actor, Role
from .staffing.service import require_actor
from .staffing.session import demo_cursor

router = APIRouter(prefix="/api/demo", tags=["시연 가이드"])


class EvaluationReadiness(BaseModel):
    rounds: int
    weighted_rounds: int


class Readiness(BaseModel):
    role: Role
    active_projects: int
    jobs: int
    skilled_developers: int | None
    evaluation: EvaluationReadiness | None


@router.get("/readiness")
def readiness(actor: Annotated[Actor, Depends(authenticate)], response: Response) -> Readiness:
    with demo_cursor(write=False) as cursor:
        staff = Repository(cursor)
        require_actor(staff, actor)
        projects = staff.projects(actor.employee_id if actor.role == "pm" else None)
        jobs = staff.jobs()
        skilled_developers = None
        evaluation = None
        if actor.role == "manager":
            skilled_developers = staff.skilled_developer_count()
            repo = EvaluationRepository(cursor)
            rounds = repo.rounds()
            weighted_rounds = 0
            for round_ in rounds:
                weights = [item.weight for item in repo.weights(round_.round_id)]
                if None not in weights and sum(value for value in weights if value is not None) == 100:
                    weighted_rounds += 1
            evaluation = EvaluationReadiness(rounds=len(rounds), weighted_rounds=weighted_rounds)

    response.headers["Cache-Control"] = "no-store"
    return Readiness(
        role=actor.role,
        active_projects=len(projects),
        jobs=len(jobs),
        skilled_developers=skilled_developers,
        evaluation=evaluation,
    )
