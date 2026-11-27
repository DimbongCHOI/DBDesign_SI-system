import { useEffect, useState } from "react";

type ConnectionState = "checking" | "connected" | "unavailable";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

function App() {
  const [status, setStatus] = useState<ConnectionState>("checking");

  useEffect(() => {
    const controller = new AbortController();
    fetch(API_BASE_URL + "/api/health", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Health check failed");
        setStatus("connected");
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === "AbortError") return;
        setStatus("unavailable");
      });
    return () => controller.abort();
  }, []);

  const text =
    status === "connected"
      ? "FastAPI 연결됨"
      : status === "checking"
        ? "FastAPI 연결 확인 중..."
        : "FastAPI 연결 안 됨";

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand">DBDesign <span>SI System</span></div>
        <div className={"status " + status}>{text}</div>
      </header>
      <section className="hero">
        <div className="eyebrow">DATABASE DESIGN · FINAL PROJECT</div>
        <h1>사내 인력 · 프로젝트 · 평가 관리</h1>
        <p>
          React + FastAPI + Oracle 기반의 프로젝트 초기 개발환경입니다.
          공식 데모 기능은 다음 단계에서 실제 Oracle SQL과 연결합니다.
        </p>
      </section>
      <section className="cards" aria-label="공식 데모 시나리오">
        <article className="card">
          <div className="card-number">01 / URQ005</div>
          <h2>특정 시점 투입 현황</h2>
          <p>선택한 기준일에 참여 중인 프로젝트, 개발자, 직무와 투입률을 조회합니다.</p>
          <div className="planned">구현 예정 · 실제 DB 쿼리 미연결</div>
        </article>
        <article className="card">
          <div className="card-number">02 / URQ010</div>
          <h2>평가회차별 종합점수</h2>
          <p>평가 유형별 평균과 가중치 재분배 규칙을 반영해 점수를 계산합니다.</p>
          <div className="planned">구현 예정 · 실제 DB 쿼리 미연결</div>
        </article>
      </section>
      <footer>
        성능 검증: 복합/외래키 인덱스 · Materialized View (후속 단계)
      </footer>
    </main>
  );
}

export default App;
