import { useEffect, useRef, useState, type FormEvent } from "react";
import { usePerformanceReport } from "../performance/report";
import { api, ApiError, type Actor, type Candidate, type Detail } from "../staffing/api";
import Fulfillment from "../staffing/Fulfillment";
import { DemoAccess } from "./DemoSession";

export type ConnectionState = "checking" | "connected" | "unavailable" | "unknown";
export type Role = Actor["role"];
type Readiness = {
  role: Role;
  active_projects: number;
  jobs: number;
  skilled_developers: number | null;
  evaluation: { rounds: number; weighted_rounds: number } | null;
};
type Tone = "ok" | "check" | "failed" | "pending";
type Lookup = { request: Detail; candidates: number | null; candidateError?: string };

const staffingPath = "#/projects/staffing";
const evaluationPath = "#/evaluations/scores";
const performancePath = "#/system/performance";
const staffingSteps = [
  "PM 토큰으로 로그인합니다.",
  "진행 프로젝트 조회에서 본인 담당 프로젝트와 종료일을 확인합니다.",
  "신규 요청의 직무·인원·투입률·기간을 입력하고 발급된 요청번호를 기록합니다.",
  "로그아웃한 뒤 경영관리직원 토큰으로 로그인합니다.",
  "같은 요청번호를 선택합니다. 요청보다 낮은 조건으로 2명을 승인해 일부 승인을 보여줍니다.",
  "추천 개발자를 조회해 필수기술, 잔여 투입률과 후보 인원을 확인합니다.",
  "첫 개발자를 배정하고 실제 응답의 충원중과 배정 1명 / 승인 2명을 확인합니다.",
  "추천 목록을 새로 불러와 다른 개발자를 배정합니다.",
  "Oracle 트리거가 반영한 충원완료와 배정 2명 / 승인 2명을 확인합니다.",
];
const evaluationSteps = [
  "경영관리직원 토큰으로 로그인합니다.",
  "평가연도를 선택합니다.",
  "상반기 또는 하반기를 선택하고 조회를 누릅니다.",
  "선택한 회차의 평가유형별 저장 가중치를 확인합니다.",
  "직원별 종합점수와 평가 상태를 확인합니다.",
  "직원 행의 상세보기를 누릅니다.",
  "상세 계산 근거에서 유형별 평균, 적용 가중치, 가중합과 분모를 확인합니다.",
  "누락 유형이 제외되어 남은 가중치에 비례해 점수가 계산되는 예를 설명합니다.",
];
const connection: Record<ConnectionState, [Tone, string]> = {
  checking: ["pending", "확인 중"],
  connected: ["ok", "정상"],
  unavailable: ["failed", "실패"],
  unknown: ["check", "확인 필요"],
};

function Check({ label, tone, status, note }: { label: string; tone: Tone; status: string; note?: string }) {
  return <>
    <dt>{label}</dt>
    <dd><strong className={`status-label status-${tone}`}>{status}</strong>{note && <span>{note}</span>}</dd>
  </>;
}

function CountCheck({ label, count, note }: { label: string; count: number; note: string }) {
  return <Check label={label} tone={count > 0 ? "ok" : "check"}
    status={count > 0 ? "정상" : "확인 필요"} note={note} />;
}

function describe(error: unknown) {
  if (!(error instanceof ApiError)) return "FastAPI에 연결할 수 없습니다.";
  const label = error.status === 401 ? "인증 실패" : error.status === 403 ? "권한 부족" :
    error.status === 404 ? "조회 결과 없음" : error.status === 503 ? "시연 DB 또는 조회 권한 확인 필요" : "요청 실패";
  return `${label} · ${error.message}`;
}

function WorkChecks({ actor, token, onVerify }: { actor: Actor; token: string; onVerify: (role: Role, verified: boolean) => void }) {
  const [result, setResult] = useState<Readiness | null>(null);
  const [lookup, setLookup] = useState<Lookup | null>(null);
  const [requestId, setRequestId] = useState("");
  const [readinessError, setReadinessError] = useState("");
  const [lookupError, setLookupError] = useState("");
  const [busy, setBusy] = useState<"readiness" | "request" | null>(null);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function run(kind: NonNullable<typeof busy>, action: (signal: AbortSignal) => Promise<void>) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    setBusy(kind);
    try {
      await action(signal);
    } catch (error) {
      if (!signal.aborted) (kind === "readiness" ? setReadinessError : setLookupError)(describe(error));
    } finally {
      pending.current = null;
      if (!signal.aborted) setBusy(null);
    }
  }

  function check() {
    setResult(null);
    setReadinessError("");
    onVerify(actor.role, false);
    void run("readiness", async (signal) => {
      const readiness = await api<Readiness>("/demo/readiness", token, { signal });
      if (!signal.aborted) {
        setResult(readiness);
        onVerify(readiness.role, true);
      }
    });
  }

  function lookupRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLookup(null);
    setLookupError("");
    void run("request", async (signal) => {
      const path = `/staffing-requests/${encodeURIComponent(requestId)}`;
      const request = await api<Detail>(path, token, { signal });
      if (signal.aborted) return;
      setLookup({ request, candidates: null });
      if (actor.role === "manager" && request.status === "충원중") {
        try {
          const candidates = await api<Candidate[]>(path + "/candidates", token, { signal });
          if (!signal.aborted) setLookup({ request, candidates: candidates.length });
        } catch (error) {
          if (!signal.aborted) setLookup({ request, candidates: null, candidateError: describe(error) });
        }
      }
    });
  }

  return <>
    <section className="panel" aria-labelledby="demo-work-checks">
      <h2 id="demo-work-checks">인증된 업무 점검</h2>
      <p>현재 역할로 DBPROJECT_DEMO의 세션과 업무 조회 권한을 확인합니다.</p>
      <button type="button" disabled={busy !== null} onClick={check}>읽기 전용 점검</button>
      {busy === "readiness" && <p role="status">시연 데이터와 권한을 확인하는 중입니다.</p>}
      {readinessError && <p role="alert" className="staffing-feedback staffing-error">실패 · {readinessError}</p>}
      {result && <dl className="details demo-checks" aria-live="polite">
        <Check label="시연 스키마 및 업무 조회" tone="ok" status="정상" note="DBPROJECT_DEMO 조회 완료" />
        <CountCheck label={actor.role === "pm" ? "내 진행 프로젝트" : "전체 진행 프로젝트"}
          count={result.active_projects} note={`${result.active_projects}건`} />
        <CountCheck label="등록 직무" count={result.jobs} note={`${result.jobs}개 · 신규 요청에 사용할 직무를 확인하세요.`} />
        {result.skilled_developers !== null && <CountCheck label="추천 기초 데이터" count={result.skilled_developers}
          note={`보유기술이 있는 재직 개발자 ${result.skilled_developers}명 · 실제 추천은 충원중 요청별로 확인하세요.`} />}
        {result.evaluation && <>
          <CountCheck label="평가회차" count={result.evaluation.rounds} note={`${result.evaluation.rounds}개`} />
          <Check label="유형별 가중치" tone={result.evaluation.rounds > 0 && result.evaluation.rounds === result.evaluation.weighted_rounds ? "ok" : "check"}
            status={result.evaluation.rounds > 0 && result.evaluation.rounds === result.evaluation.weighted_rounds ? "정상" : "확인 필요"}
            note={`4유형 설정 및 합계 100% · ${result.evaluation.weighted_rounds}/${result.evaluation.rounds}회차`} />
        </>}
        {actor.role === "pm" && <Check label="추천 및 평가 데이터" tone="check" status="확인 필요" note="경영관리직원으로 확인하세요." />}
      </dl>}
    </section>
    <section className="panel" aria-labelledby="demo-request">
      <h2 id="demo-request">요청 이력 확인</h2>
      <p>기존 완료 이력은 1000000번입니다. 단계별 배정을 시연하려면 승인된 시연 환경에서 새 요청을 등록하세요.</p>
      <form className="search-form" onSubmit={lookupRequest}>
        <label>요청번호 <input name="requestId" value={requestId} onChange={(event) => {
          setRequestId(event.target.value);
          setLookup(null);
          setLookupError("");
        }} inputMode="numeric" pattern="[0-9]{1,12}" maxLength={12} required disabled={busy !== null} /></label>
        <button type="submit" disabled={busy !== null}>요청 상태 조회</button>
      </form>
      {busy === "request" && <p role="status">요청 상태와 추천 가능 인원을 확인하는 중입니다.</p>}
      {lookupError && <p role="alert" className="staffing-feedback staffing-error">{lookupError}</p>}
      {lookup && <div className="demo-request-result" aria-live="polite">
        <strong>{lookup.request.request_id}번 · {lookup.request.project_name}</strong>
        <Fulfillment {...lookup.request} />
        {lookup.candidates !== null && <p>추천 가능 {lookup.candidates}명 · 남은 승인 인원 {Math.max(
          (lookup.request.approved_count ?? 0) - lookup.request.assigned_count, 0,
        )}명{lookup.candidates < (lookup.request.approved_count ?? 0) - lookup.request.assigned_count && " · 후보 확인 필요"}</p>}
        {lookup.candidateError && <p role="alert">추천 확인 실패 · {lookup.candidateError}</p>}
      </div>}
    </section>
  </>;
}

function DemoSteps({ id, title, steps, href, link }: {
  id: string; title: string; steps: string[]; href: string; link: string;
}) {
  return <section className="panel" aria-labelledby={id}>
    <h2 id={id}>{title}</h2>
    <ol className="demo-steps">
      {steps.map((step, index) => <li key={step}>{step} <a href={href} aria-label={`${index + 1}단계 · ${link}`}>{link}</a></li>)}
    </ol>
  </section>;
}

export default function DemoGuide({ server, database, refresh, verifiedRoles, onVerify }: {
  server: ConnectionState; database: ConnectionState; refresh: () => void;
  verifiedRoles: Partial<Record<Role, boolean>>; onVerify: (role: Role, verified: boolean) => void;
}) {
  const performance = usePerformanceReport();
  const [serverTone, serverLabel] = connection[server];
  const [databaseTone, databaseLabel] = connection[database];
  const performanceStatus: Record<typeof performance.status, [Tone, string]> = {
    loading: ["pending", "확인 중"], ready: ["ok", "정상"],
    empty: ["pending", "미측정"], error: ["check", "확인 필요"],
  };
  const [performanceTone, performanceLabel] = performanceStatus[performance.status];
  const demoVerified = Boolean(verifiedRoles.pm || verifiedRoles.manager);

  return <>
    <section className="panel" aria-labelledby="demo-readiness">
      <h2 id="demo-readiness">시스템 준비 상태</h2>
      <dl className="details demo-checks" aria-live="polite">
        <Check label="FastAPI 서버" tone={serverTone} status={serverLabel} />
        <Check label="Oracle 연결 검사" tone={databaseTone} status={databaseLabel} note="기본 Health 연결" />
        <Check label="시연 스키마 및 권한" tone={demoVerified ? "ok" : "check"}
          status={demoVerified ? "정상" : "확인 필요"}
          note={demoVerified ? "이 탭의 인증된 업무 조회 기준" : "역할별로 로그인한 뒤 읽기 전용 점검을 실행하세요."} />
        <Check label="PM 인증 확인" tone={verifiedRoles.pm ? "ok" : "check"}
          status={verifiedRoles.pm ? "정상" : "확인 필요"} note={verifiedRoles.pm ? "이 탭에서 업무 점검 완료" : undefined} />
        <Check label="경영관리직원 인증 확인" tone={verifiedRoles.manager ? "ok" : "check"}
          status={verifiedRoles.manager ? "정상" : "확인 필요"} note={verifiedRoles.manager ? "이 탭에서 업무 점검 완료" : undefined} />
        <Check label="성능 실험 결과" tone={performanceTone} status={performanceLabel}
          note={performance.status === "empty" ? "실험 미완료" : undefined} />
      </dl>
      <button type="button" className="secondary-button" onClick={refresh} disabled={server === "checking" || database === "checking"}>
        연결 상태 다시 확인
      </button>
    </section>
    <DemoAccess title="시연 역할 로그인">
      {({ actor, token }) => <WorkChecks actor={actor} token={token} onVerify={onVerify} />}
    </DemoAccess>
    <DemoSteps id="demo-staffing" title="데모 1 · 인력 충원 자동화" steps={staffingSteps}
      href={staffingPath} link="인력 충원 업무" />
    <DemoSteps id="demo-evaluation" title="데모 2 · 평가회차별 종합점수" steps={evaluationSteps}
      href={evaluationPath} link="회차별 종합점수" />
    <section className="panel" aria-labelledby="demo-performance">
      <h2 id="demo-performance">성능 비교 시연</h2>
      <p role="status">{performance.status === "ready" ? "검증된 Baseline / Index / Materialized View 결과가 준비됐습니다." :
        performance.status === "empty" ? "실험 미완료" :
        performance.status === "error" ? "게시된 실험 결과를 확인할 수 없습니다." : "실험 결과 확인 중"}</p>
      <a href={performancePath}>성능 개선 결과</a>
    </section>
  </>;
}
