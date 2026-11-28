"""Opt-in verification against the configured DBPROJECT_DEMO using SELECT only."""

import os
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.staffing.session import demo_cursor

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_ORACLE_EVALUATION_TESTS") != "1",
    reason="RUN_ORACLE_EVALUATION_TESTS=1일 때 시연 Oracle 읽기 전용 검증",
)

ROUNDS_PATH = "/api/evaluations/rounds"
TOLERANCE = Decimal("1e-35")


def number(value: Fraction) -> Decimal:
    with localcontext() as context:
        context.prec = 60
        return Decimal(value.numerator) / Decimal(value.denominator)


def read_facts(round_id: int):
    with demo_cursor(write=False) as cursor:
        cursor.execute("""
            SELECT p.평가번호, p.피평가자직원번호, p.평가유형, k.평가항목번호, i.평점
            FROM DBPROJECT_DEMO.프로젝트평가 p
            JOIN DBPROJECT_DEMO.프로젝트 j ON j.프로젝트번호 = p.프로젝트번호
            JOIN DBPROJECT_DEMO.개발자 d ON d.직원번호 = p.피평가자직원번호
            LEFT JOIN DBPROJECT_DEMO.평가항목결과 i ON i.평가번호 = p.평가번호
            LEFT JOIN DBPROJECT_DEMO.평가항목 k ON k.평가항목번호 = i.평가항목번호
            WHERE p.회차번호 = :round_id
        """, round_id=round_id)
        facts = cursor.fetchall()
        cursor.execute("""
            SELECT COUNT(*) FROM DBPROJECT_DEMO.프로젝트평가 WHERE 회차번호 = :round_id
        """, round_id=round_id)
        evaluation_count, = cursor.fetchone()
        cursor.execute("""
            SELECT COUNT(*) FROM DBPROJECT_DEMO.평가항목결과 i
            JOIN DBPROJECT_DEMO.프로젝트평가 p ON p.평가번호 = i.평가번호
            WHERE p.회차번호 = :round_id
        """, round_id=round_id)
        item_count, = cursor.fetchone()
        cursor.execute("""
            SELECT COUNT(*) FROM DBPROJECT_DEMO.프로젝트평가 p
            WHERE p.회차번호 = :round_id AND (
                (p.평가유형 = 'PM' AND EXISTS (SELECT 1 FROM DBPROJECT_DEMO.PM평가 s
                                              WHERE s.평가번호 = p.평가번호))
                OR (p.평가유형 = '고객' AND EXISTS (SELECT 1 FROM DBPROJECT_DEMO.고객평가 s
                                                  WHERE s.평가번호 = p.평가번호))
                OR (p.평가유형 = '동료' AND EXISTS (SELECT 1 FROM DBPROJECT_DEMO.동료평가 s
                                                  WHERE s.평가번호 = p.평가번호))
                OR (p.평가유형 = '자기' AND EXISTS (SELECT 1 FROM DBPROJECT_DEMO.자기평가 s
                                                  WHERE s.평가번호 = p.평가번호))
            )
        """, round_id=round_id)
        assert cursor.fetchone() == (evaluation_count,)
        cursor.execute("""
            SELECT 평가유형, 가중치 FROM DBPROJECT_DEMO.평가유형가중치 WHERE 회차번호 = :round_id
        """, round_id=round_id)
        weights = dict(cursor.fetchall())
        cursor.execute("SELECT COUNT(*) FROM DBPROJECT_DEMO.직원")
        staff_count, = cursor.fetchone()
    return facts, evaluation_count, item_count, weights, staff_count


def reference_averages(facts):
    points = defaultdict(list)
    counts = Counter()
    for key, employee, kind, item, score in facts:
        scores_for_record = points[employee, kind, key]
        if item is not None:
            scores_for_record.append(score)
    averages = defaultdict(list)
    for (employee, kind, _), scores in points.items():
        counts[employee, kind] += 1
        if scores:
            averages[employee, kind].append(Fraction(sum(scores), len(scores)))
    return averages, counts


def assert_employee_matches_reference(row, weights, averages, counts):
    employee_id = row["employee_id"]
    received = {}
    for entry in row["type_scores"]:
        kind = entry["evaluation_type"]
        values = averages.get((employee_id, kind), [])
        assert entry["evaluation_count"] == counts[employee_id, kind]
        assert entry["scored_evaluation_count"] == len(values)
        if values:
            mean = sum(values, Fraction()) / len(values)
            assert abs(Decimal(entry["average_score"]) - number(mean)) <= TOLERANCE
            received[kind] = mean
        else:
            assert entry["average_score"] is None

    includes_external = any(kind != "자기" for kind in received)
    weights_in_use = {kind: weights[kind] for kind in received if includes_external}
    for entry in row["type_scores"]:
        assert entry["base_weight"] == weights[entry["evaluation_type"]]
        assert entry["applied_weight"] == weights_in_use.get(entry["evaluation_type"])
    denominator = sum(weights_in_use.values())
    assert row["effective_weight"] == denominator
    if denominator:
        expected = number(sum(received[kind] * weight for kind, weight in weights_in_use.items()) / denominator)
        assert row["score_status"] == "scored"
        assert abs(Decimal(row["score"]) - expected) <= TOLERANCE
        assert Decimal(row["display_score"]) == expected.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        assert row["score"] is None
        assert row["display_score"] is None


def test_demo_2026_rounds_match_independent_fraction_calculation_and_source_counts():
    token = os.getenv("DEMO_MANAGER_TOKEN")
    assert token, "로컬 시연 경영관리직원 토큰이 필요합니다."
    headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)
    result = client.get(ROUNDS_PATH, headers=headers)
    assert result.status_code == 200
    rounds = [round for round in result.json() if round["year"] == 2026]
    assert {round["half"] for round in rounds} == {"상반기", "하반기"}
    total_evaluations = total_items = 0
    for round in rounds:
        round_id = round["round_id"]
        facts, evaluation_count, item_count, weights, staff_count = read_facts(round_id)
        total_evaluations += evaluation_count
        total_items += item_count
        report_path = f"{ROUNDS_PATH}/{round_id}"
        weights_response = client.get(report_path + "/weights", headers=headers)
        assert weights_response.status_code == 200
        assert {item["evaluation_type"]: item["weight"] for item in weights_response.json()["weights"]} == weights
        scores_response = client.get(report_path + "/scores", headers=headers)
        assert scores_response.status_code == 200
        report = scores_response.json()
        assert report["round"] == round
        rows = report["scores"]
        assert len({row["employee_id"] for row in rows}) == len(rows) == staff_count
        assert sum(item["evaluation_count"] for row in rows for item in row["type_scores"]) == evaluation_count
        assert sum(item["item_count"] for row in rows for item in row["type_scores"]) == item_count

        averages, counts = reference_averages(facts)
        for row in rows:
            assert_employee_matches_reference(row, weights, averages, counts)
        ordered = [(row["score"] is None, -Decimal(row["score"] or "0"), row["employee_id"]) for row in rows]
        assert ordered == sorted(ordered)

        for employee in (rows[0], rows[-1]):
            detail = client.get(report_path + "/scores/" + employee["employee_id"], headers=headers)
            assert detail.status_code == 200
            assert detail.json()["employee"] == employee

        scored = sum(row["score"] is not None for row in rows)
        print(f"2026 {round['half']} confirmed={round['confirmed']} "
              f"staff={staff_count} scored={scored} evaluations={evaluation_count} items={item_count}")
    assert (total_evaluations, total_items) == (512, 1024)
