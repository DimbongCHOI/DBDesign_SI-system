import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, type Actor } from "../staffing/api";

type AssignmentRow = {
  assignment_id: number;
  project_id: string;
  project_name: string;
  employee_id: string;
  employee_name: string;
  job_name: string;
  rate: number;
  start_date: string;
  end_date: string | null;
};

type AssignmentResult = {
  reference_date: string;
  project_name: string | null;
  count: number;
  rows: AssignmentRow[];
};

type SearchState = { status: "idle" | "loading" } |
  { status: "ready"; result: AssignmentResult } | { status: "error"; error: unknown };

const columns = ["프로젝트번호", "프로젝트명", "직원번호", "직원명", "직무", "투입률", "투입시작일", "투입종료일"];

function browserToday() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function formatDate(value: string) {
  const [day, time] = value.split("T");
  return time && time !== "00:00:00" ? `${day} ${time}` : day;
}

function ErrorMessage({ error }: { error: unknown }) {
  const status = error instanceof ApiError ? error.status : 0;
  const label = status === 401 ? "인증 실패" : status === 403 ? "권한 부족" :
    status === 422 ? "검색 조건 확인" : status === 503 ? "시연 서비스 이용 불가" : "조회 오류";
  const message = error instanceof ApiError ? error.message : "서버에 연결할 수 없습니다.";
  return <p className="staffing-feedback staffing-error" role="alert"><strong>{label}</strong> {message}</p>;
}

function ResultTable({ result }: { result: AssignmentResult }) {
  if (result.rows.length === 0) {
    return <p className="panel-message" role="status">조건에 맞는 투입 기록이 없습니다.</p>;
  }
  return (
    <div className="table-scroll" role="region" aria-labelledby="assignment-result-heading" tabIndex={0}>
      <table className="result-table">
        <thead><tr>{columns.map((column) => <th scope="col" key={column}>{column}</th>)}</tr></thead>
        <tbody>{result.rows.map((row) => (
          <tr key={row.assignment_id}>
            <td>{row.project_id}</td><td>{row.project_name}</td>
            <td>{row.employee_id}</td><td>{row.employee_name}</td>
            <td>{row.job_name}</td><td>{row.rate}%</td><td>{formatDate(row.start_date)}</td>
            <td>{row.end_date === null ? "미종료" : formatDate(row.end_date)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function Lookup({ actor, token, onLogout }: { actor: Actor; token: string; onLogout: () => void }) {
  const [referenceDate, setReferenceDate] = useState(browserToday);
  const [projectName, setProjectName] = useState("");
  const [state, setState] = useState<SearchState>({ status: "idle" });
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!referenceDate || pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setState({ status: "loading" });
    const query = new URLSearchParams({ reference_date: referenceDate });
    if (projectName.trim()) query.set("project_name", projectName.trim());
    try {
      const result = await api<AssignmentResult>(`/assignments?${query}`, token, { signal: controller.signal });
      if (!controller.signal.aborted) setState({ status: "ready", result });
    } catch (error) {
      if (!controller.signal.aborted) setState({ status: "error", error });
    } finally {
      pending.current = null;
    }
  }

  const loading = state.status === "loading";
  return (
    <>
      <div className="staffing-toolbar">
        <strong>경영관리직원 · {actor.employee_id}</strong>
        <button type="button" className="secondary-button" onClick={onLogout}>로그아웃</button>
      </div>
      <section className="panel search-panel" aria-labelledby="assignment-search-heading">
        <h2 id="assignment-search-heading">검색 조건</h2>
        <form className="search-form" onSubmit={lookup}>
          <label>기준일 <input type="date" name="referenceDate" value={referenceDate}
            required disabled={loading} onChange={(event) => {
              setReferenceDate(event.target.value);
              setState({ status: "idle" });
            }} /></label>
          <label>프로젝트명 <input type="search" name="projectName" className="project-input"
            maxLength={200} value={projectName} disabled={loading} onChange={(event) => {
              setProjectName(event.target.value);
              setState({ status: "idle" });
            }} /></label>
          <button type="submit" disabled={loading || !referenceDate}>조회</button>
        </form>
      </section>
      <section className="panel" aria-labelledby="assignment-result-heading" aria-busy={loading}>
        <h2 id="assignment-result-heading">
          조회 결과{state.status === "ready" && ` (${state.result.count.toLocaleString("ko-KR")}건)`}
        </h2>
        {state.status === "idle" && <p className="panel-message">기준일을 선택하고 조회를 눌러 주세요.</p>}
        {loading && <p className="panel-message" role="status">투입 기록을 조회하는 중입니다.</p>}
        {state.status === "error" && <ErrorMessage error={state.error} />}
        {state.status === "ready" && <ResultTable result={state.result} />}
      </section>
    </>
  );
}

export default function AssignmentsPage() {
  const [session, setSession] = useState<{ actor: Actor; token: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const token = String(new FormData(form).get("token") ?? "").trim();
    setBusy(true);
    setError(null);
    try {
      const actor = await api<Actor>("/staffing/session", token);
      if (actor.role !== "manager") throw new ApiError(403, "경영관리직원만 투입 현황을 조회할 수 있습니다.");
      setSession({ actor, token });
    } catch (failure) {
      setError(failure);
    } finally {
      form.reset();
      setBusy(false);
    }
  }

  if (session) return <Lookup {...session} onLogout={() => setSession(null)} />;
  return (
    <section className="panel" aria-labelledby="assignment-login-heading">
      <h2 id="assignment-login-heading">투입 현황 시연 로그인</h2>
      <form className="search-form" onSubmit={login}>
        <label>경영관리직원 시연 토큰 <input type="password" name="token" autoComplete="off" required disabled={busy} /></label>
        <button type="submit" disabled={busy}>{busy ? "확인 중" : "로그인"}</button>
      </form>
      {error !== null && <ErrorMessage error={error} />}
    </section>
  );
}
