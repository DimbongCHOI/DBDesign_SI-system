from collections import defaultdict
from datetime import datetime

from .repository import Repository
from .schemas import Candidate, RequestDetail, Skill

GRADE = {"초급": 1, "중급": 2, "고급": 3, "특급": 4}
PROFICIENCY = {"하": 1, "중": 2, "상": 3}
OPEN_END = datetime(9999, 12, 31)


def peak_workload(start: datetime, end: datetime, allocations: list) -> int:
    events = []
    for begins, finishes, rate in allocations:
        left = max(start, begins)
        right = min(end, finishes if finishes is not None else OPEN_END)
        if left <= right:
            events.extend(((left, 0, rate), (right, 1, -rate)))
    running = peak = 0
    # Starts precede ends at the same DATE value, as in B09.
    for _, _, change in sorted(events):
        running += change
        peak = max(peak, running)
    return peak


def candidates(
    repo: Repository,
    request: RequestDetail,
    start: datetime,
    end: datetime,
    employee_id: str | None = None,
) -> list[Candidate]:
    assert request.approved_rate is not None
    requirements = {key: (kind, grade) for key, kind, grade in repo.requirements(request.request_id)}
    required = {key for key, (kind, _) in requirements.items() if kind == "필수"}
    preferred = set(requirements) - required
    assigned = {assignment.employee_id for assignment in request.assignments}
    developers = {}
    skills_by_employee = defaultdict(dict)
    for employee, name, grade, skill_id, skill_name, proficiency, months in repo.developers(employee_id):
        developers[employee] = (name, grade)
        if skill_id is not None:
            skills_by_employee[employee][skill_id] = Skill(
                name=skill_name, proficiency=proficiency, experience_months=months
            )
    workloads = defaultdict(list)
    for employee, begins, finishes, rate in repo.workloads(start, end, employee_id):
        workloads[employee].append((begins, finishes, rate))

    ranked = []
    for employee, (name, grade) in developers.items():
        if employee in assigned:
            continue
        skills = skills_by_employee[employee]
        matched = {
            key for key in skills.keys() & requirements.keys()
            if GRADE[grade] >= GRADE[requirements[key][1]]
        }
        remaining = 100 - peak_workload(start, end, workloads[employee])
        if not required <= matched or remaining < request.approved_rate:
            continue
        preferred_count = len(matched & preferred)
        proficiency = sum(PROFICIENCY[skills[key].proficiency] for key in matched)
        experience = sum(skills[key].experience_months for key in matched)
        major_skills = sorted(
            skills,
            key=lambda key: (
                key not in matched, key not in required,
                -PROFICIENCY[skills[key].proficiency], -skills[key].experience_months, skills[key].name,
            ),
        )
        candidate = Candidate(
            employee_id=employee, employee_name=name, grade=grade, required_skills_met=True,
            preferred_skill_count=preferred_count, skills=[skills[key] for key in major_skills[:5]],
            minimum_remaining_rate=remaining,
            explanation=(
                f"필수기술 {len(required)}/{len(required)}개 충족 · "
                f"우대기술 {preferred_count}개 · 관련 숙련도 합 {proficiency} · "
                f"관련 경험 {experience}개월 · 최소 잔여 {remaining}%"
            ),
        )
        ranked.append(((-preferred_count, -proficiency, -experience, -remaining, employee), candidate))
    return [candidate for _, candidate in sorted(ranked, key=lambda row: row[0])]
