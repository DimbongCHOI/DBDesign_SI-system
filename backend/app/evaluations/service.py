from fastapi import HTTPException

from .repository import EvaluationRepository
from .schemas import EvaluationRound, RoundScores, RoundWeights, ScoreDetail

FORMULA = "Σ(유형 평균 × 적용 가중치) ÷ Σ(적용 가중치)"
REASONS = {
    "no_evaluation": "이 회차에 등록된 평가가 없습니다.",
    "no_items": "평가는 등록됐으나 항목별 평점이 없습니다.",
    "self_only": "자기평가 외에 점수가 있는 평가가 없어 종합점수를 산정할 수 없습니다.",
    "zero_weight": "산입 가능한 가중치 합이 0입니다.",
}


def _require_round(repo: EvaluationRepository, round_id: int) -> EvaluationRound:
    current = repo.round(round_id)
    if current is None:
        raise HTTPException(404, "평가회차를 찾을 수 없습니다.")
    return current


def round_weights(repo: EvaluationRepository, round_id: int) -> RoundWeights:
    return RoundWeights(round=_require_round(repo, round_id), weights=repo.weights(round_id))


def round_scores(repo: EvaluationRepository, round_id: int) -> RoundScores:
    return RoundScores(round=_require_round(repo, round_id), scores=repo.scores(round_id))


def score_detail(repo: EvaluationRepository, round_id: int, employee_id: str) -> ScoreDetail:
    current = _require_round(repo, round_id)
    rows = repo.scores(round_id, employee_id)
    if not rows:
        raise HTTPException(404, "직원을 찾을 수 없습니다.")
    score = rows[0]
    return ScoreDetail(
        round=current, employee=score, formula=FORMULA, reason=REASONS.get(score.score_status),
        missing_types=[row.evaluation_type for row in score.type_scores if row.evaluation_count == 0],
    )
