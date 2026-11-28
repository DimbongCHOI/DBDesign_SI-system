"""Run the baseline on synthetic rows without connecting to Oracle."""

import sqlite3
from fractions import Fraction

import pytest

from app.evaluations.repository import BASELINE_SQL

EMPLOYEE = "E2025001"
TYPES = ("PM", "고객", "동료", "자기")
WEIGHTS = dict(zip(TYPES, (40, 30, 20, 10), strict=True))
ITEMS = {"PM": (5, 4), "고객": (4, 4), "동료": (4, 4), "자기": (5, 4)}


@pytest.fixture
def schema():
    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        connection.executescript("""
            ATTACH ':memory:' AS DBPROJECT_DEMO;
            CREATE TABLE DUAL (placeholder);
            INSERT INTO DUAL VALUES (1);
            CREATE TABLE DBPROJECT_DEMO.평가회차 (회차번호 INTEGER PRIMARY KEY);
            CREATE TABLE DBPROJECT_DEMO.직원 (직원번호 TEXT PRIMARY KEY, 직원명 TEXT);
            CREATE TABLE DBPROJECT_DEMO.프로젝트평가 (
                평가번호 INTEGER PRIMARY KEY, 회차번호 INTEGER, 피평가자직원번호 TEXT,
                평가유형 TEXT, 프로젝트번호 TEXT
            );
            CREATE TABLE DBPROJECT_DEMO.평가항목결과 (
                평가번호 INTEGER, 평가항목번호 INTEGER, 평점 INTEGER,
                PRIMARY KEY (평가번호, 평가항목번호)
            );
            CREATE TABLE DBPROJECT_DEMO.평가유형가중치 (
                회차번호 INTEGER, 평가유형 TEXT, 가중치 INTEGER, PRIMARY KEY (회차번호, 평가유형)
            );
            INSERT INTO DBPROJECT_DEMO.평가회차 VALUES (1), (2);
            INSERT INTO DBPROJECT_DEMO.직원 VALUES ('E2025002', '테스트2'), ('E2025001', '테스트1');
        """)
        yield connection
    connection.close()


def seed_weights(schema, weights=WEIGHTS, round_id=1):
    schema.executemany(
        "INSERT INTO DBPROJECT_DEMO.평가유형가중치 VALUES (?, ?, ?)",
        [(round_id, kind, value) for kind, value in weights.items()],
    )


def seed_evaluation(schema, evaluation_id, kind, items, *, project="P2026001",
                    round_id=1, employee_id=EMPLOYEE):
    schema.execute(
        "INSERT INTO DBPROJECT_DEMO.프로젝트평가 VALUES (?, ?, ?, ?, ?)",
        (evaluation_id, round_id, employee_id, kind, project),
    )
    schema.executemany(
        "INSERT INTO DBPROJECT_DEMO.평가항목결과 VALUES (?, ?, ?)",
        [(evaluation_id, index, score) for index, score in enumerate(items, 1)],
    )


def breakdown(schema, employee_id=EMPLOYEE):
    return {
        row["evaluation_type"]: row
        for row in schema.execute(BASELINE_SQL, {"round_id": 1, "employee_id": employee_id})
    }


@pytest.mark.parametrize("missing", [None, *TYPES])
def test_reweights_only_received_types(schema, missing):
    seed_weights(schema)
    present = {kind: items for kind, items in ITEMS.items() if kind != missing}
    for index, (kind, items) in enumerate(present.items(), 1):
        seed_evaluation(schema, index, kind, items)

    result = breakdown(schema)
    denominator = sum(WEIGHTS[kind] for kind in present)
    numerator = sum(Fraction(sum(items), len(items)) * WEIGHTS[kind] for kind, items in present.items())
    assert [result[kind]["evaluation_count"] for kind in TYPES] == [
        int(kind in present) for kind in TYPES
    ]
    assert result["PM"]["score"] == pytest.approx(float(numerator / denominator))
    assert result["PM"]["effective_weight"] == denominator
    if missing is None:
        assert numerator / denominator == Fraction(425, 100)
        assert result["PM"]["display_score"] == 4.25
    else:
        assert result[missing]["average_score"] is None
        assert result[missing]["applied_weight"] is None


@pytest.mark.parametrize(("kind", "items", "status"), [
    ("자기", (5, 4), "self_only"),
    (None, (), "no_evaluation"),
    ("PM", (), "no_items"),
])
def test_unscorable_states_have_null_scores(schema, kind, items, status):
    seed_weights(schema)
    if kind:
        seed_evaluation(schema, 1, kind, items)
    result = breakdown(schema)
    assert {row["score_status"] for row in result.values()} == {status}
    assert all(row["score"] is None and row["display_score"] is None for row in result.values())
    assert result["자기"]["effective_weight"] == 0
    assert result["자기"]["applied_weight"] is None


def test_zero_weights_are_distinct_from_missing_weights(schema):
    seed_weights(schema, {"PM": 0, "고객": 90, "동료": 0, "자기": 10})
    seed_evaluation(schema, 1, "PM", (2,))
    result = breakdown(schema)
    assert result["PM"]["base_weight"] == result["PM"]["applied_weight"] == 0
    assert result["PM"]["score_status"] == "zero_weight"
    assert result["PM"]["score"] is None

    seed_evaluation(schema, 2, "자기", (5,))
    result = breakdown(schema)
    assert result["PM"]["score_status"] == "scored"
    assert result["PM"]["score"] == 5
    assert result["PM"]["effective_weight"] == 10


def test_empty_draft_round_weights_do_not_become_zero(schema):
    result = breakdown(schema)
    assert result["PM"]["base_weight"] is None
    assert result["PM"]["score_status"] == "no_evaluation"


def test_same_type_averages_each_evaluation_once_across_projects_and_items(schema):
    seed_weights(schema)
    seed_evaluation(schema, 1, "PM", (5, 5))
    seed_evaluation(schema, 2, "PM", (2, 3, 4))
    seed_evaluation(schema, 3, "PM", (1,), project="P2026002")
    seed_evaluation(schema, 4, "PM", (5, 5), round_id=2)
    result = breakdown(schema)["PM"]
    assert result["average_score"] == 3
    assert result["evaluation_count"] == 3
    assert result["item_count"] == 6
    assert result["score"] == 3


def test_sorting_and_rounding_only_final_display(schema):
    seed_weights(schema, {"PM": 67, "고객": 33, "동료": 0, "자기": 0})
    for index, employee in enumerate(("E2025002", EMPLOYEE), 1):
        seed_evaluation(schema, 2 * index, "PM", (4,), employee_id=employee)
        seed_evaluation(schema, 2 * index + 1, "고객", (4, 5), employee_id=employee)
    rows = schema.execute(BASELINE_SQL, {"round_id": 1, "employee_id": None}).fetchall()
    assert [row["employee_id"] for row in rows[::4]] == [EMPLOYEE, "E2025002"]
    assert rows[0]["score"] == pytest.approx(4.165)
    assert rows[0]["display_score"] == 4.17
    assert rows[1]["average_score"] == 4.5
