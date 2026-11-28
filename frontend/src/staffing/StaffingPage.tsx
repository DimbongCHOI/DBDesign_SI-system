import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, dateOnly, statuses, type Actor, type Candidate, type Detail,
  type Job, type Project, type StaffingRequest, type Status } from "./api";
import { ApprovalForm, AssignmentForm, CreateForm } from "./StaffingForms";

function ErrorMessage({ error }: { error: unknown }) {
  const status = error instanceof ApiError ? error.status : 0;
  const label = status === 401 ? "인증 실패" : status === 403 ? "권한 부족" :
    status === 409 || status === 422 ? "업무규칙 확인" : status === 404 ? "조회 결과 없음" : "서버 오류";
  return <p className="staffing-feedback staffing-error" role="alert">
    <strong>{label}</strong> {error instanceof ApiError ? error.message : "서버에 연결할 수 없습니다."}
  </p>;
}

function RequestDetail({ detail }: { detail: Detail }) {
  return (
    <>
      <dl className="details staffing-details">
        <dt>요청번호 / 상태</dt><dd>{detail.request_id} / <strong>{detail.status}</strong></dd>
        <dt>프로젝트 / 직무</dt><dd>{detail.project_name} ({detail.project_id}) / {detail.job_name}</dd>
        <dt>요청자 / 일시</dt><dd>{detail.requester_name} ({detail.requester_id}) / {detail.requested_at.replace("T", " ")}</dd>
        <dt>요청 조건</dt><dd>{detail.requested_count}명 · {detail.requested_rate}% · {dateOnly(detail.start_date)} ~ {dateOnly(detail.end_date)}</dd>
        <dt>요청 사유</dt><dd>{detail.reason || "—"}</dd>
        <dt>승인 내역</dt><dd>{detail.approved_count === null ? "—" : `${detail.approved_count}명 · ${detail.approved_rate}% · ${detail.approval_note || ""}`}</dd>
        <dt>처리자 / 일시</dt><dd>{detail.approver_id ? `${detail.approver_name} (${detail.approver_id}) / ${detail.approved_at?.replace("T", " ")}` : "—"}</dd>
        <dt>배정 현황</dt><dd><strong>{detail.assigned_count} / {detail.approved_count ?? "—"}명</strong></dd>
      </dl>
      {detail.assignments.length === 0 ? <p className="panel-message">등록된 배정이 없습니다.</p> :
        <div className="table-scroll" tabIndex={0} role="region" aria-label="배정 내역">
          <table className="staffing-table">
            <thead><tr><th>투입번호</th><th>개발자</th><th>시작일</th><th>종료일</th><th>투입률</th></tr></thead>
            <tbody>{detail.assignments.map((item) => <tr key={item.assignment_id}>
              <td>{item.assignment_id}</td><td>{item.employee_name} ({item.employee_id})</td>
              <td>{dateOnly(item.start_date)}</td><td>{item.end_date ? dateOnly(item.end_date) : "—"}</td><td>{item.rate}%</td>
            </tr>)}</tbody>
          </table>
        </div>}
    </>
  );
}

function Workspace({ actor, token, onLogout }: { actor: Actor; token: string; onLogout: () => void }) {
  const [filter, setFilter] = useState<Status | "">("");
  const [rows, setRows] = useState<StaffingRequest[] | null>(null);
  const [revision, setRevision] = useState(0);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [lookups, setLookups] = useState<{ projects: Project[]; jobs: Job[] } | null>(null);
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [listError, setListError] = useState<unknown>(null);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    setRows(null);
    setListError(null);
    const query = filter ? `?status=${encodeURIComponent(filter)}` : "";
    api<StaffingRequest[]>("/staffing-requests" + query, token, { signal: controller.signal })
      .then(setRows).catch((failure: unknown) => {
        if (!controller.signal.aborted) setListError(failure);
      });
    return () => controller.abort();
  }, [filter, revision, token]);

  async function perform(action: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      await action();
    } catch (failure) {
      setError(failure);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  function save(path: string, data: object, action: string) {
    void perform(async () => {
      const result = await api<Detail>(path, token, { method: "POST", body: JSON.stringify(data) });
      setDetail(result);
      setLookups(null);
      setCandidates(null);
      setRevision((value) => value + 1);
      setNotice(`${action} 처리 결과 · ${result.status} (배정 ${result.assigned_count}/${result.approved_count ?? "—"}명)`);
    });
  }

  function openRequest(id: number) {
    void perform(async () => {
      setLookups(null);
      setCandidates(null);
      setDetail(null);
      setDetail(await api<Detail>(`/staffing-requests/${id}`, token));
    });
  }

  function openCreate() {
    void perform(async () => {
      const [projectRows, jobs] = await Promise.all([
        api<Project[]>("/projects/active", token), api<Job[]>("/staffing/jobs", token),
      ]);
      setLookups({ projects: projectRows, jobs });
      setProjects(projectRows);
      setDetail(null);
      setCandidates(null);
    });
  }

  return (
    <>
      <div className="staffing-toolbar">
        <strong>{actor.role === "pm" ? "프로젝트 PM" : "경영관리직원"} · {actor.employee_id}</strong>
        <button type="button" className="secondary-button" onClick={onLogout}>로그아웃</button>
      </div>
      <section className="panel" aria-labelledby="staffing-list">
        <h2 id="staffing-list">인력 충원 요청 목록</h2>
        <div className="staffing-toolbar staffing-filters">
          <label>요청 상태 <select value={filter} onChange={(event) => setFilter(event.target.value as Status | "")}>
            <option value="">전체</option>
            {statuses.map((status) => <option key={status}>{status}</option>)}
          </select></label>
          <button type="button" className="secondary-button" disabled={busy} onClick={() => setRevision((value) => value + 1)}>새로 조회</button>
          <button type="button" className="secondary-button" disabled={busy} onClick={() => {
            if (projects) setProjects(null);
            else void perform(async () => setProjects(await api<Project[]>("/projects/active", token)));
          }}>{projects ? "진행 프로젝트 닫기" : "진행 프로젝트 조회"}</button>
          {actor.role === "pm" && <button type="button" disabled={busy} onClick={openCreate}>신규 요청</button>}
        </div>
        {listError !== null ? <ErrorMessage error={listError} /> : rows === null ?
          <p className="panel-message" role="status">충원 요청을 조회하는 중입니다.</p> : rows.length === 0 ?
          <p className="panel-message" role="status">조회된 충원 요청이 없습니다.</p> :
          <div className="table-scroll staffing-list-scroll" tabIndex={0} role="region" aria-label="인력 충원 요청 결과">
            <table className="staffing-table">
              <thead><tr><th>요청번호</th><th>프로젝트</th><th>직무</th><th>요청자</th><th>요청기간</th>
                <th>필요인원 / 투입률</th><th>배정 / 승인</th><th>상태</th></tr></thead>
              <tbody>{rows.map((item) => <tr key={item.request_id} className={detail?.request_id === item.request_id ? "selected-row" : undefined}>
                <td><button className="table-button" disabled={busy} type="button" onClick={() => openRequest(item.request_id)}>{item.request_id}</button></td>
                <td>{item.project_name}</td><td>{item.job_name}</td><td>{item.requester_name}</td>
                <td>{dateOnly(item.start_date)} ~ {dateOnly(item.end_date)}</td>
                <td>{item.requested_count}명 / {item.requested_rate}%</td>
                <td>{item.assigned_count} / {item.approved_count ?? "—"}</td><td>{item.status}</td>
              </tr>)}</tbody>
            </table>
          </div>}
      </section>

      {busy && <p className="staffing-feedback" role="status">처리 중입니다.</p>}
      {error !== null && <ErrorMessage error={error} />}
      {notice && <p className="staffing-feedback" role="status">{notice}</p>}

      {projects && <section className="panel">
        <h2>진행 프로젝트 및 담당 PM</h2>
        {projects.length === 0 ? <p className="panel-message">조회된 진행 프로젝트가 없습니다.</p> :
          <div className="table-scroll" tabIndex={0} role="region" aria-label="진행 프로젝트">
            <table className="staffing-table">
              <thead><tr><th>프로젝트번호</th><th>프로젝트명</th><th>담당 PM</th><th>예정 종료일</th></tr></thead>
              <tbody>{projects.map((project) => <tr key={project.project_id}>
                <td>{project.project_id}</td><td>{project.name}</td>
                <td>{project.pm_id ? `${project.pm_name} (${project.pm_id})` : "—"}</td><td>{dateOnly(project.end_date)}</td>
              </tr>)}</tbody>
            </table>
          </div>}
      </section>}

      {lookups && <CreateForm {...lookups} busy={busy} onSave={(data) => save("/staffing-requests", data, "요청 등록")} />}
      {detail && <section className="panel" aria-labelledby="staffing-detail">
        <h2 id="staffing-detail">요청 상세</h2>
        <RequestDetail detail={detail} />
        {actor.role === "manager" && detail.status === "요청" &&
          <ApprovalForm key={detail.request_id} detail={detail} busy={busy}
            onSave={(data) => save(`/staffing-requests/${detail.request_id}/approve`, data, "승인")} />}
      </section>}
      {actor.role === "manager" && detail?.status === "충원중" && <section className="panel">
        <h2>추천 개발자 및 배정</h2>
        <div className="staffing-toolbar"><button type="button" disabled={busy} onClick={() => void perform(async () => {
          setCandidates(null);
          setCandidates(await api<Candidate[]>(`/staffing-requests/${detail.request_id}/candidates`, token));
        })}>추천 개발자 조회</button></div>
        {candidates && <AssignmentForm key={detail.request_id} detail={detail} candidates={candidates} busy={busy}
          onSave={(data) => save(`/staffing-requests/${detail.request_id}/assign`, data, "개발자 배정")} />}
      </section>}
    </>
  );
}

export default function StaffingPage() {
  const [session, setSession] = useState<{ actor: Actor; token: string } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const token = String(new FormData(form).get("token") ?? "").trim();
    setError(null);
    setBusy(true);
    try {
      setSession({ actor: await api<Actor>("/staffing/session", token), token });
    } catch (failure) {
      setError(failure);
    } finally {
      form.reset();
      setBusy(false);
    }
  }

  if (session) return <Workspace {...session} onLogout={() => setSession(null)} />;
  return (
    <section className="panel" aria-labelledby="demo-login">
      <h2 id="demo-login">충원 업무 시연 로그인</h2>
      <form className="search-form" onSubmit={login}>
        <label>시연 토큰 <input name="token" type="password" autoComplete="off" required disabled={busy} /></label>
        <button type="submit" disabled={busy}>{busy ? "확인 중" : "로그인"}</button>
      </form>
      {error !== null && <ErrorMessage error={error} />}
    </section>
  );
}
