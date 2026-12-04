FROM DBPROJECT_PERF.프로젝트평가 p
LEFT JOIN DBPROJECT_PERF.평가항목결과 i ON i.평가번호 = p.평가번호
WHERE p.회차번호 = :round_id
  AND p.피평가자직원번호 = :employee_id
