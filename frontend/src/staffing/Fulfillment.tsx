import type { StaffingRequest } from "./api";

export default function Fulfillment({ status, assigned_count, approved_count }: Pick<StaffingRequest,
  "status" | "assigned_count" | "approved_count">) {
  const tone = status === "충원완료" ? "ok" : status === "반려" ? "failed" : "check";
  return (
    <div className="fulfillment">
      <strong className={`status-label status-${tone}`}>{status}</strong>
      <span>배정 {assigned_count}명 · 승인 {approved_count === null ? "대기" : `${approved_count}명`}</span>
      {approved_count !== null && approved_count > 0 &&
        <progress aria-label="승인 인원 대비 실제 배정" value={assigned_count} max={approved_count} />}
    </div>
  );
}
