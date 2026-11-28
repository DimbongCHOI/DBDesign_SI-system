    SELECT m.evaluation_id AS 평가번호, m.round_id, m.employee_id, m.evaluation_type,
           m.evaluation_average, m.item_count
    FROM selected_round r
    JOIN DBPROJECT_PERF.PERF_EVALUATION_AVG_MV m ON m.round_id = r.round_id
    JOIN roster e ON e.employee_id = m.employee_id
