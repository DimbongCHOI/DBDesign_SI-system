import { useState, type FormEvent } from "react";
import { dateOnly, type ApproveInput, type AssignInput, type Candidate, type CreateInput,
  type Detail, type Job, type Project } from "./api";

const rates = [20, 50, 100];
const field = (form: FormData, name: string) => String(form.get(name) ?? "");

function RateSelect({ name, initial, max = 100 }: { name: string; initial: number; max?: number }) {
  return (
    <select name={name} defaultValue={initial}>
      {rates.filter((rate) => rate <= max).map((rate) => <option key={rate} value={rate}>{rate}%</option>)}
    </select>
  );
}

export function CreateForm({ projects, jobs, busy, onSave }: {
  projects: Project[]; jobs: Job[]; busy: boolean; onSave: (data: CreateInput) => void;
}) {
  const [projectId, setProjectId] = useState("");
  const project = projects.find((item) => item.project_id === projectId);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    onSave({
      project_id: projectId, job_id: Number(field(form, "job_id")),
      requested_count: Number(field(form, "requested_count")), requested_rate: Number(field(form, "requested_rate")),
      start_date: field(form, "start_date"), end_date: field(form, "end_date"), reason: field(form, "reason"),
    });
  }
  return (
    <section className="panel" aria-labelledby="request-create">
      <h2 id="request-create">신규 인력 충원 요청</h2>
      {projects.length === 0 && <p className="panel-message">담당 PM으로 등록된 진행 프로젝트가 없습니다.</p>}
      <form onSubmit={submit}>
        <fieldset className="staffing-form" disabled={busy || projects.length === 0}>
          <label>프로젝트
            <select required value={projectId} onChange={(event) => setProjectId(event.target.value)}>
              <option value="">선택</option>
              {projects.map((item) => <option key={item.project_id} value={item.project_id}>
                {item.name} ({item.project_id})
              </option>)}
            </select>
          </label>
          <label>직무
            <select name="job_id" defaultValue="" required>
              <option value="">선택</option>
              {jobs.map((job) => <option key={job.job_id} value={job.job_id}>{job.name}</option>)}
            </select>
          </label>
          <label>필요인원<input name="requested_count" type="number" min={1} max={9999} defaultValue={1} required /></label>
          <label>요청투입률<RateSelect name="requested_rate" initial={100} /></label>
          <label>요청 시작일<input name="start_date" type="date" required
            min={project && dateOnly(project.start_date)} max={project && dateOnly(project.end_date)} /></label>
          <label>요청 종료일<input name="end_date" type="date" required
            min={project && dateOnly(project.start_date)} max={project && dateOnly(project.end_date)} /></label>
          <label className="staffing-wide">요청 사유<textarea name="reason" maxLength={500} rows={2} /></label>
          <div className="staffing-wide"><button type="submit">요청 등록</button></div>
        </fieldset>
      </form>
    </section>
  );
}

export function ApprovalForm({ detail, busy, onSave }: {
  detail: Detail; busy: boolean; onSave: (data: ApproveInput) => void;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    onSave({ approved_count: Number(field(form, "approved_count")), approved_rate: Number(field(form, "approved_rate")) });
  }
  return (
    <form onSubmit={submit}>
      <fieldset className="staffing-form staffing-inline" disabled={busy}>
        <label>승인인원<input name="approved_count" type="number" min={1}
          max={detail.requested_count} defaultValue={detail.requested_count} required /></label>
        <label>승인투입률<RateSelect name="approved_rate" max={detail.requested_rate} initial={detail.requested_rate} /></label>
        <button type="submit">승인</button>
      </fieldset>
    </form>
  );
}

export function AssignmentForm({ detail, candidates, busy, onSave }: {
  detail: Detail; candidates: Candidate[]; busy: boolean; onSave: (data: AssignInput) => void;
}) {
  const [selected, setSelected] = useState("");
  const start = dateOnly(detail.start_date);
  const end = dateOnly(detail.end_date);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const form = new FormData(event.currentTarget);
    onSave({ employee_id: selected, start_date: field(form, "start_date"), end_date: field(form, "end_date") });
  }
  if (candidates.length === 0) return <p className="panel-message" role="status">조건을 충족하는 개발자가 없습니다.</p>;
  return (
    <form onSubmit={submit}>
      <fieldset className="staffing-form staffing-inline candidate-form" disabled={busy}>
        <div className="table-scroll staffing-wide" tabIndex={0} role="region" aria-label="추천 개발자 결과">
          <table className="staffing-table">
            <thead><tr><th>선택</th><th>직원번호·이름</th><th>기술등급</th><th>필수·우대</th>
              <th>주요 보유기술</th><th>최소 잔여율</th><th>추천 근거</th></tr></thead>
            <tbody>{candidates.map((candidate) => (
              <tr key={candidate.employee_id}>
                <td><input type="radio" name="candidate" aria-label={`${candidate.employee_name} 선택`}
                  checked={selected === candidate.employee_id} onChange={() => setSelected(candidate.employee_id)} /></td>
                <td>{candidate.employee_id} {candidate.employee_name}</td>
                <td>{candidate.grade}</td>
                <td>{candidate.required_skills_met ? "충족" : "미충족"} / {candidate.preferred_skill_count}개</td>
                <td>{candidate.skills.map((skill) => `${skill.name} (${skill.proficiency}, ${skill.experience_months}개월)`).join(", ") || "—"}</td>
                <td>{candidate.minimum_remaining_rate}%</td><td>{candidate.explanation}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <label>배정 시작일<input name="start_date" type="date" min={start} max={end} defaultValue={start} required /></label>
        <label>배정 종료일<input name="end_date" type="date" min={start} max={end} defaultValue={end} required /></label>
        <button type="submit" disabled={!selected || busy}>선택 개발자 배정</button>
      </fieldset>
    </form>
  );
}
