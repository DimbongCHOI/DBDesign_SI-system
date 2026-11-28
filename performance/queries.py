"""Construct experiment queries from the Phase 3 baseline."""

from collections import Counter
from pathlib import Path

SQL_DIR = Path(__file__).parent / "sql"
BASELINE_PATH = SQL_DIR.parents[1] / "backend/app/evaluations/sql/round_scores_baseline.sql"
PERF_OWNER = "DBPROJECT_PERF"
INDEX_NAME = "PERF_EVAL_ROUND_EMP_IX"
MV_NAME = "PERF_EVALUATION_AVG_MV"


def sql_file(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8").strip()


def baseline_sql() -> str:
    source = BASELINE_PATH.read_text(encoding="utf-8")
    return source.replace("DBPROJECT_DEMO.", "DBPROJECT_PERF.")


def mv_sql(source: str) -> str:
    before, original = source.split("), evaluation_scores AS (", 1)
    _, after = original.split("), type_scores AS (", 1)
    return (
        before + "), evaluation_scores AS (\n    " + sql_file("mv_evaluation_scores.cte.sql")
        + "\n), type_scores AS (" + after
    )


def compare_rows(reference: list[tuple], candidate: list[tuple]) -> dict:
    # All 15 values participate, including exact NUMBER/NULL and the display score.
    expected = Counter(reference)
    actual = Counter(candidate)
    key_fields = (0, 1, 3)
    unique_keys = all(
        len({tuple(row[index] for index in key_fields) for row in rows}) == len(rows)
        for rows in (reference, candidate)
    )
    return {
        "reference_rows": len(reference),
        "candidate_rows": len(candidate),
        "only_baseline": sum((expected - actual).values()),
        "only_candidate": sum((actual - expected).values()),
        "same_multiset": expected == actual,
        "same_order": reference == candidate,
        "unique_keys": unique_keys,
    }


def equivalent(check: dict) -> bool:
    return check["same_multiset"] and check["same_order"] and check["unique_keys"]
