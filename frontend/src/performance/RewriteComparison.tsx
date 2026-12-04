import { count, isMetric, isObject, isOptionalMetric, milliseconds, useStaticPerformanceReport } from "./report";

const stageLabels = {
  A: "기존 SQL",
  B: "기존 SQL + Index",
  C: "개선 SQL",
  D: "개선 SQL + Index",
  E: "선택적 OR 제거",
  F: "선택적 OR 제거 + Index",
};
type StageName = keyof typeof stageLabels;
const stageNames = Object.keys(stageLabels) as StageName[];

type Stage = {
  name: StageName; first_ms: number; median_ms: number; buffers: number | null; reads: number | null;
  rows: number; repeats: number; index_installed: boolean; index_used: boolean;
  evaluation_access: string; temp_table_transformation: boolean;
  sql_id: string; plan_hash: number; plan_file: string;
};
type Check = {
  reference_rows: number; candidate_rows: number; only_baseline: number; only_candidate: number;
  same_multiset: boolean; same_order: boolean; unique_keys: boolean;
};
type RewriteReport = {
  schema: string; oracle_version: string; employee_id: string; index_name: string;
  round: { id: number; year: number; half: string };
  shape: { employees: number; rounds: number; evaluations: number; items: number;
    round_evaluations: number; round_items: number };
  stages: Stage[];
  integrity: {
    comparisons: Record<StageName, Check>; employee_count: number; employee_rows: number;
    scoring_cases_verified: boolean;
  };
};

function isStage(value: unknown, index: number): value is Stage {
  return isObject(value) && value.name === stageNames[index]
    && isMetric(value.first_ms) && isMetric(value.median_ms) && isMetric(value.rows)
    && isMetric(value.repeats) && value.repeats >= 10 && isMetric(value.plan_hash)
    && isOptionalMetric(value.buffers) && isOptionalMetric(value.reads)
    && typeof value.index_installed === "boolean" && typeof value.index_used === "boolean"
    && typeof value.temp_table_transformation === "boolean" && typeof value.evaluation_access === "string"
    && typeof value.sql_id === "string" && typeof value.plan_file === "string"
    && /^index_rewrite_(original|optimized|or_only)_(baseline|index)_plan\.txt$/.test(value.plan_file);
}

function isCheck(value: unknown) {
  return isObject(value) && isMetric(value.reference_rows) && value.reference_rows === value.candidate_rows
    && value.only_baseline === 0 && value.only_candidate === 0 && value.same_multiset === true
    && value.same_order === true && value.unique_keys === true;
}

function isRewriteReport(value: unknown): value is RewriteReport {
  if (!isObject(value) || value.schema_version !== 1 || value.verified !== true
    || !isObject(value.round) || !isObject(value.shape) || !isObject(value.integrity)) return false;
  const { round, shape, integrity } = value;
  const comparisons = integrity.comparisons;
  return typeof value.schema === "string" && typeof value.oracle_version === "string"
    && typeof value.employee_id === "string" && typeof value.index_name === "string"
    && isMetric(round.id) && isMetric(round.year) && typeof round.half === "string"
    && ["employees", "rounds", "evaluations", "items", "round_evaluations", "round_items"].every((key) => isMetric(shape[key]))
    && Array.isArray(value.stages) && value.stages.length === stageNames.length && value.stages.every(isStage)
    && isObject(comparisons) && stageNames.every((name) => isCheck(comparisons[name]))
    && isMetric(integrity.employee_count) && isMetric(integrity.employee_rows)
    && typeof integrity.scoring_cases_verified === "boolean";
}

const effects = [
  { from: "A", to: "C", label: "SQL 재작성" },
  { from: "C", to: "D", label: "개선 SQL에 인덱스 적용" },
  { from: "A", to: "D", label: "SQL 재작성과 인덱스 결합" },
  { from: "E", to: "F", label: "선택적 OR 제거 후 인덱스 적용" },
] as const;

const rate = new Intl.NumberFormat("ko-KR", { style: "percent", maximumFractionDigits: 1 });

function change(before: number | null, after: number | null, format: (value: number) => string) {
  if (before === null || after === null) return "측정 불가";
  const difference = before - after;
  const percent = before > 0 && difference !== 0
    ? ` (${rate.format(Math.abs(difference) / before)} ${difference > 0 ? "감소" : "증가"})` : "";
  return `${format(before)} → ${format(after)}${percent}`;
}

function RewriteChart({ stages, metric, title }: {
  stages: Stage[]; metric: "median_ms" | "buffers"; title: string;
}) {
  const max = Math.max(...stages.map((stage) => stage[metric] ?? 0));
  return (
    <section className="panel" aria-labelledby={`rewrite-chart-${metric}`}>
      <h2 id={`rewrite-chart-${metric}`}>{title}</h2>
      <ul className="performance-chart rewrite-chart">
        {stages.map((stage) => {
          const value = stage[metric];
          return (
            <li className={`performance-bar${stage.index_used ? " index" : ""}`} key={stage.name}
              aria-label={`${stage.name}단계 ${stageLabels[stage.name]}`}>
              <span>{stage.name}</span>
              <span className="performance-track" aria-hidden="true">
                <span style={{ width: `${max > 0 ? (value ?? 0) / max * 100 : 0}%` }} />
              </span>
              <strong>{metric === "median_ms" && value !== null ? milliseconds(value) : count(value)}</strong>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function RewriteResults({ report }: { report: RewriteReport }) {
  const stages = Object.fromEntries(report.stages.map((stage) => [stage.name, stage])) as Record<StageName, Stage>;
  const { round, shape, integrity } = report;
  return (
    <>
      <section className="panel" aria-labelledby="rewrite-environment">
        <h2 id="rewrite-environment">실험 환경</h2>
        <dl className="details">
          <dt>Oracle / 스키마</dt><dd>{report.oracle_version} · <code>{report.schema}</code></dd>
          <dt>조회 범위</dt><dd>{round.year}년 {round.half} · 회차 {round.id} · 직원 {report.employee_id}</dd>
          <dt>데이터 규모</dt><dd>직원 {count(shape.employees)}명 · 회차 {count(shape.rounds)}개 · 평가 {count(shape.evaluations)}건 · 평가항목 {count(shape.items)}건</dd>
          <dt>선택 회차</dt><dd>평가 {count(shape.round_evaluations)}건 · 평가항목 {count(shape.round_items)}건</dd>
          <dt>측정 방식</dt><dd>최초 1회와 반복 {stages.A.repeats}회 · 저장된 Oracle 실측 결과</dd>
        </dl>
      </section>
      <section className="panel" aria-labelledby="rewrite-comparison">
        <h2 id="rewrite-comparison">단계별 실행 결과</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="rewrite-comparison">
          <table className="performance-table rewrite-stage-table">
            <thead><tr>
              <th scope="col">단계</th><th scope="col">SQL 구조</th><th scope="col">최초 실행</th><th scope="col">반복 중앙값</th>
              <th scope="col">Buffers</th><th scope="col">Reads</th><th scope="col">반환 행</th><th scope="col">인덱스 사용</th>
            </tr></thead>
            <tbody>{report.stages.map((stage) => <tr key={stage.name}>
              <th scope="row">{stage.name}</th><td>{stageLabels[stage.name]}</td>
              <td>{milliseconds(stage.first_ms)}</td><td>{milliseconds(stage.median_ms)}</td>
              <td>{count(stage.buffers)}</td><td>{count(stage.reads)}</td><td>{count(stage.rows)}</td>
              <td>{stage.index_installed ? stage.index_used ? "사용" : "미사용" : "미설치"}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      <div className="rewrite-charts">
        <RewriteChart stages={report.stages} metric="median_ms" title="반복 실행시간 중앙값" />
        <RewriteChart stages={report.stages} metric="buffers" title="Buffers 중앙값" />
      </div>
      <section className="panel" aria-labelledby="rewrite-effects">
        <h2 id="rewrite-effects">SQL 재작성 및 인덱스 적용 효과</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="rewrite-effects">
          <table className="performance-table">
            <thead><tr><th scope="col">비교</th><th scope="col">반복 중앙값</th><th scope="col">Buffers</th></tr></thead>
            <tbody>{effects.map(({ from, to, label }) => <tr key={label}>
              <th scope="row">{from} → {to} · {label}</th>
              <td>{change(stages[from].median_ms, stages[to].median_ms, milliseconds)}</td>
              <td>{change(stages[from].buffers, stages[to].buffers, count)}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      <section className="panel" aria-labelledby="rewrite-plan">
        <h2 id="rewrite-plan">Oracle 실제 실행계획</h2>
        <dl className="details">
          <dt>기존 SQL · B</dt><dd>인덱스 설치 후에도 프로젝트평가에 <code>{stages.B.evaluation_access}</code> 사용</dd>
          <dt>개선 SQL · D</dt><dd>힌트 없이 <code>INDEX RANGE SCAN</code>으로 <code>{report.index_name}</code> 사용 ·
            프로젝트평가 <code>{stages.D.evaluation_access}</code></dd>
          <dt>선택적 OR 제거 · F</dt><dd><code>TEMP TABLE TRANSFORMATION</code>이 남아 있어도 후보 인덱스를 사용</dd>
        </dl>
        <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="rewrite-plan">
          <table className="performance-table">
            <thead><tr>
              <th scope="col">단계</th><th scope="col">프로젝트평가 접근</th><th scope="col">CTE 구체화</th>
              <th scope="col">SQL ID</th><th scope="col">Plan Hash</th><th scope="col">원본 계획</th>
            </tr></thead>
            <tbody>{report.stages.map((stage) => <tr key={stage.name}>
              <th scope="row">{stage.name}</th><td><code>{stage.evaluation_access}</code></td>
              <td>{stage.temp_table_transformation ? "있음" : "없음"}</td>
              <td><code>{stage.sql_id}</code></td><td>{stage.plan_hash}</td>
              <td><a href={`${import.meta.env.BASE_URL}performance-rewrite-plans/${stage.plan_file}`} target="_blank" rel="noreferrer"
                aria-label={`${stage.name} 단계 Oracle 실행계획 TXT`}>TXT 열기</a></td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      <section className="panel" aria-labelledby="rewrite-integrity">
        <h2 id="rewrite-integrity">결과 동일성 검증</h2>
        <dl className="details">
          <dt>A~F 조회 결과</dt><dd><strong>PASS</strong> · 전체 컬럼 값·중복·정렬·행 키 일치 · 단계별 {stages.A.repeats}회 안정성 확인</dd>
          <dt>양방향 차집합</dt><dd>단계별 기준선에만 있는 행 {count(integrity.comparisons.A.only_baseline)}건 · 비교 단계에만 있는 행 {count(integrity.comparisons.A.only_candidate)}건</dd>
          <dt>직원 단위 대조</dt><dd>직원 {count(integrity.employee_count)}명 · 결과 {count(integrity.employee_rows)}행 일치</dd>
          <dt>평가 계산 규칙</dt><dd>{integrity.scoring_cases_verified ? "PASS" : "확인 불가"} · 누락 평가 재가중, 자기평가만 있는 경우, 평가항목 없음, 평가 없음, 가중치 0</dd>
        </dl>
      </section>
    </>
  );
}

export default function RewriteComparison() {
  const state = useStaticPerformanceReport("performance-rewrite-results.json", isRewriteReport);
  if (state.status === "ready") return <RewriteResults report={state.report} />;
  const message = state.status === "loading" ? "재작성 실험 결과를 불러오는 중입니다." :
    state.status === "empty" ? "게시된 재작성 실험 결과가 없습니다." : "검증된 재작성 실험 결과를 불러올 수 없습니다.";
  return <section className="panel"><h2>SQL 재작성 및 인덱스 비교</h2><p className="panel-message" role="status">{message}</p></section>;
}
