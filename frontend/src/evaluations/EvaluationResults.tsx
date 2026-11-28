import { evaluationTypes, type EmployeeScore, type EvaluationRound, type RoundScores,
  type RoundWeights, type ScoreDetail, type ScoreStatus } from "./types";

const statusLabels: Record<ScoreStatus, string> = {
  scored: "산정",
  no_evaluation: "미평가",
  no_items: "산정불가 · 평점 미등록",
  self_only: "산정불가 · 자기평가만",
  zero_weight: "산정불가 · 가중치 0",
};

function displayScore(score: string | null) {
  if (score === null) return "—";
  const [whole, fraction = ""] = score.split(".");
  return `${whole}.${fraction.padEnd(2, "0")}`;
}

export function RoundStatus({ round }: { round: EvaluationRound }) {
  return <strong className={round.confirmed ? "evaluation-status" : "evaluation-status is-draft"}>
    {round.confirmed ? "확정" : "미확정 · 참고용 점수"}
  </strong>;
}

export function WeightsPanel({ result }: { result: RoundWeights }) {
  return (
    <section className="panel" aria-labelledby="evaluation-weights">
      <h2 id="evaluation-weights">회차 가중치</h2>
      <dl className="evaluation-weights">
        {result.weights.map((item) => (
          <div key={item.evaluation_type}>
            <dt>{item.evaluation_type}</dt><dd>{item.weight === null ? "미설정" : `${item.weight}%`}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function ScoresPanel({ result, selected, busy, onDetail }: {
  result: RoundScores;
  selected: string | undefined;
  busy: boolean;
  onDetail: (employee: EmployeeScore) => void;
}) {
  return (
    <section className="panel" aria-labelledby="evaluation-scores">
      <h2 id="evaluation-scores">직원별 종합점수 ({result.scores.length}명)</h2>
      {result.scores.length === 0 ?
        <p className="panel-message" role="status">조회할 직원이 없습니다.</p> :
        <div className="table-scroll evaluation-score-scroll" tabIndex={0} role="region" aria-labelledby="evaluation-scores">
          <table className="evaluation-table">
            <thead><tr>
              <th scope="col">직원번호</th><th scope="col">직원명</th>
              {evaluationTypes.map((kind) => <th key={kind} scope="col">{kind}평가 평균</th>)}
              <th scope="col">산입 가중치</th><th scope="col">종합점수</th><th scope="col">산정 상태</th><th scope="col">상세</th>
            </tr></thead>
            <tbody>{result.scores.map((employee) => {
              const averages = new Map(employee.type_scores.map((item) => [item.evaluation_type, item.average_score]));
              return (
                <tr key={employee.employee_id} className={selected === employee.employee_id ? "selected-row" : undefined}>
                  <td>{employee.employee_id}</td><td>{employee.employee_name}</td>
                  {evaluationTypes.map((kind) => {
                    const average = averages.get(kind) ?? "—";
                    return <td key={kind}><span className="evaluation-average" title={average}>{average}</span></td>;
                  })}
                  <td>{employee.effective_weight}</td><td><strong>{displayScore(employee.display_score)}</strong></td>
                  <td>{statusLabels[employee.score_status]}</td>
                  <td><button type="button" className="table-button" aria-label={`${employee.employee_id} 상세보기`}
                    disabled={busy} onClick={() => onDetail(employee)}>상세보기</button></td>
                </tr>
              );
            })}</tbody>
          </table>
        </div>}
    </section>
  );
}

export function DetailPanel({ detail }: { detail: ScoreDetail }) {
  const { employee, round } = detail;
  return (
    <section className="panel" aria-labelledby="evaluation-detail">
      <h2 id="evaluation-detail">직원별 평가 상세 · {employee.employee_name} ({employee.employee_id})</h2>
      <dl className="details evaluation-details">
        <dt>평가회차</dt><dd>{round.year}년 {round.half} <RoundStatus round={round} /></dd>
        <dt>미수신 평가유형</dt><dd>{detail.missing_types.join(", ") || "없음"}</dd>
        <dt>유효 가중치 합계</dt><dd>{employee.effective_weight}</dd>
        <dt>계산식</dt><dd>{detail.formula}
          {employee.score !== null && <div className="evaluation-number">
            {employee.weighted_sum} ÷ {employee.effective_weight} ≈ {displayScore(employee.display_score)}점
          </div>}
        </dd>
        <dt>종합점수</dt><dd>
          {employee.display_score === null ? statusLabels[employee.score_status] : <strong>{displayScore(employee.display_score)}점</strong>}
          {detail.reason && <div>{detail.reason}</div>}
        </dd>
      </dl>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="평가 유형별 계산 근거">
        <table className="evaluation-table evaluation-breakdown">
          <thead><tr>
            <th scope="col">평가유형</th><th scope="col">평균</th><th scope="col">평가건수</th>
            <th scope="col">평점 있는 평가건수</th><th scope="col">항목 평점 건수</th>
            <th scope="col">회차 가중치</th><th scope="col">적용 가중치</th>
          </tr></thead>
          <tbody>{employee.type_scores.map((item) => (
            <tr key={item.evaluation_type}>
              <th scope="row">{item.evaluation_type}</th>
              <td className="evaluation-number">{item.average_score ?? "—"}</td>
              <td>{item.evaluation_count}</td><td>{item.scored_evaluation_count}</td><td>{item.item_count}</td>
              <td>{item.base_weight ?? "—"}</td><td>{item.applied_weight ?? "—"}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}
