"""Compare employee-specific query rewrites in the isolated large experiment schema."""

import argparse
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import oracledb

from .benchmark import has_runtime_plan, write_json
from .oracle import IDENTITY_SQL, index_inventory, measure, prepare, result_rows, timed
from .queries import (
    INDEX_NAME, LARGE_OWNER, REWRITE_OWNER, baseline_sql, compare_rows,
    equivalent, experiment_scope, sql_file, tagged_sql,
)

SHAPE = {"employees": 500, "rounds": 30, "evaluations": 100864, "items": 201728,
         "round_evaluations": 3584, "round_items": 7168}
BINDS = {"round_id": 1001, "employee_id": "E2027001"}
RESULTS = Path("performance/results")


def employee_variants(original):
    optional = ":employee_id IS NULL OR 직원번호 = :employee_id"
    assert original.count(optional) == 1
    or_only = original.replace(optional, "직원번호 = :employee_id")
    scores_head, remainder = or_only.split("), evaluation_scores AS (", 1)
    block, rest = remainder.split("), type_scores AS (", 1)
    select, _ = block.split("    FROM selected_round r", 1)
    _, grouping = block.split("    GROUP BY p.평가번호", 1)
    scoped_input = sql_file("employee_rewrite_input.sql")
    early = scores_head + "), evaluation_scores AS (" + select + "\n".join(
        "    " + line for line in scoped_input.splitlines()
    ) + "\n    GROUP BY p.평가번호" + grouping + "), type_scores AS (" + rest
    return {"original": original, "or_only": or_only, "optimized": early}


@contextmanager
def connect_checked(credentials, owner):
    values = json.loads(credentials.read_bytes())
    if owner not in (LARGE_OWNER, REWRITE_OWNER) or values["user"] != owner:
        raise ValueError("승인된 성능 실험 계정 파일을 지정하세요.")
    with oracledb.connect(**values, tcp_connect_timeout=5) as connection, connection.cursor() as cursor:
        cursor.execute(IDENTITY_SQL)
        if cursor.fetchone() != (owner, owner, None):
            raise ValueError("실험 세션 사용자와 스키마가 일치하지 않습니다.")
        cursor.execute("SELECT SYS_CONTEXT('USERENV','CON_NAME') FROM DUAL")
        if cursor.fetchone() != ("FREEPDB1",):
            raise ValueError("검증된 로컬 실험 PDB를 확인하세요.")
        yield connection


def signatures(cursor, queries):
    cursor.arraysize = 2000
    result = {}
    for key, sql in queries.items():
        sha = hashlib.sha256()
        rows = 0
        for row in cursor.execute(sql):
            sha.update(json.dumps(row, ensure_ascii=False, default=str, separators=(",", ":")).encode("utf-8"))
            sha.update(b"\n")
            rows += 1
        result[key] = {"rows": rows, "sha256": sha.hexdigest()}
    return result


def input_signatures(connection):
    with connection.cursor() as cursor:
        return signatures(cursor, {
            "rounds": "SELECT * FROM 평가회차 ORDER BY 회차번호",
            "weights": "SELECT * FROM 평가유형가중치 ORDER BY 회차번호,평가유형",
            "employees": "SELECT 직원번호,직원명 FROM 직원 ORDER BY 직원번호",
            "evaluations": "SELECT * FROM 프로젝트평가 ORDER BY 평가번호",
            "items": "SELECT * FROM 평가항목결과 ORDER BY 평가번호,평가항목번호",
        })


def optimizer_state(connection):
    with connection.cursor() as cursor:
        return signatures(cursor, {
            "tables": """SELECT table_name,num_rows,blocks,sample_size,last_analyzed,stale_stats
                       FROM user_tab_statistics ORDER BY table_name,partition_name,subpartition_name""",
            "columns": """SELECT table_name,column_name,num_distinct,density,num_nulls,num_buckets,
                                  low_value,high_value,sample_size,last_analyzed,histogram
                           FROM user_tab_col_statistics ORDER BY table_name,column_name""",
            "histograms": """SELECT table_name,column_name,endpoint_number,endpoint_value
                              FROM user_tab_histograms ORDER BY table_name,column_name,endpoint_number""",
            "existing_indexes": f"""SELECT index_name,num_rows,distinct_keys,leaf_blocks,clustering_factor,
                                           sample_size,last_analyzed FROM user_ind_statistics
                                   WHERE index_name <> '{INDEX_NAME}'
                                   ORDER BY index_name,partition_name,subpartition_name""",
        })


def actual_scoring_equivalence(cursor, variants):
    expected = defaultdict(list)
    actual = result_rows(cursor, variants["original"], {"round_id": 1001, "employee_id": None})
    assert len(actual) == 2000
    for row in actual:
        expected[row[1]].append(row)
    statuses = defaultdict(int)
    for employee, rows in expected.items():
        simplified = result_rows(cursor, variants["optimized"], {"round_id": 1001, "employee_id": employee})
        assert equivalent(compare_rows(rows, simplified)), employee
        statuses[rows[0][-1]] += 1
    assert len(expected) == 500
    found = cursor.execute("""SELECT 평가유형, COUNT(*) FROM 프로젝트평가
        WHERE 회차번호=:round_id AND 피평가자직원번호=:employee_id
        GROUP BY 평가유형 ORDER BY 평가유형""", BINDS).fetchall()
    assert found and sum(count for _, count in found) == 12
    return {"employees": len(expected), "rows": len(actual), "score_statuses": dict(statuses),
            "employee_evaluation_distribution": found}


def policy_cases(cursor, variants):
    fixture = """WITH
fixture_rounds(회차번호) AS (SELECT 1 FROM DUAL UNION ALL SELECT 2 FROM DUAL),
fixture_staff(직원번호, 직원명) AS (
    SELECT 'E2099001','mixed' FROM DUAL UNION ALL SELECT 'E2099002','self' FROM DUAL
    UNION ALL SELECT 'E2099003','no items' FROM DUAL UNION ALL SELECT 'E2099004','no evaluation' FROM DUAL
    UNION ALL SELECT 'E2099005','zero weight' FROM DUAL
), fixture_eval(평가번호,회차번호,피평가자직원번호,평가유형) AS (
    SELECT 1,1,'E2099001','PM' FROM DUAL UNION ALL SELECT 2,1,'E2099001','PM' FROM DUAL
    UNION ALL SELECT 3,1,'E2099001','동료' FROM DUAL UNION ALL SELECT 4,1,'E2099001','자기' FROM DUAL
    UNION ALL SELECT 5,1,'E2099002','자기' FROM DUAL UNION ALL SELECT 6,1,'E2099003','PM' FROM DUAL
    UNION ALL SELECT 7,2,'E2099005','PM' FROM DUAL UNION ALL SELECT 8,2,'E2099001','고객' FROM DUAL
), fixture_items(평가번호, 평가항목번호, 평점) AS (
    SELECT 1,1,2 FROM DUAL UNION ALL SELECT 1,2,4 FROM DUAL UNION ALL SELECT 2,1,5 FROM DUAL
    UNION ALL SELECT 3,1,3 FROM DUAL UNION ALL SELECT 4,1,4 FROM DUAL
    UNION ALL SELECT 5,1,5 FROM DUAL UNION ALL SELECT 7,1,5 FROM DUAL UNION ALL SELECT 8,1,1 FROM DUAL
), fixture_weights(회차번호, 평가유형, 가중치) AS (
    SELECT 1,'PM',40 FROM DUAL UNION ALL SELECT 1,'고객',30 FROM DUAL
    UNION ALL SELECT 1,'동료',20 FROM DUAL UNION ALL SELECT 1,'자기',10 FROM DUAL
    UNION ALL SELECT 2,'PM',0 FROM DUAL UNION ALL SELECT 2,'고객',100 FROM DUAL
    UNION ALL SELECT 2,'동료',0 FROM DUAL UNION ALL SELECT 2,'자기',0 FROM DUAL
), """
    mapped = {}
    for key, sql in variants.items():
        for name, replacement in {"평가회차":"fixture_rounds", "직원":"fixture_staff", "프로젝트평가":"fixture_eval",
                                  "평가항목결과":"fixture_items", "평가유형가중치":"fixture_weights"}.items():
            sql = sql.replace(f"{REWRITE_OWNER}.{name}", replacement)
        mapped[key] = sql.replace("WITH selected_round", fixture + "selected_round", 1)
    cases = ((1,"E2099001","scored",70), (1,"E2099002","self_only",0),
             (1,"E2099003","no_items",0), (1,"E2099004","no_evaluation",0), (2,"E2099005","zero_weight",0))
    checks = {}
    for round_id, employee, status, weight in cases:
        binds = {"round_id": round_id, "employee_id": employee}
        rows = result_rows(cursor, mapped["original"], binds)
        assert len(rows) == 4 and all(row[-1] == status and row[10] == weight for row in rows)
        for key in ("or_only", "optimized"):
            assert equivalent(compare_rows(rows, result_rows(cursor, mapped[key], binds)))
        checks[status] = {"rows": len(rows), "effective_weight": weight, "identical": True}
    return checks


def run(rewrite_credentials, large_credentials):
    for artifact in ("index_rewrite.json", "index_rewrite_integrity.json"):
        if (RESULTS / artifact).exists():
            raise FileExistsError("기존 재작성 증빙을 보관한 뒤 실행하세요.")
    with connect_checked(large_credentials, LARGE_OWNER) as original:
        original_hashes = input_signatures(original)
    with connect_checked(rewrite_credentials, REWRITE_OWNER) as connection, experiment_scope(REWRITE_OWNER):
        environment = prepare(connection, BINDS["round_id"], need_clean=True)
        assert environment["shape"] == SHAPE
        initial_data = input_signatures(connection)
        assert initial_data == original_hashes
        variants = employee_variants(baseline_sql())
        with connection.cursor() as cursor:
            actual = actual_scoring_equivalence(cursor, variants)
            fixtures = policy_cases(cursor, variants)
            initial_indexes = index_inventory(cursor)
            assert INDEX_NAME not in {item["name"] for item in initial_indexes}
            assert cursor.execute("SELECT COUNT(*) FROM user_mviews").fetchone() == (0,)
            cursor.execute("ALTER SESSION SET STATISTICS_LEVEL=ALL")
            cursor.execute("ALTER SESSION SET QUERY_REWRITE_ENABLED=FALSE")
        initial_stats = optimizer_state(connection)
        tag = uuid4().hex
        statements = {variant: tagged_sql(sql, f"{tag}-rewrite-{variant}") for variant, sql in variants.items()}
        report = {"created_at": datetime.now(timezone.utc).isoformat(), "schema": REWRITE_OWNER,
                  "reference_data_schema": LARGE_OWNER, "environment": environment, "binds": BINDS,
                  "indexes_before": initial_indexes, "stages": {}, "comparisons": {}, "verified": False}
        expected = None
        for stage_id, variant, with_index in (
            ("A", "original", False), ("E", "or_only", False), ("C", "optimized", False),
            ("B", "original", True), ("F", "or_only", True), ("D", "optimized", True),
        ):
            if stage_id == "B":
                with connection.cursor() as cursor:
                    report["index_build_ms"] = timed(cursor, sql_file("index_candidate.sql"))
                    assert optimizer_state(connection) == initial_stats
                    report["indexes_with_candidate"] = index_inventory(cursor)
                    assert cursor.execute("SELECT COUNT(*) FROM user_mviews").fetchone() == (0,)
            stage, rows = measure(connection, statements[variant], BINDS, 10)
            report["stages"][stage_id] = stage
            assert has_runtime_plan(stage) and stage["stable"] and len(rows) == 4, stage_id
            assert all(s["buffers"] is not None and s["reads"] is not None and s["actual_rows"] == 4
                       for s in (stage["first"], *stage["repeats"])), stage_id
            candidate = [step for step in stage["last_operations"]
                         if step["owner"] == REWRITE_OWNER and step["object"] == INDEX_NAME
                         and step["operation"] == "INDEX" and (step["starts"] or 0) > 0]
            stage.update(variant=variant, index_installed=with_index, candidate_access=candidate)
            assert with_index or not candidate
            if expected is None:
                expected = rows
            check = compare_rows(expected, rows)
            assert equivalent(check)
            report["comparisons"][stage_id] = check
            print(stage_id, variant, stage["median"], "candidate used", bool(candidate), flush=True)
        final_hashes = input_signatures(connection)
        assert final_hashes == initial_data
        assert optimizer_state(connection) == initial_stats
        report["verified"] = True
        integrity = {"verified": True, "actual_roster": actual, "oracle_score_fixtures": fixtures,
                     "source_data_and_clone": initial_data, "source_input_and_stats_preserved": True,
                     "optimizer_stats_without_candidate": initial_stats, "comparisons": report["comparisons"]}
        write_json(RESULTS / "index_rewrite.json", report)
        write_json(RESULTS / "index_rewrite_integrity.json", integrity)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rewrite-credentials", required=True, type=Path)
    parser.add_argument("--large-credentials", required=True, type=Path)
    args = parser.parse_args()
    run(args.rewrite_credentials, args.large_credentials)


if __name__ == "__main__":
    main()
