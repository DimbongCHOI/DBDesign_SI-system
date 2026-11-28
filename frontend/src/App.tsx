import { useEffect, useState, type FormEvent } from "react";
import StaffingPage from "./staffing/StaffingPage";

const SYSTEM_NAME = "SI 인력·프로젝트 관리 시스템";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

const pages = {
  home: { path: "#/", title: "시스템 홈", group: "홈" },
  staffing: {
    path: "#/projects/staffing",
    title: "인력 충원 업무",
    group: "프로젝트 관리",
    description: "충원 요청, 승인, 개발자 추천 및 배정",
  },
  assignments: {
    path: "#/projects/assignments",
    title: "특정 시점 투입 현황",
    group: "프로젝트 관리",
    description: "기준일별 프로젝트 참여 현황 조회",
  },
  evaluations: {
    path: "#/evaluations/scores",
    title: "회차별 종합점수",
    group: "평가 관리",
    description: "평가유형별 가중치 적용 및 점수 계산",
  },
  performance: {
    path: "#/system/performance",
    title: "성능 개선 결과",
    group: "시스템 관리",
    description: "인덱스 및 Materialized View 성능 비교",
  },
} as const;

const workPages = [pages.staffing, pages.evaluations, pages.performance, pages.assignments];
const menuGroups = [...new Set(workPages.map((item) => item.group))];
type Page = (typeof pages)[keyof typeof pages];
type ConnectionState = "checking" | "connected" | "unavailable" | "unknown";

const statusLabels: Record<ConnectionState, string> = {
  checking: "확인 중",
  connected: "연결됨",
  unavailable: "연결 안 됨",
  unknown: "확인되지 않음",
};

function getCurrentPage(): Page {
  return workPages.find((page) => page.path === window.location.hash) ?? pages.home;
}

function useSystemStatus() {
  const [server, setServer] = useState<ConnectionState>("checking");
  const [database, setDatabase] = useState<ConnectionState>("checking");

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    async function checkStatus() {
      try {
        const response = await fetch(API_BASE_URL + "/api/health", { signal });
        if (!response.ok) {
          setServer("unavailable");
          setDatabase("unknown");
          return;
        }
        setServer("connected");
      } catch {
        if (signal.aborted) return;
        setServer("unavailable");
        setDatabase("unknown");
        return;
      }

      try {
        const response = await fetch(API_BASE_URL + "/api/health/database", { signal });
        if (response.ok) {
          setDatabase("connected");
        } else {
          setDatabase(response.status === 503 ? "unavailable" : "unknown");
        }
      } catch {
        if (!signal.aborted) setDatabase("unknown");
      }
    }

    void checkStatus();
    return () => controller.abort();
  }, []);

  return { server, database };
}

function Sidebar({ page }: { page: Page }) {
  return (
    <nav className="sidebar" aria-label="업무 메뉴">
      <p className="sidebar-title">업무 메뉴</p>
      <ul className="menu">
        <li>
          <a className="menu-home" href={pages.home.path} aria-current={page === pages.home ? "page" : undefined}>
            홈
          </a>
        </li>
        {menuGroups.map((group) => (
          <li key={group}>
            <div className="menu-group">{group}</div>
            <ul className="submenu">
              {workPages.filter((item) => item.group === group).map((item) => <li key={item.path}>
                <a href={item.path} aria-current={page === item ? "page" : undefined}>
                  {item.title}
                </a>
              </li>)}
            </ul>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function HomePage({ server, database }: { server: ConnectionState; database: ConnectionState }) {
  return (
    <>
      <section className="panel" aria-labelledby="system-guide">
        <h2 id="system-guide">시스템 안내</h2>
        <dl className="details">
          <dt>시스템명</dt>
          <dd>{SYSTEM_NAME}</dd>
          <dt>시스템 목적</dt>
          <dd>사내 인력, 프로젝트 투입 현황 및 평가 결과 관리</dd>
          <dt>사용 기술</dt>
          <dd>React / FastAPI / Oracle</dd>
          <dt>데이터베이스 구축 현황</dt>
          <dd>27개 테이블, 38개 외래키</dd>
        </dl>
      </section>

      <section className="panel" aria-labelledby="main-tasks">
        <h2 id="main-tasks">주요 업무 메뉴</h2>
        <div className="table-scroll" role="region" aria-labelledby="main-tasks" tabIndex={0}>
          <table className="task-table">
            <thead>
              <tr>
                <th scope="col">번호</th>
                <th scope="col">업무명</th>
                <th scope="col">설명</th>
                <th scope="col">상태</th>
              </tr>
            </thead>
            <tbody>
              {workPages.map((item, index) => (
                <tr key={item.path}>
                  <td>{index + 1}</td>
                  <td><a href={item.path}>{item.title}</a></td>
                  <td>{item.description}</td>
                  <td>{item === pages.staffing ? "시연용" : "구현 예정"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="system-status">
        <h2 id="system-status">시스템 상태</h2>
        <dl className="details">
          <dt>Frontend 실행 상태</dt>
          <dd className="state-connected">실행 중</dd>
          <dt>FastAPI 서버 연결 상태</dt>
          <dd className={`state-${server}`}>{statusLabels[server]}</dd>
          <dt>Oracle DB 연결 상태</dt>
          <dd className={`state-${database}`}>{statusLabels[database]}</dd>
        </dl>
      </section>
    </>
  );
}

const assignmentColumns = [
  "프로젝트번호", "프로젝트명", "직원번호", "직원명", "직무", "투입률", "투입시작일", "투입종료일",
];
const evaluationColumns = [
  "직원번호", "직원명", "PM평가", "고객평가", "동료평가", "자기평가", "종합점수",
];

function DemoPage({ kind }: { kind: "assignments" | "evaluations" }) {
  const [submitted, setSubmitted] = useState(false);
  const isAssignments = kind === "assignments";
  const columns = isAssignments ? assignmentColumns : evaluationColumns;
  const currentYear = new Intl.DateTimeFormat("ko-KR", {
    year: "numeric",
    timeZone: "Asia/Seoul",
  }).formatToParts(new Date()).find((part) => part.type === "year")?.value;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitted(true);
  }

  return (
    <>
      <section className="panel search-panel" aria-labelledby="search-heading">
        <h2 id="search-heading">검색 조건</h2>
        <form className="search-form" onSubmit={handleSubmit} onChange={() => setSubmitted(false)}>
          {isAssignments ? (
            <>
              <label>
                기준일
                <input type="date" name="referenceDate" required />
              </label>
              <label>
                프로젝트명
                <input className="project-input" type="search" name="projectName" />
              </label>
            </>
          ) : (
            <>
              <label>
                평가연도
                <input className="year-input" type="number" name="year" min={1000} max={9999} defaultValue={currentYear} required />
              </label>
              <label>
                평가회차
                <select name="half" defaultValue="first">
                  <option value="first">상반기</option>
                  <option value="second">하반기</option>
                </select>
              </label>
            </>
          )}
          <button type="submit">조회</button>
        </form>
      </section>

      <section className="panel" aria-labelledby="result-heading">
        <h2 id="result-heading">조회 결과</h2>
        <div className="table-scroll" role="region" aria-labelledby="result-heading" tabIndex={0}>
          <table className="result-table">
            <thead>
              <tr>
                {columns.map((column) => <th key={column} scope="col">{column}</th>)}
              </tr>
            </thead>
          </table>
        </div>
        <p className="empty-result" role="status">
          {submitted ? "API 구현 예정으로 조회할 수 없습니다." : "API 구현 예정"}
        </p>
      </section>
    </>
  );
}

function App() {
  const [page, setPage] = useState(getCurrentPage);
  const { server, database } = useSystemStatus();

  useEffect(() => {
    function updatePage() {
      setPage(getCurrentPage());
    }
    window.addEventListener("hashchange", updatePage);
    return () => window.removeEventListener("hashchange", updatePage);
  }, []);

  useEffect(() => {
    document.title = `${page.title} | ${SYSTEM_NAME}`;
  }, [page]);

  return (
    <>
      <header className="topbar">
        <div className="brand">{SYSTEM_NAME}</div>
        <div className="topbar-status" role="status">FastAPI {statusLabels[server]}</div>
      </header>

      <div className="layout">
        <Sidebar page={page} />

        <main className="workspace">
          <div className="page-header">
            <h1>{page.title}</h1>
            <nav aria-label="현재 위치">
              <ol className="breadcrumbs">
                <li><a href={pages.home.path}>홈</a></li>
                {page !== pages.home && <li>{page.group}</li>}
                <li aria-current="page">{page.title}</li>
              </ol>
            </nav>
          </div>

          {page === pages.home && <HomePage server={server} database={database} />}
          {page === pages.staffing && <StaffingPage />}
          {page === pages.assignments && <DemoPage key={page.path} kind="assignments" />}
          {page === pages.evaluations && <DemoPage key={page.path} kind="evaluations" />}
          {page === pages.performance && (
            <section className="panel" aria-labelledby="performance-heading">
              <h2 id="performance-heading">구현 예정</h2>
              <p className="panel-message">{pages.performance.description}</p>
            </section>
          )}
        </main>
      </div>
    </>
  );
}

export default App;
