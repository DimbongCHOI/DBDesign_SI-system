-- Phase 4 baseline. Bind :round_id (NUMBER) and :employee_id (VARCHAR2 or NULL).
-- Output is four ordered breakdown rows per employee; every score is an Oracle NUMBER.
WITH selected_round AS (
    SELECT 회차번호 AS round_id FROM DBPROJECT_DEMO.평가회차 WHERE 회차번호 = :round_id
), roster AS (
    SELECT 직원번호 AS employee_id, 직원명 AS employee_name
    FROM DBPROJECT_DEMO.직원
    WHERE :employee_id IS NULL OR 직원번호 = :employee_id
), evaluation_types AS (
    SELECT 'PM' AS evaluation_type, 1 AS type_order FROM DUAL
    UNION ALL SELECT '고객', 2 FROM DUAL
    UNION ALL SELECT '동료', 3 FROM DUAL
    UNION ALL SELECT '자기', 4 FROM DUAL
), evaluation_scores AS (
    -- The result PK allows at most one row per item in a given evaluation.
    SELECT p.평가번호, p.회차번호 AS round_id, p.피평가자직원번호 AS employee_id,
           p.평가유형 AS evaluation_type, AVG(i.평점) AS evaluation_average,
           COUNT(i.평가항목번호) AS item_count
    FROM selected_round r
    JOIN DBPROJECT_DEMO.프로젝트평가 p ON p.회차번호 = r.round_id
    JOIN roster e ON e.employee_id = p.피평가자직원번호
    LEFT JOIN DBPROJECT_DEMO.평가항목결과 i ON i.평가번호 = p.평가번호
    GROUP BY p.평가번호, p.회차번호, p.피평가자직원번호, p.평가유형
), type_scores AS (
    SELECT round_id, employee_id, evaluation_type, AVG(evaluation_average) AS average_score,
           COUNT(*) AS evaluation_count, COUNT(evaluation_average) AS scored_evaluation_count,
           SUM(item_count) AS item_count
    FROM evaluation_scores
    GROUP BY round_id, employee_id, evaluation_type
), components AS (
    SELECT r.round_id, e.employee_id, e.employee_name, t.evaluation_type, t.type_order,
           s.average_score, COALESCE(s.evaluation_count, 0) AS evaluation_count,
           COALESCE(s.scored_evaluation_count, 0) AS scored_evaluation_count,
           COALESCE(s.item_count, 0) AS item_count, w.가중치 AS base_weight
    FROM selected_round r
    CROSS JOIN roster e
    CROSS JOIN evaluation_types t
    LEFT JOIN type_scores s ON s.round_id = r.round_id AND s.employee_id = e.employee_id
                           AND s.evaluation_type = t.evaluation_type
    LEFT JOIN DBPROJECT_DEMO.평가유형가중치 w ON w.회차번호 = r.round_id
                                          AND w.평가유형 = t.evaluation_type
), with_external AS (
    SELECT components.*,
           MAX(CASE WHEN evaluation_type <> '자기' AND average_score IS NOT NULL THEN 1 ELSE 0 END)
               OVER (PARTITION BY employee_id) AS has_external
    FROM components
), included AS (
    SELECT with_external.*,
           CASE WHEN has_external = 1 AND average_score IS NOT NULL THEN base_weight END AS applied_weight
    FROM with_external
), totals AS (
    SELECT included.*,
           COALESCE(SUM(applied_weight) OVER (PARTITION BY employee_id), 0) AS effective_weight,
           SUM(average_score * applied_weight) OVER (PARTITION BY employee_id) AS weighted_sum,
           SUM(evaluation_count) OVER (PARTITION BY employee_id) AS total_evaluations,
           SUM(scored_evaluation_count) OVER (PARTITION BY employee_id) AS total_scored
    FROM included
), scores AS (
    SELECT totals.*,
           weighted_sum / NULLIF(effective_weight, 0) AS score,
           CASE WHEN total_evaluations = 0 THEN 'no_evaluation'
                WHEN total_scored = 0 THEN 'no_items'
                WHEN has_external = 0 THEN 'self_only'
                WHEN effective_weight = 0 THEN 'zero_weight'
                ELSE 'scored' END AS score_status
    FROM totals
)
SELECT round_id, employee_id, employee_name, evaluation_type,
       average_score, evaluation_count, scored_evaluation_count, item_count, base_weight, applied_weight,
       effective_weight, weighted_sum, score, ROUND(score, 2) AS display_score, score_status
FROM scores
ORDER BY score DESC NULLS LAST, employee_id, type_order
