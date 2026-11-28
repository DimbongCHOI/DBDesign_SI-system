from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from ..staffing.auth import authenticate
from ..staffing.repository import Repository as StaffRepository
from ..staffing.schemas import Actor
from ..staffing.service import require_actor
from ..staffing.session import demo_cursor
from . import service
from .repository import EvaluationRepository
from .schemas import EmployeeId, EvaluationRound, RoundId, RoundScores, RoundWeights, ScoreDetail

router = APIRouter(prefix="/api/evaluations", tags=["평가 관리"])
Authenticated = Annotated[Actor, Depends(authenticate)]


def evaluation_reader(actor: Authenticated, response: Response) -> Iterator[EvaluationRepository]:
    if actor.role != "manager":
        raise HTTPException(403, "경영관리직원만 평가 결과를 조회할 수 있습니다.")
    response.headers["Cache-Control"] = "no-store"
    with demo_cursor(write=False) as cursor:
        require_actor(StaffRepository(cursor), actor, "manager")
        yield EvaluationRepository(cursor)


EvaluationReader = Annotated[EvaluationRepository, Depends(evaluation_reader)]


@router.get("/rounds")
def rounds(repo: EvaluationReader) -> list[EvaluationRound]:
    return repo.rounds()


@router.get("/rounds/{round_id}/weights")
def weights(round_id: RoundId, repo: EvaluationReader) -> RoundWeights:
    return service.round_weights(repo, round_id)


@router.get("/rounds/{round_id}/scores")
def scores(round_id: RoundId, repo: EvaluationReader) -> RoundScores:
    return service.round_scores(repo, round_id)


@router.get("/rounds/{round_id}/scores/{employee_id}")
def detail(round_id: RoundId, employee_id: EmployeeId, repo: EvaluationReader) -> ScoreDetail:
    return service.score_detail(repo, round_id, employee_id)
