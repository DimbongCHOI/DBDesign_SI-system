import { useEffect, useState } from "react";

const stages = ["baseline", "index", "mv"] as const;
const labels = { baseline: "Baseline", index: "Index", mv: "Materialized View" };

type Stage = {
  name: typeof stages[number]; first_ms: number; median_ms: number;
  buffers: number | null; reads: number | null; rows: number; repeats: number;
};
type Run = {
  created_at: string; oracle_version: string; scope: string; index_used: boolean | null;
  round: { id: number; year: number; half: string };
  shape: { employees: number; rounds: number; evaluations: number; items: number;
    round_evaluations: number; round_items: number };
  index_name: string; mv_name: string; stages: Stage[];
  mv_build_ms: number; mv_refresh_ms: number; mv_allocated_bytes: number | null;
};
type Report = { schema_version: 1; verified: true; runs: Run[] };
type LoadState = { status: "loading" | "empty" | "error" } | { status: "ready"; report: Report };

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
const isMetric = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && value >= 0;
const isOptionalMetric = (value: unknown) => value === null || isMetric(value);

function isRun(value: unknown): value is Run {
  if (!isObject(value) || !isObject(value.round) || !isObject(value.shape) || !Array.isArray(value.stages)) return false;
  const round = value.round;
  const shape = value.shape;
  return typeof value.created_at === "string" && typeof value.oracle_version === "string"
    && typeof value.scope === "string" && typeof value.index_name === "string" && typeof value.mv_name === "string"
    && (value.index_used === null || typeof value.index_used === "boolean")
    && typeof round.id === "number" && typeof round.year === "number" && typeof round.half === "string"
    && ["employees", "rounds", "evaluations", "items", "round_evaluations", "round_items"].every((key) => isMetric(shape[key]))
    && isMetric(value.mv_build_ms) && isMetric(value.mv_refresh_ms) && isOptionalMetric(value.mv_allocated_bytes)
    && value.stages.length === stages.length && value.stages.every((stage, index) =>
      isObject(stage) && stage.name === stages[index] && isMetric(stage.first_ms) && isMetric(stage.median_ms)
        && isOptionalMetric(stage.buffers) && isOptionalMetric(stage.reads)
        && isMetric(stage.rows) && isMetric(stage.repeats) && stage.repeats >= 10);
}

function verifiedReport(value: unknown): value is Report {
  return isObject(value) && value.schema_version === 1 && value.verified === true
    && Array.isArray(value.runs) && value.runs.every(isRun);
}

const countFormat = new Intl.NumberFormat("ko-KR");
const timeFormat = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const count = (value: number | null) => value === null ? "측정 불가" : countFormat.format(value);
const milliseconds = (value: number) => timeFormat.format(value) + " ms";

function Comparison({ run }: { run: Run }) {
  const max = Math.max(...run.stages.map((stage) => stage.median_ms));
  return (
    <>
      <section className="panel" aria-labelledby="performance-environment">
        <h2 id="performance-environment">실험 환경</h2>
        <dl className="details">
          <dt>Oracle 버전</dt><dd>{run.oracle_version}</dd>
          <dt>조회 범위</dt><dd>{run.round.year}년 {run.round.half} · 회차 {run.round.id} · {run.scope}</dd>
          <dt>데이터 규모</dt><dd>
            직원 {count(run.shape.employees)}명 · 회차 {count(run.shape.rounds)}개 ·
            전체 평가 {count(run.shape.evaluations)}건 · 전체 항목 {count(run.shape.items)}건
          </dd>
          <dt>선택 회차</dt><dd>평가 {count(run.shape.round_evaluations)}건 · 항목 {count(run.shape.round_items)}건</dd>
          <dt>결과 검증</dt><dd>세 단계의 전체 컬럼·중복·정렬 일치 · MV 갱신과 복원 확인</dd>
        </dl>
      </section>
      <section className="panel" aria-labelledby="performance-comparison">
        <h2 id="performance-comparison">실행 결과 비교</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="performance-comparison">
          <table className="performance-table">
            <thead><tr>
              <th scope="col">단계</th><th scope="col">최초 실행</th><th scope="col">반복 중앙값</th>
              <th scope="col">Buffers 중앙값</th><th scope="col">Reads 중앙값</th>
              <th scope="col">반환 행</th><th scope="col">반복</th>
            </tr></thead>
            <tbody>{run.stages.map((stage) => <tr key={stage.name}>
              <th scope="row">{labels[stage.name]}</th>
              <td>{milliseconds(stage.first_ms)}</td><td>{milliseconds(stage.median_ms)}</td>
              <td>{count(stage.buffers)}</td><td>{count(stage.reads)}</td>
              <td>{count(stage.rows)}</td><td>{stage.repeats}회</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      <section className="panel" aria-labelledby="performance-time">
        <h2 id="performance-time">반복 실행시간 중앙값</h2>
        <ul className="performance-chart">
          {run.stages.map((stage) => <li className={`performance-bar ${stage.name}`} key={stage.name}>
            <span>{labels[stage.name]}</span>
            <span className="performance-track" aria-hidden="true">
              <span style={{ width: `${max > 0 ? stage.median_ms / max * 100 : 0}%` }} />
            </span>
            <strong>{milliseconds(stage.median_ms)}</strong>
          </li>)}
        </ul>
      </section>
      <section className="panel" aria-labelledby="performance-mv">
        <h2 id="performance-mv">실행계획 및 MV 비용</h2>
        <dl className="details">
          <dt>후보 인덱스</dt><dd>{run.index_name} · {run.index_used === null ? "경로 확인 불가" :
            run.index_used ? "실행계획에서 사용 확인" : "실행계획에서 미사용"}</dd>
          <dt>Materialized View</dt><dd>{run.mv_name} · 실행계획에서 사용 확인</dd>
          <dt>생성 / 전체 갱신</dt><dd>{milliseconds(run.mv_build_ms)} / {milliseconds(run.mv_refresh_ms)}</dd>
          <dt>할당 공간</dt><dd>{run.mv_allocated_bytes === null ? "측정 불가" : `${count(run.mv_allocated_bytes)} bytes`}</dd>
        </dl>
      </section>
    </>
  );
}

export default function PerformancePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [selected, setSelected] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(import.meta.env.BASE_URL + "performance-results.json", {
          signal: controller.signal, cache: "no-cache",
        });
        if (response.status === 404 || (response.ok && response.headers.get("Content-Type")?.includes("text/html"))) {
          setState({ status: "empty" });
          return;
        }
        if (!response.ok) throw new Error("Report request failed");
        const data: unknown = await response.json();
        if (!verifiedReport(data)) throw new Error("Report validation failed");
        setState(data.runs.length === 0 ? { status: "empty" } : { status: "ready", report: data });
      } catch {
        if (!controller.signal.aborted) setState({ status: "error" });
      }
    }
    void load();
    return () => controller.abort();
  }, []);

  if (state.status !== "ready") {
    const message = state.status === "loading" ? "실험 결과를 불러오는 중입니다." :
      state.status === "empty" ? "아직 실험 결과가 없습니다" : "검증된 실험 결과를 불러올 수 없습니다.";
    return <section className="panel"><h2>평가 쿼리 성능</h2><p className="panel-message" role="status">{message}</p></section>;
  }

  return (
    <>
      {state.report.runs.length > 1 && <section className="panel">
        <h2>실험 선택</h2>
        <div className="search-form"><label>데이터 규모
          <select className="performance-select" value={selected} onChange={(event) => setSelected(Number(event.target.value))}>
            {state.report.runs.map((run, index) => (
              <option key={index} value={index}>
                평가 {count(run.shape.evaluations)}건 · 회차 {run.round.id} · {run.scope}
              </option>
            ))}
          </select>
        </label></div>
      </section>}
      <Comparison run={state.report.runs[selected]} />
    </>
  );
}
