-- 최종 읽기 전용 검증. F5 실행. 데이터 변경 없음.
SET SERVEROUTPUT ON SIZE UNLIMITED;
SELECT object_name, object_type, status
FROM user_objects
WHERE object_name='DBP_BR' OR object_name LIKE 'DBP_TR_%'
ORDER BY object_type,object_name;

SELECT p.프로젝트번호, p.프로젝트명,
       TO_CHAR(p.착수일자,'YYYY-MM-DD') 착수일,
       TO_CHAR(p.종료예정일자,'YYYY-MM-DD') 예정종료일,
       e.직원명 PM,
       TO_CHAR(a.투입시작일,'YYYY-MM-DD') PM시작일,
       NVL(TO_CHAR(a.투입종료일,'YYYY-MM-DD'),'예정종료일까지') PM종료일
FROM 프로젝트 p
JOIN 프로젝트투입 a ON a.프로젝트번호=p.프로젝트번호
JOIN 직무 j ON j.직무번호=a.직무번호 AND j.직무명='PM'
JOIN 직원 e ON e.직원번호=a.직원번호
WHERE p.프로젝트번호 BETWEEN 'P2026021' AND 'P2026030'
ORDER BY p.프로젝트번호;

-- 날짜별 PM 공백 상세 조회: 0행이어야 정상
WITH 기간 AS (
  SELECT DATE '2026-11-01' + LEVEL - 1 AS 기준일
  FROM dual CONNECT BY LEVEL <= 61
)
SELECT p.프로젝트번호, p.프로젝트명, TO_CHAR(d.기준일,'YYYY-MM-DD') AS PM공백일
FROM 프로젝트 p CROSS JOIN 기간 d
WHERE d.기준일 BETWEEN p.착수일자 AND p.종료예정일자
  AND (p.종료일자 IS NULL OR d.기준일 <= p.종료일자)
  AND (p.중단상태 IS NULL OR p.중단상태 NOT IN ('보류','취소'))
  AND NOT EXISTS (
    SELECT 1 FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호
    WHERE a.프로젝트번호=p.프로젝트번호 AND j.직무명='PM'
      AND a.투입시작일<=d.기준일
      AND NVL(a.투입종료일,p.종료예정일자)>=d.기준일
  )
ORDER BY p.프로젝트번호,d.기준일;

-- 패키지/트리거 컴파일 오류: 0행이어야 정상
SELECT name,type,line,position,text FROM user_errors
WHERE name='DBP_BR' OR name LIKE 'DBP_TR_%'
ORDER BY name,sequence;
