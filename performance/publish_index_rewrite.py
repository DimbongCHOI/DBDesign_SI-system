"""Publish a verified SQL rewrite report without connecting to Oracle."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "performance/results"
PUBLIC = ROOT / "frontend/public"
STAGES = {
    "A": ("original", False),
    "B": ("original", True),
    "C": ("optimized", False),
    "D": ("optimized", True),
    "E": ("or_only", False),
    "F": ("or_only", True),
}
INDEX = "PERF_EVAL_ROUND_EMP_IX"


def publish() -> None:
    report = json.loads((RESULTS / "index_rewrite.json").read_bytes())
    integrity = json.loads((RESULTS / "index_rewrite_integrity.json").read_bytes())
    if report["verified"] is not True or integrity["verified"] is not True:
        raise ValueError("검증을 완료한 재작성 실험만 게시할 수 있습니다.")
    if report["comparisons"] != integrity["comparisons"] or integrity["source_input_and_stats_preserved"] is not True:
        raise ValueError("두 결과 파일의 동일성 검증과 입력·통계 보존 상태를 확인하세요.")
    if set(report["stages"]) != set(STAGES) or set(report["comparisons"]) != set(STAGES):
        raise ValueError("A~F 단계의 측정 및 검증 결과가 필요합니다.")

    stages = []
    plans = {}
    for name, (variant, installed) in STAGES.items():
        stage = report["stages"][name]
        check = report["comparisons"][name]
        if (stage["variant"] != variant or stage["index_installed"] is not installed
                or len(stage["repeats"]) < 10 or stage["stable"] is not True
                or not check["reference_rows"] == check["candidate_rows"] == stage["rows"]
                or check["only_baseline"] != 0 or check["only_candidate"] != 0
                or not all(check[key] is True for key in ("same_multiset", "same_order", "unique_keys"))):
            raise ValueError(f"{name} 단계의 실험 조건과 결과 동일성을 확인하세요.")

        suffix = "index" if installed else "baseline"
        filename = f"index_rewrite_{variant}_{suffix}_plan.txt"
        raw = (RESULTS / filename).read_bytes()
        if raw.decode("utf-8").replace("\r\n", "\n").rstrip("\n") != stage["last_plan"].rstrip("\n"):
            raise ValueError(f"{name} 단계의 실행계획 TXT가 기록된 마지막 실행계획과 다릅니다.")
        plans[filename] = raw
        operations = [operation for operation in stage["last_operations"] if operation["starts"]]
        evaluation_access = next(
            operation for operation in operations
            if operation["operation"] == "TABLE ACCESS" and operation["object"] == "프로젝트평가"
        )
        index_used = any(
            step["object"] == INDEX and step["operation"] == "INDEX" and step["options"] == "RANGE SCAN"
            for step in operations
        )
        if index_used != bool(stage["candidate_access"]):
            raise ValueError(f"{name} 단계의 인덱스 접근 기록이 실행계획과 다릅니다.")
        final_sample = stage["repeats"][-1]
        stages.append({
            "name": name,
            "first_ms": stage["first"]["elapsed_ms"],
            "median_ms": stage["median"]["elapsed_ms"],
            "buffers": stage["median"]["buffers"],
            "reads": stage["median"]["reads"],
            "rows": stage["rows"],
            "repeats": len(stage["repeats"]),
            "index_installed": installed,
            "index_used": index_used,
            "evaluation_access": f'{evaluation_access["operation"]} {evaluation_access["options"]}',
            "temp_table_transformation": any(op["operation"] == "TEMP TABLE TRANSFORMATION" for op in operations),
            "sql_id": final_sample["sql_id"],
            "plan_hash": final_sample["plan_hash"],
            "plan_file": filename,
        })

    environment = report["environment"]
    payload = {
        "schema_version": 1,
        "verified": True,
        "schema": report["schema"],
        "oracle_version": environment["oracle_version"],
        "round": environment["round"],
        "shape": environment["shape"],
        "employee_id": report["binds"]["employee_id"],
        "index_name": INDEX,
        "stages": stages,
        "integrity": {
            "comparisons": integrity["comparisons"],
            "employee_count": integrity["actual_roster"]["employees"],
            "employee_rows": integrity["actual_roster"]["rows"],
            "scoring_cases_verified": all(case["identical"] for case in integrity["oracle_score_fixtures"].values()),
        },
    }
    target = PUBLIC / "performance-rewrite-plans"
    target.mkdir(exist_ok=True)
    for filename, raw in plans.items():
        (target / filename).write_bytes(raw)
    (PUBLIC / "performance-rewrite-results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    publish()
