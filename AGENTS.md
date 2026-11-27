# Codex / Coding Agent Instructions

## Objective
Implement a web-based SI company personnel, project assignment, and evaluation dashboard using **React + TypeScript + Vite**, **Python + FastAPI**, and **Oracle Free 26ai**.

## Source of truth (strict precedence)
1. **Final construction DDL, DML, packages and triggers** from the validated construction stage, once added under `database/`.
2. Construction-stage implementation/test report.
3. Project design report for workflows, requirements, and the **two** official demos.
4. Older database definition/design ERD only for historical intent; it is outdated.

The verified construction stage is described as **27 tables and 38 foreign keys**. The older design-stage documents mention 25 tables: **do not generate schemas or column names from that older ERD**. If final SQL files are not in this repository, mark the schema-dependent work as BLOCKED; do not hallucinate columns, queries, or stored procedure signatures.

## Required scope
- Official demo #1 (URQ005): assignments/projects active on a selected historical date, with roles and assignment rate.
- Official demo #2 (URQ010): weighted score by evaluation round, including missing-type reweighting rules.
- Performance comparison related to those demos: function-based/composite indexes, FK indexes and optionally a materialized view, with actual execution plan, buffers, reads, execution timing, and identical results checks.
- Staffing request workflow is an OPTIONAL enhancement, not a third official demo.

## Workflow
- First inspect source files and explain the plan, impacted files and validation steps.
- Implement ONE phase at a time. Never claim tests passed without running them.
- Prefer readable small modules and tests. Keep SQL explicitly reviewable rather than replacing proven Oracle procedures with duplicate Python logic.
- Show all schema/SQL assumptions. Use bind variables; never concatenate untrusted input into SQL.
- Do not modify the final DDL/DML, existing DB logic, or database schema unless specifically approved.
- Never run DROP, TRUNCATE, mass DELETE/UPDATE or other destructive statements on the original `DBPROJECT` schema.
- Performance test data must live in an isolated test schema, never the original construction DB.
- No production DB connection is available to Codex by default. A successful local test is not a substitute for Oracle integration validation.
- Include explicit rollback and test-data reset instructions for DB-changing demo flows.
- Reply and document results in Korean.

## Security
- Never commit .env, Oracle credentials, HMAC keys, real resident registration numbers, or raw personal data dumps.
- Use `backend/.env.example` with placeholders; secrets must be passed locally or through a secret manager.
- Do not expose low-level Oracle error messages or credentials in an API response.
- If authentication is later added, use a proper server-side authentication mechanism. A client-supplied employee id alone is NOT authorization.
- Follow the existing DB business rules; do not bypass triggers or fabricate successful responses.

## Architecture conventions
- API prefix: `/api`.
- Backend: `backend/app` (FastAPI), Python 3.11+.
- Frontend: `frontend/src` (React/TypeScript), Node 22.12+.
- Python Oracle driver: `python-oracledb`, default Thin mode; require working local DSN.
- Start with read-only official demo queries, then performance tests. Treat workflow writes as an optional later phase.
- In documentation, separate IMPLEMENTED, PLANNED and VERIFIED functionality clearly.
