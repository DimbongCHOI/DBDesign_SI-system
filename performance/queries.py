"""Construct experiment queries from the Phase 3 baseline."""

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

SQL_DIR = Path(__file__).parent / "sql"
BASELINE_PATH = SQL_DIR.parents[1] / "backend/app/evaluations/sql/round_scores_baseline.sql"
PERF_OWNER = "DBPROJECT_PERF"
LARGE_OWNER = "DBPROJECT_PERF_LARGE"
REWRITE_OWNER = "DBPROJECT_PERF_REWRITE"
PERF_OWNERS = (PERF_OWNER, LARGE_OWNER)
INDEX_NAME = "PERF_EVAL_ROUND_EMP_IX"
MV_NAME = "PERF_EVALUATION_AVG_MV"
_owner = ContextVar("performance_owner", default=PERF_OWNER)


def experiment_owner() -> str:
    return _owner.get()


@contextmanager
def experiment_scope(owner: str):
    if owner not in (*PERF_OWNERS, REWRITE_OWNER):
        raise ValueError("지원하는 실험 스키마를 지정하세요.")
    token = _owner.set(owner)
    try:
        yield
    finally:
        _owner.reset(token)


def owner_sql(statement: str) -> str:
    owner = experiment_owner()
    return statement.replace(f"{PERF_OWNER}.", f"{owner}.").replace(f"'{PERF_OWNER}'", f"'{owner}'")


def sql_file(name: str) -> str:
    return owner_sql((SQL_DIR / name).read_text(encoding="utf-8").strip())


def baseline_sql() -> str:
    source = BASELINE_PATH.read_text(encoding="utf-8")
    return source.replace("DBPROJECT_DEMO.", f"{experiment_owner()}.")


def mv_sql(source: str) -> str:
    before, original = source.split("), evaluation_scores AS (", 1)
    _, after = original.split("), type_scores AS (", 1)
    return (
        before + "), evaluation_scores AS (\n    " + sql_file("mv_evaluation_scores.cte.sql")
        + "\n), type_scores AS (" + after
    )


def tagged_sql(source: str, tag: str) -> str:
    prefix = f"/* phase4-{tag}"
    statement = f"{prefix} */\n{source}"
    encoded = statement.encode("utf-8")
    # Oracle's V$SQL text can split a multibyte character at the 1,000-byte boundary.
    boundary = 1000
    while boundary < len(encoded) and encoded[boundary] & 0xC0 == 0x80:
        boundary -= 1
    padding = " " * (1000 - boundary)
    return f"{prefix}{padding} */\n{source}"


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
