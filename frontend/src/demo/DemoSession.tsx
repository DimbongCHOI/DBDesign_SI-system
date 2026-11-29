import { createContext, useContext, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError, type Actor } from "../staffing/api";

export type DemoIdentity = { actor: Actor; token: string };
type Role = Actor["role"];

const roleLabels: Record<Role, string> = { pm: "프로젝트 PM", manager: "경영관리직원" };
const SessionContext = createContext<{
  identity: DemoIdentity | null;
  setIdentity: (identity: DemoIdentity | null) => void;
} | null>(null);

export function DemoSessionProvider({ children }: { children: ReactNode }) {
  const [identity, setIdentity] = useState<DemoIdentity | null>(null);
  return <SessionContext.Provider value={{ identity, setIdentity }}>{children}</SessionContext.Provider>;
}

function Login({ title, requiredRole, onLogin }: {
  title: string; requiredRole?: Role; onLogin: (identity: DemoIdentity) => void;
}) {
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const form = event.currentTarget;
    const token = String(new FormData(form).get("token") ?? "").trim();
    form.reset();
    if (!/^[A-Za-z0-9_-]{32,256}$/.test(token)) {
      setFailure("인증 실패 · 시연 토큰 형식을 확인해 주세요.");
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setFailure("");
    try {
      const actor = await api<Actor>("/staffing/session", token, { signal: controller.signal });
      if (!controller.signal.aborted) onLogin({ actor, token });
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError) {
        const label = error.status === 401 ? "인증 실패" : error.status === 403 ? "권한 부족" :
          error.status === 503 ? "시연 서비스 확인 필요" : "로그인 오류";
        setFailure(`${label} · ${error.message}`);
      } else {
        setFailure("FastAPI에 연결할 수 없습니다. 서버 실행 상태를 확인한 후 다시 시도해 주세요.");
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="demo-login">
      <h2 id="demo-login">{title}</h2>
      <form className="search-form" onSubmit={submit}>
        <label>{requiredRole ? `${roleLabels[requiredRole]} 시연 토큰` : "시연 토큰"}
          <input name="token" type="password" autoComplete="off" required disabled={busy} />
        </label>
        <button type="submit" disabled={busy}>로그인</button>
      </form>
      {busy && <p role="status" className="panel-message">시연 DB에서 인증을 확인하는 중입니다.</p>}
      {failure && <p role="alert" className="staffing-feedback staffing-error">{failure}</p>}
    </section>
  );
}

export function DemoAccess({ title, requiredRole, children }: {
  title: string; requiredRole?: Role; children: (identity: DemoIdentity) => ReactNode;
}) {
  const session = useContext(SessionContext);
  if (!session) throw new Error("DemoSessionProvider is missing");
  const { identity, setIdentity } = session;
  if (!identity) return <Login title={title} requiredRole={requiredRole} onLogin={setIdentity} />;

  const allowed = !requiredRole || identity.actor.role === requiredRole;
  return (
    <>
      <div className="staffing-toolbar">
        <strong>{roleLabels[identity.actor.role]} · {identity.actor.employee_id}</strong>
        <button type="button" className="secondary-button" onClick={() => setIdentity(null)}>로그아웃</button>
      </div>
      {allowed ? children(identity) :
        <p role="alert" className="staffing-feedback staffing-error">
          권한 부족 · {requiredRole && roleLabels[requiredRole]} 역할이 필요합니다. 로그아웃 후 해당 토큰으로 로그인해 주세요.
        </p>}
    </>
  );
}
