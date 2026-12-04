"""Run and publish the evaluation benchmark outside the web application."""

import argparse
import hashlib
import json
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import oracledb

from .oracle import (
    ExperimentError, OracleOperationError, check_refresh_call, connect_perf, fetch, formatted_plan_matches,
    index_inventory, measure, oracle_operation, prepare, refresh_probe, timed,
)
from .queries import (
    BASELINE_PATH, INDEX_NAME, LARGE_OWNER, MV_NAME, PERF_OWNER, PERF_OWNERS, baseline_sql,
    compare_rows, equivalent, experiment_owner, mv_sql, owner_sql, sql_file, tagged_sql,
)

PUBLIC_FILE = Path(__file__).resolve().parents[1] / "frontend/public/performance-results.json"
STAGES = ("baseline", "index", "mv")
REFRESH_CHECKS = ("saw_source_change", "matches_after_refresh", "restored")


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def access_steps(stage: dict, table: str, indexes: list[dict], owner: str = PERF_OWNER) -> list[dict]:
    table_indexes = {index["name"] for index in indexes if index["table"] == table}
    return [
        step for step in stage["last_operations"]
        if step["owner"] == owner and (step["starts"] or 0) > 0
        and ((step["object"] == table and step["operation"] in {"TABLE ACCESS", "MAT_VIEW ACCESS"})
             or (step["object"] in table_indexes and step["operation"] == "INDEX"))
    ]


def has_runtime_plan(stage: dict) -> bool:
    last = stage["repeats"][-1]
    return bool(stage["last_plan"] and stage["last_operations"] and formatted_plan_matches(
        stage["last_plan"], last.get("sql_id"), last.get("child"), last.get("plan_hash"),
    ))


def require_plan(stage: dict, name: str) -> None:
    if has_runtime_plan(stage):
        return
    last = stage["repeats"][-1]
    step = last.get("stats_step")
    error = last.get("stats_error")
    if last.get("stats_issue") == "permission_denied":
        detail = f" ({error})" if error else ""
        raise ExperimentError(
            f"{name} 실행계획 수집 권한을 확인하세요. {step}{detail}. "
            "승인된 PDB의 DBA가 performance/sql/04_cursor_stats_grants.sql을 적용해야 합니다."
        )
    issue = last.get("stats_issue", "plan_missing")
    location = f" ({step})" if step else ""
    raise ExperimentError(
        f"{name}의 실제 커서 실행계획을 확인할 수 없습니다. 부분 보고서의 stats_issue={issue}{location}를 확인하세요."
    )


def benchmark(connection, binds: dict, repeats: int, apply: bool, report: dict) -> None:
    owner = experiment_owner()
    if report.get("schema", PERF_OWNER) != owner:
        raise ExperimentError("보고서의 스키마와 승인된 실험 세션이 다릅니다.")
    source = baseline_sql()
    tag = uuid4().hex
    measured_source = tagged_sql(source, tag)
    with oracle_operation("준비", "스키마 무결성 및 기존 실험 객체 확인"):
        environment = prepare(connection, binds["round_id"], need_clean=True)
    environment.update(
        client_platform=platform.system(), python_version=platform.python_version(),
        statistics_level="ALL", query_rewrite_enabled=False, arraysize=200,
        baseline_sha256=hashlib.sha256(BASELINE_PATH.read_bytes()).hexdigest(),
    )
    report["environment"] = environment
    if apply and environment["round"].get("confirmed"):
        raise ExperimentError("실제 갱신 검증은 미확정 실험 회차를 선택해야 합니다.")
    stages, comparisons, maintenance = (report[key] for key in ("stages", "comparisons", "maintenance"))
    with connection.cursor() as cursor:
        with oracle_operation("준비", "실험 세션 및 인덱스 목록 확인"):
            cursor.execute("ALTER SESSION SET STATISTICS_LEVEL=ALL")
            cursor.execute("ALTER SESSION SET QUERY_REWRITE_ENABLED=FALSE")
            original_indexes = index_inventory(cursor)
        if apply:
            check_refresh_call(cursor)
        report["indexes_before"] = original_indexes
        with oracle_operation("Baseline", "기준선 SQL 측정"):
            baseline, reference = measure(connection, measured_source, binds, repeats)
        stages["baseline"] = baseline
        require_plan(baseline, "기준선")
        baseline_access = access_steps(baseline, "프로젝트평가", original_indexes, owner)
        if not baseline_access:
            raise ExperimentError("기준선 실제 계획에서 실행된 프로젝트평가 테이블 또는 소속 인덱스 접근을 찾을 수 없습니다.")
        if not baseline["stable"] or not equivalent(compare_rows(reference, reference)):
            raise ExperimentError("기준선의 반복 결과 또는 키 유일성을 확인하세요.")
        if not apply:
            report["note"] = "기준선 단독 측정"
            return
        if any(index["table"] == "프로젝트평가" and index["columns"][:1] == ["회차번호"]
               and index["status"] == "VALID" and index["visibility"] == "VISIBLE" for index in original_indexes):
            raise ExperimentError("이미 회차번호 선두 인덱스가 있으므로 후보 중복 여부를 검토하세요.")
        candidate = {
            "name": INDEX_NAME, "columns": ["회차번호", "피평가자직원번호"],
            "reason": "기준선 실제 계획의 프로젝트평가 접근과 회차·직원 바인드 조건",
            "baseline_access": baseline_access,
        }
        report["index_candidate"] = candidate
        with oracle_operation("Index", "후보 인덱스 생성"):
            maintenance["index_build_ms"] = timed(cursor, sql_file("index_candidate.sql"))
        with oracle_operation("Index", "인덱스 적용 SQL 측정"):
            indexed, index_rows = measure(connection, measured_source, binds, repeats)
        stages["index"] = indexed
        comparisons["index"] = compare_rows(reference, index_rows)
        require_plan(indexed, "인덱스 단계")
        candidate_steps = [
            step for step in indexed["last_operations"] if step["owner"] == owner
            and step["operation"] == "INDEX" and step["object"] == INDEX_NAME
        ]
        candidate["used"] = (
            True if any((step["starts"] or 0) > 0 for step in candidate_steps)
            else None if any(step["starts"] is None for step in candidate_steps) else False
        )

        materialized = mv_sql(source)
        with oracle_operation("MV", "Materialized View 생성"):
            maintenance["mv_build_ms"] = timed(cursor, sql_file("create_evaluation_mv.sql"))
        with oracle_operation("MV", "DBMS_STATS로 MV 통계 수집"):
            maintenance["mv_stats_ms"] = timed(cursor, """
                BEGIN SYS.DBMS_STATS.GATHER_TABLE_STATS('DBPROJECT_PERF','PERF_EVALUATION_AVG_MV'); END;
            """)
        with oracle_operation("MV", "MV 건수·할당 공간과 인덱스 조회"):
            maintenance["mv_rows"] = fetch(cursor, "SELECT COUNT(*) FROM DBPROJECT_PERF.PERF_EVALUATION_AVG_MV")[0][0]
            maintenance["mv_allocated_bytes"] = fetch(cursor, """
                SELECT SUM(bytes) FROM USER_SEGMENTS WHERE segment_name=:mv_name
                  OR segment_name IN (SELECT index_name FROM USER_INDEXES WHERE table_name=:mv_name)
            """, mv_name=MV_NAME)[0][0]
            report["indexes_after"] = index_inventory(cursor)
        with oracle_operation("MV", "MV 적용 SQL 측정"):
            mv_run, mv_rows = measure(connection, tagged_sql(materialized, f"{tag}-mv"), binds, repeats)
        stages["mv"] = mv_run
        comparisons["mv"] = compare_rows(reference, mv_rows)
        require_plan(mv_run, "MV 단계")
        report["mv_used"] = bool(access_steps(mv_run, MV_NAME, report["indexes_after"], owner))
        if not all(equivalent(check) for check in comparisons.values()):
            raise ExperimentError("기준선·인덱스·MV 출력이 일치하지 않습니다.")
        if not all(stage["stable"] for stage in stages.values()):
            raise ExperimentError("실험 단계 안에서 반복 결과가 변경되었습니다.")
        if not report["mv_used"]:
            raise ExperimentError("실행계획에서 명시적 MV 접근을 확인할 수 없습니다.")
        if maintenance["mv_rows"] != environment["shape"]["evaluations"]:
            raise ExperimentError("MV 행 수가 평가번호 원건수와 다릅니다.")
        refresh_probe(connection, source, materialized, binds, reference, maintenance)
        if not all(maintenance.get(flag) for flag in REFRESH_CHECKS):
            raise ExperimentError("MV 갱신 또는 복원 후 값이 일치하지 않습니다.")
        with oracle_operation("검증", "원복 후 스키마 무결성과 건수 확인"):
            final_state = prepare(connection, binds["round_id"], need_clean=False)
        report["shape_after"] = final_state["shape"]
        if final_state["shape"] != environment["shape"]:
            raise ExperimentError("실험 전후 데이터 건수가 다릅니다.")
        report["verified"] = True


def public_payload(reports: list[dict]) -> dict:
    runs = []
    for report in reports:
        owner = report.get("schema")
        if report.get("schema_version") != 1 or owner not in PERF_OWNERS or report.get("verified") is not True:
            raise ExperimentError("게시에는 검증을 완료한 성능 스키마 보고서만 사용할 수 있습니다.")
        stages = report["stages"]
        maintenance = report["maintenance"]
        if set(stages) != set(STAGES) or report.get("mv_used") is not True:
            raise ExperimentError("Baseline / Index / MV와 실제 MV 사용 확인이 필요합니다.")
        if any(len(stages[name]["repeats"]) < 10 or not stages[name]["stable"]
               or not has_runtime_plan(stages[name]) for name in STAGES):
            raise ExperimentError("반복 실행 결과와 횟수 조건을 확인하세요.")
        if (not access_steps(stages["baseline"], "프로젝트평가", report["indexes_before"], owner)
                or not access_steps(stages["mv"], MV_NAME, report["indexes_after"], owner)):
            raise ExperimentError("기준선과 MV의 실제 객체 접근을 확인하세요.")
        if any(not equivalent(report["comparisons"][key]) for key in ("index", "mv")) or not all(
            maintenance.get(key) is True for key in REFRESH_CHECKS
        ):
            raise ExperimentError("결과 동일성과 갱신·복원 검증이 필요합니다.")
        environment = report["environment"]
        runs.append({
            "created_at": report["created_at"],
            "oracle_version": environment["oracle_version"],
            "round": environment["round"],
            "shape": environment["shape"],
            "scope": "직원 상세" if report["binds"]["employee_id"] else "전체 직원",
            "index_used": report["index_candidate"]["used"],
            "index_name": INDEX_NAME,
            "mv_name": MV_NAME,
            "stages": [
                {"name": name, "first_ms": stages[name]["first"]["elapsed_ms"],
                 "median_ms": stages[name]["median"]["elapsed_ms"],
                 "buffers": stages[name]["median"]["buffers"], "reads": stages[name]["median"]["reads"],
                 "rows": stages[name]["rows"], "repeats": len(stages[name]["repeats"])}
                for name in STAGES
            ],
            "mv_build_ms": maintenance["mv_build_ms"],
            "mv_refresh_ms": maintenance["refresh_ms"],
            "mv_allocated_bytes": maintenance["mv_allocated_bytes"],
        })
    return {"schema_version": 1, "verified": True, "runs": runs}


def cleanup(connection) -> None:
    with oracle_operation("정리", "실험 인덱스·MV 제거"), connection.cursor() as cursor:
        if fetch(cursor, "SELECT 1 FROM USER_MVIEWS WHERE mview_name=:name", name=MV_NAME):
            cursor.execute(owner_sql("DROP MATERIALIZED VIEW DBPROJECT_PERF.PERF_EVALUATION_AVG_MV"))
        if fetch(cursor, "SELECT 1 FROM USER_INDEXES WHERE index_name=:name", name=INDEX_NAME):
            cursor.execute(owner_sql("DROP INDEX DBPROJECT_PERF.PERF_EVAL_ROUND_EMP_IX"))


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="평가회차 Oracle 성능 실험")
    commands = cli.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="기준선 및 비교 측정")
    mode = run.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true", help="성능 스키마의 인덱스·MV·갱신 검증 허용")
    mode.add_argument("--baseline-only", action="store_true")
    run.add_argument("--round-id", type=int, required=True)
    run.add_argument("--employee-id")
    run.add_argument("--repeats", type=int, default=10)
    run.add_argument("--output", type=Path, default=Path("performance/results/run.json"))
    run.add_argument("--schema", choices=PERF_OWNERS, default=PERF_OWNER)
    reset = commands.add_parser("cleanup", help="성능 스키마의 두 실험 객체 제거")
    reset.add_argument("--apply", required=True, action="store_true")
    reset.add_argument("--schema", choices=PERF_OWNERS, default=PERF_OWNER)
    publish = commands.add_parser("publish", help="검증 완료 보고서의 웹용 요약 게시")
    publish.add_argument("reports", nargs="+", type=Path)
    return cli


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    if args.command == "run" and (
        args.repeats < 10 or not -9999999999 <= args.round_id <= 9999999999
        or (args.employee_id is not None and not re.fullmatch(r"E[0-9]{7}", args.employee_id))
    ):
        cli.error("반복 10회 이상과 유효한 회차번호·직원번호를 입력하세요.")
    report = None
    try:
        if args.command == "publish":
            reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.reports]
            write_json(PUBLIC_FILE, public_payload(reports))
            print("검증된 요약을 frontend/public/performance-results.json에 게시했습니다.")
        elif args.command == "cleanup":
            with connect_perf(args.schema) as connection:
                cleanup(connection)
            print("실험 전용 인덱스와 MV 초기화를 완료했습니다.")
        else:
            if args.schema == LARGE_OWNER and args.output.exists():
                raise ExperimentError("대규모 실험은 기존 파일과 다른 결과 경로를 지정해야 합니다.")
            report = {
                "schema_version": 1, "schema": args.schema, "created_at": datetime.now(timezone.utc).isoformat(),
                "verified": False, "binds": {"round_id": args.round_id, "employee_id": args.employee_id},
                "stages": {}, "comparisons": {}, "maintenance": {},
            }
            with connect_perf(args.schema) as connection:
                benchmark(connection, report["binds"], args.repeats, args.apply, report)
            write_json(args.output, report)
            print("실험 보고서를 저장했습니다. 검증 완료" if report["verified"] else "기준선 단독 보고서를 저장했습니다.")
        return 0
    except (ExperimentError, oracledb.Error, OSError, KeyError, ValueError, TypeError) as exc:
        if isinstance(exc, oracledb.Error):
            exc = OracleOperationError("준비", "Oracle 성능 세션 연결 또는 종료", exc)
        if isinstance(exc, ExperimentError):
            message = str(exc)
        else:
            message = "보고서 형식 또는 파일 경로를 확인하세요."
        print(message, file=sys.stderr)
        if report and (report["stages"] or isinstance(exc, OracleOperationError)):
            report["verified"] = False
            report["error"] = message
            if isinstance(exc, OracleOperationError):
                report["failure"] = exc.diagnostic
            try:
                write_json(args.output, report)
                print("부분 결과를 비공개 보고서에 저장했습니다.", file=sys.stderr)
            except OSError:
                print("부분 보고서를 저장할 수 없습니다.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
