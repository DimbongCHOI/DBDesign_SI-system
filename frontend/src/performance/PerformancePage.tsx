import { useState } from "react";
import RewriteComparison from "./RewriteComparison";
import { count, milliseconds, usePerformanceReport, type Run } from "./report";

const labels = { baseline: "Baseline", index: "Index", mv: "Materialized View" };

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
  const state = usePerformanceReport();
  const [selected, setSelected] = useState("0");
  const showRewrite = selected === "rewrite";
  const runs = state.status === "ready" ? state.report.runs : [];
  const message = state.status === "loading" ? "실험 결과를 불러오는 중입니다." :
    state.status === "empty" ? "아직 실험 결과가 없습니다" : "검증된 실험 결과를 불러올 수 없습니다.";

  return (
    <>
      <section className="panel">
        <h2>실험 선택</h2>
        <div className="search-form"><label>데이터 규모
          <select className={showRewrite ? "performance-select rewrite-selected" : "performance-select"}
            value={selected} onChange={(event) => setSelected(event.target.value)}>
            {!runs.length && <option value="0">기존 성능 실험</option>}
            {runs.map((run, index) => (
              <option key={index} value={index}>
                평가 {count(run.shape.evaluations)}건 · 회차 {run.round.id} · {run.scope}
              </option>
            ))}
            <option value="rewrite">대규모 SQL 재작성 및 인덱스 비교</option>
          </select>
        </label></div>
      </section>
      {showRewrite ? <RewriteComparison /> : state.status === "ready" ?
        <Comparison run={state.report.runs[Number(selected)]} /> :
        <section className="panel"><h2>평가 쿼리 성능</h2><p className="panel-message" role="status">{message}</p></section>}
    </>
  );
}
