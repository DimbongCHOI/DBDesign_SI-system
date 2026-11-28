import { useRef, useState, type FormEvent } from "react";
import { api, ApiError, dateOnly, type Actor } from "../staffing/api";

type AssignmentRecord = {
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
  rows: AssignmentRecord[];
};

function localToday(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function ErrorMessage({ error }: { error: unknown }) {
  const code = error instanceof ApiError ? error.status : 0;
  const label = code === 401 ? "인증 실패" : code === 403 ? "권한 부족" :
    code === 422 ? "검색 조건 확인" : "조회 오류";
  const detail = error instanceof ApiError ? error.message : "서버에 연결할 수 없습니다.";
  return <p className="staffing-feedback staffing-error" role="alert"><strong>{label}</strong> {detail}</p>;
}

export default function AssignmentsPage() {
  const [token, setToken] = useState<string | null>(null);
  const [date, setDate] = useState(localToday);
  const [projectName, setProjectName] = useState("");
  const [result, setResult] = useState<AssignmentResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);

  async function guarded(action: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError(null);
    try { await action(); } catch (failure) { setError(failure); }
    finally { pending.current = false; setBusy(false); }
  }

  function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const nextToken = String(new FormData(form).get("token") ?? "").trim();
    void guarded(async () => {
      const actor = await api<Actor>("/staffing/session", nextToken);
      if (actor.role !== "manager") throw new ApiError(403, "경영관리직원 시연 토큰이 필요합니다.");
      setToken(nextToken);
      setResult(null);
      form.reset();
    });
  }

  function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !date) return;
    void guarded(async () => {
      setResult(null);
      const params = new URLSearchParams({ reference_date: date });
      if (projectName.trim()) params.set("project_name", projectName.trim());
      const response = await api<AssignmentResult>(`/assignments?${params.toString()}`, token);
      setResult(response);
    });
  }

  if (!token) return <section className="panel" aria-labelledby="assignment-login">
    <h2 id="assignment-login">투입 현황 시연 로그인</h2>
    <form className="search-form" onSubmit={login}>
      <label>경영관리직원 시연 토큰 <input type="password" name="token" autoComplete="off" required disabled={busy} /></label>
      <button type="submit" disabled={busy}>{busy ? "확인 중" : "로그인"}</button>
    </form>
    {error !== null && <ErrorMessage error={error} />}
  </section>;

  return <>
    <div className="staffing-toolbar">
      <strong>경영관리직원 · 특정 시점 투입 현황</strong>
      <button type="button" className="secondary-button" onClick={() => {
        setToken(null); setResult(null); setError(null);
      }}>로그아웃</button>
    </div>
    <section className="panel search-panel" aria-labelledby="assignment-search">
      <h2 id="assignment-search">검색 조건</h2>
      <form className="search-form" onSubmit={lookup}>
        <label>기준일 <input type="date" value={date} required disabled={busy} onChange={(e) => {
          setDate(e.target.value); setResult(null);
        }} /></label>
        <label>프로젝트명 <input className="project-input" type="search" value={projectName} maxLength={200}
          placeholder="전체 프로젝트" disabled={busy} onChange={(e) => {
            setProjectName(e.target.value); setResult(null);
          }} /></label>
        <button type="submit" disabled={busy || !date}>{busy ? "조회 중" : "조회"}</button>
      </form>
    </section>
    {error !== null && <ErrorMessage error={error} />}
    <section className="panel" aria-labelledby="assignment-result">
      <h2 id="assignment-result">조회 결과{result ? ` · ${result.count}건` : ""}</h2>
      <div className="table-scroll" role="region" aria-labelledby="assignment-result" tabIndex={0}>
        <table className="result-table">
          <thead><tr>
            <th scope="col">프로젝트번호</th><th scope="col">프로젝트명</th><th scope="col">직원번호</th>
            <th scope="col">직원명</th><th scope="col">직무</th><th scope="col">투입률</th>
            <th scope="col">투입시작일</th><th scope="col">투입종료일</th>
          </tr></thead>
          <tbody>{result?.rows.map((row) => <tr key={row.assignment_id}>
            <td>{row.project_id}</td><td>{row.project_name}</td><td>{row.employee_id}</td>
            <td>{row.employee_name}</td><td>{row.job_name}</td><td>{row.rate}%</td>
            <td>{dateOnly(row.start_date)}</td><td>{row.end_date ? dateOnly(row.end_date) : "미정"}</td>
          </tr>)}</tbody>
        </table>
      </div>
      {busy ? <p className="empty-result" role="status">투입 현황을 조회하고 있습니다.</p> :
        result?.count === 0 ? <p className="empty-result" role="status">조건에 맞는 투입 기록이 없습니다.</p> :
        !result ? <p className="empty-result">기준일을 선택한 뒤 조회해 주세요.</p> : null}
    </section>
  </>;
}
