from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

RoundId = Annotated[int, Field(ge=-9999999999, le=9999999999)]
EmployeeId = Annotated[str, Field(pattern=r"^E[0-9]{7}$")]
EvaluationType = Literal["PM", "고객", "동료", "자기"]
ScoreStatus = Literal["scored", "no_evaluation", "no_items", "self_only", "zero_weight"]
EVALUATION_TYPES: tuple[EvaluationType, ...] = ("PM", "고객", "동료", "자기")


class EvaluationRound(BaseModel):
    round_id: RoundId
    year: int
    half: Literal["상반기", "하반기"]
    confirmed: bool


class Weight(BaseModel):
    evaluation_type: EvaluationType
    weight: int | None


class RoundWeights(BaseModel):
    round: EvaluationRound
    weights: list[Weight]


class TypeScore(BaseModel):
    evaluation_type: EvaluationType
    average_score: Decimal | None
    evaluation_count: int
    scored_evaluation_count: int
    item_count: int
    base_weight: int | None
    applied_weight: int | None


class EmployeeScore(BaseModel):
    employee_id: EmployeeId
    employee_name: str
    type_scores: list[TypeScore]
    effective_weight: int
    weighted_sum: Decimal | None
    score: Decimal | None
    display_score: Decimal | None
    score_status: ScoreStatus


class RoundScores(BaseModel):
    round: EvaluationRound
    scores: list[EmployeeScore]


class ScoreDetail(BaseModel):
    round: EvaluationRound
    employee: EmployeeScore
    missing_types: list[EvaluationType]
    formula: str
    reason: str | None
