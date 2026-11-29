import { useEffect, useRef, useState, type FormEvent } from "react";
import { DemoAccess } from "../demo/DemoSession";
import { api, ApiError } from "../staffing/api";
import { DetailPanel, RoundStatus, ScoresPanel, WeightsPanel } from "./EvaluationResults";
import type { EmployeeScore, EvaluationRound, RoundScores, RoundWeights, ScoreDetail } from "./types";

const roundsPath = "/evaluations/rounds";

function ErrorMessage({ error }: { error: unknown }) {
  const status = error instanceof ApiError ? error.status : 0;
  const label = status === 401 ? "인증 실패" : status === 403 ? "권한 부족" :
    status === 404 ? "조회 결과 없음" : "조회 오류";
  return <p className="staffing-feedback staffing-error" role="alert">
    <strong>{label}</strong> {error instanceof ApiError ? error.message : "서버에 연결할 수 없습니다."}
  </p>;
}

function EvaluationWorkspace({ token, rounds }: {
  token: string; rounds: EvaluationRound[];
}) {
  const [year, setYear] = useState(rounds[0]?.year ?? 0);
  const [roundId, setRoundId] = useState(rounds[0]?.round_id ?? 0);
  const [results, setResults] = useState<{ weights: RoundWeights; scores: RoundScores } | null>(null);
  const [detail, setDetail] = useState<ScoreDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState("");
  const pending = useRef(false);
  const yearly = rounds.filter((round) => round.year === year);
  const selected = rounds.find((round) => round.round_id === roundId);

  function selectRound(id: number) {
    setRoundId(id);
    setResults(null);
    setDetail(null);
    setError(null);
  }

  async function perform(message: string, action: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    setLoading(message);
    setError(null);
    try {
      await action();
    } catch (failure) {
      setError(failure);
    } finally {
      pending.current = false;
      setLoading("");
    }
  }

  function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    void perform("종합점수를 조회하는 중입니다.", async () => {
      setResults(null);
      setDetail(null);
      const path = `${roundsPath}/${selected.round_id}`;
      const [weights, scores] = await Promise.all([
        api<RoundWeights>(path + "/weights", token),
        api<RoundScores>(path + "/scores", token),
      ]);
      setResults({ weights, scores });
    });
  }

  function lookupDetail(employee: EmployeeScore) {
    if (!results) return;
    void perform("직원별 평가 상세를 조회하는 중입니다.", async () => {
      setDetail(null);
      const path = `${roundsPath}/${results.scores.round.round_id}/scores/${encodeURIComponent(employee.employee_id)}`;
      setDetail(await api<ScoreDetail>(path, token));
    });
  }

  return (
    <>
      <section className="panel search-panel" aria-labelledby="evaluation-search">
        <h2 id="evaluation-search">검색 조건</h2>
        {rounds.length === 0 ? <p className="panel-message" role="status">등록된 평가회차가 없습니다.</p> :
          <form className="search-form" onSubmit={lookup}>
            <label>평가연도
              <select value={year} disabled={Boolean(loading)} onChange={(event) => {
                const nextYear = Number(event.target.value);
                setYear(nextYear);
                selectRound(rounds.find((round) => round.year === nextYear)?.round_id ?? 0);
              }}>
                {[...new Set(rounds.map((round) => round.year))].map((item) => <option key={item}>{item}</option>)}
              </select>
            </label>
            <label>평가회차
              <select value={roundId} disabled={Boolean(loading)} onChange={(event) => selectRound(Number(event.target.value))}>
                {yearly.map((round) => <option key={round.round_id} value={round.round_id}>{round.half}</option>)}
              </select>
            </label>
            <button type="submit" disabled={Boolean(loading) || !selected}>조회</button>
            {selected && <RoundStatus round={results?.scores.round ?? selected} />}
          </form>}
      </section>

      {loading && <p className="staffing-feedback" role="status">{loading}</p>}
      {error !== null && <ErrorMessage error={error} />}
      {results && <>
        <WeightsPanel result={results.weights} />
        <ScoresPanel result={results.scores} selected={detail?.employee.employee_id} busy={Boolean(loading)} onDetail={lookupDetail} />
      </>}
      {detail && <DetailPanel detail={detail} />}
    </>
  );
}

function EvaluationLookup({ token }: { token: string }) {
  const [rounds, setRounds] = useState<EvaluationRound[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api<EvaluationRound[]>(roundsPath, token, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setRounds(data); })
      .catch((failure: unknown) => { if (!controller.signal.aborted) setError(failure); });
    return () => controller.abort();
  }, [revision, token]);

  if (error !== null) return <section className="panel">
    <ErrorMessage error={error} />
    <button type="button" className="secondary-button" onClick={() => {
      setError(null);
      setRevision((value) => value + 1);
    }}>회차 다시 조회</button>
  </section>;
  if (!rounds) return <p className="panel-message" role="status">평가회차를 조회하는 중입니다.</p>;
  return <EvaluationWorkspace token={token} rounds={rounds} />;
}

export default function EvaluationPage() {
  return <DemoAccess title="평가 관리 시연 로그인" requiredRole="manager">
    {({ token }) => <EvaluationLookup token={token} />}
  </DemoAccess>;
}
