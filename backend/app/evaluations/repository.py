from decimal import Decimal
from itertools import groupby
from pathlib import Path

import oracledb

from .schemas import EVALUATION_TYPES, EmployeeScore, EvaluationRound, TypeScore, Weight

BASELINE_SQL = (
    Path(__file__).parent / "sql" / "round_scores_baseline.sql"
).read_text(encoding="utf-8")

ROUND_COLUMNS = """
    SELECT 회차번호, 연도, 회차구분, 확정여부
    FROM DBPROJECT_DEMO.평가회차
"""


def _round_dto(round_id, year, half, confirmed) -> EvaluationRound:
    return EvaluationRound(round_id=round_id, year=year, half=half, confirmed=confirmed == "Y")


def _number_as_decimal(cursor: oracledb.Cursor, metadata: oracledb.FetchInfo):
    if metadata.type_code is oracledb.DB_TYPE_NUMBER:
        return cursor.var(Decimal, arraysize=cursor.arraysize)
    return None


class EvaluationRepository:
    def __init__(self, cursor: oracledb.Cursor):
        self.cursor = cursor

    def rounds(self) -> list[EvaluationRound]:
        self.cursor.execute(ROUND_COLUMNS + " ORDER BY 연도 DESC, 시작일 DESC, 회차번호")
        return [_round_dto(*row) for row in self.cursor]

    def round(self, round_id: int) -> EvaluationRound | None:
        self.cursor.execute(ROUND_COLUMNS + " WHERE 회차번호 = :round_id", round_id=round_id)
        row = self.cursor.fetchone()
        return _round_dto(*row) if row else None

    def weights(self, round_id: int) -> list[Weight]:
        self.cursor.execute("""
            SELECT 평가유형, 가중치 FROM DBPROJECT_DEMO.평가유형가중치 WHERE 회차번호 = :round_id
        """, round_id=round_id)
        weights = dict(self.cursor.fetchall())
        return [Weight(evaluation_type=kind, weight=weights.get(kind)) for kind in EVALUATION_TYPES]

    def scores(self, round_id: int, employee_id: str | None = None) -> list[EmployeeScore]:
        previous_handler = self.cursor.outputtypehandler
        self.cursor.outputtypehandler = _number_as_decimal
        try:
            self.cursor.execute(BASELINE_SQL, round_id=round_id, employee_id=employee_id)
            columns = [column.name.lower() for column in self.cursor.description]
            rows = (dict(zip(columns, row, strict=True)) for row in self.cursor)
            results = []
            for _, group in groupby(rows, key=lambda row: row["employee_id"]):
                breakdown = list(group)
                results.append(EmployeeScore(
                    **breakdown[0], type_scores=[TypeScore(**row) for row in breakdown]
                ))
            return results
        finally:
            self.cursor.outputtypehandler = previous_handler
