CREATE MATERIALIZED VIEW DBPROJECT_PERF.PERF_EVALUATION_AVG_MV
BUILD IMMEDIATE
REFRESH COMPLETE ON DEMAND
DISABLE QUERY REWRITE
AS
SELECT p.평가번호 AS evaluation_id, p.회차번호 AS round_id,
       p.피평가자직원번호 AS employee_id, p.평가유형 AS evaluation_type,
       AVG(i.평점) AS evaluation_average, COUNT(i.평가항목번호) AS item_count
FROM DBPROJECT_PERF.프로젝트평가 p
LEFT JOIN DBPROJECT_PERF.평가항목결과 i ON i.평가번호 = p.평가번호
GROUP BY p.평가번호, p.회차번호, p.피평가자직원번호, p.평가유형
