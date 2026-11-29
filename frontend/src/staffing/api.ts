const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export const statuses = ["요청", "충원중", "충원완료", "반려"] as const;
export type Status = typeof statuses[number];
export type Actor = { employee_id: string; role: "pm" | "manager" };
export type Project = {
  project_id: string; name: string; start_date: string; end_date: string;
  pm_id: string | null; pm_name: string | null;
};
export type Job = { job_id: number; name: string };
export type StaffingRequest = {
  request_id: number; project_id: string; project_name: string; requester_id: string;
  requester_name: string; job_id: number; job_name: string; requested_count: number;
  requested_rate: number; start_date: string; end_date: string; reason: string | null;
  status: Status; requested_at: string; approver_id: string | null; approver_name: string | null;
  approved_at: string | null; approved_count: number | null; approved_rate: number | null;
  approval_note: string | null; assigned_count: number;
};
export type Period = { start_date: string; end_date: string };
export type CreateInput = Period & {
  project_id: string; job_id: number; requested_count: number; requested_rate: number; reason: string;
};
export type ApproveInput = { approved_count: number; approved_rate: number };
export type AssignInput = Period & { employee_id: string };
export type Assignment = {
  assignment_id: number; employee_id: string; employee_name: string;
  start_date: string; end_date: string | null; rate: number;
};
export type Detail = StaffingRequest & { assignments: Assignment[] };
export type Candidate = {
  employee_id: string; employee_name: string; grade: string; required_skills_met: boolean;
  preferred_skill_count: number; minimum_remaining_rate: number; explanation: string;
  skills: { name: string; proficiency: string; experience_months: number }[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const dateOnly = (value: string) => value.slice(0, 10);

export async function api<T>(path: string, token: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetch(BASE_URL + "/api" + path, { ...options, headers, cache: "no-store" });
  if (!response.ok) {
    const body: { detail?: unknown } = await response.json().catch(() => ({}));
    const fallback = response.status === 422 ? "입력값과 기간을 확인해 주세요." : "요청을 처리하지 못했습니다.";
    throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : fallback);
  }
  return response.json();
}
