import { useEffect, useRef, useState } from "react";
import AssignmentsPage from "./assignments/AssignmentsPage";
import DemoGuide, { type ConnectionState, type Role } from "./demo/DemoGuide";
import { DemoSessionProvider } from "./demo/DemoSession";
import EvaluationPage from "./evaluations/EvaluationPage";
import PerformancePage from "./performance/PerformancePage";
import StaffingPage from "./staffing/StaffingPage";

const SYSTEM_NAME = "SI 인력·프로젝트 관리 시스템";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

const pages = {
  home: { path: "#/", title: "시스템 홈", group: "홈" },
  demo: {
    path: "#/demo",
    title: "시연 가이드",
    group: "홈",
    description: "시연 준비 점검과 공식 데모 진행 순서",
  },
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

const workPages = [pages.demo, pages.staffing, pages.evaluations, pages.performance, pages.assignments];
const menuGroups = [...new Set(workPages.filter((item) => item !== pages.demo).map((item) => item.group))];
type Page = (typeof pages)[keyof typeof pages];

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
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    async function checkStatus() {
      try {
        const response = await fetch(API_BASE_URL + "/api/health", { signal, cache: "no-store" });
        if (signal.aborted) return;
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
        const response = await fetch(API_BASE_URL + "/api/health/database", { signal, cache: "no-store" });
        if (signal.aborted) return;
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
  }, [revision]);

  function refresh() {
    setServer("checking");
    setDatabase("checking");
    setRevision((value) => value + 1);
  }
  return { server, database, refresh };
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
        <li><a className="menu-home" href={pages.demo.path} aria-current={page === pages.demo ? "page" : undefined}>
          {pages.demo.title}
        </a></li>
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
                  <td>{item === pages.performance || item === pages.assignments ? "결과 조회" : "시연용"}</td>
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

function Dashboard() {
  const [page, setPage] = useState(getCurrentPage);
  const [verifiedRoles, setVerifiedRoles] = useState<Partial<Record<Role, boolean>>>({});
  const { server, database, refresh } = useSystemStatus();
  const heading = useRef<HTMLHeadingElement>(null);
  const previousPage = useRef(page);

  useEffect(() => {
    function updatePage() {
      setPage(getCurrentPage());
    }
    window.addEventListener("hashchange", updatePage);
    return () => window.removeEventListener("hashchange", updatePage);
  }, []);

  useEffect(() => {
    document.title = `${page.title} | ${SYSTEM_NAME}`;
    if (previousPage.current !== page) heading.current?.focus();
    previousPage.current = page;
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
            <h1 tabIndex={-1} ref={heading}>{page.title}</h1>
            <nav aria-label="현재 위치">
              <ol className="breadcrumbs">
                <li><a href={pages.home.path}>홈</a></li>
                {page.group !== "홈" && <li>{page.group}</li>}
                <li aria-current="page">{page.title}</li>
              </ol>
            </nav>
          </div>

          {page === pages.home && <HomePage server={server} database={database} />}
          {page === pages.demo && <DemoGuide server={server} database={database} refresh={refresh}
            verifiedRoles={verifiedRoles} onVerify={(role, verified) => {
              setVerifiedRoles((current) => ({ ...current, [role]: verified }));
            }} />}
          {page === pages.staffing && <StaffingPage />}
          {page === pages.assignments && <AssignmentsPage />}
          {page === pages.evaluations && <EvaluationPage />}
          {page === pages.performance && <PerformancePage />}
        </main>
      </div>
    </>
  );
}

export default function App() {
  return <DemoSessionProvider><Dashboard /></DemoSessionProvider>;
}
