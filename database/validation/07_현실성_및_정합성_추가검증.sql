-- 07_현실성_및_정합성_추가검증.sql
-- 개선된 02 DML + 03 업무규칙 설치 이후의 읽기 전용 점검
-- 사용 전제: 별도의 새 작업 스키마에서 01 -> 개선 02 -> 03 설치 완료
-- 데이터 변경, COMMIT, ROLLBACK 없음.
SET SERVEROUTPUT ON SIZE UNLIMITED;
SET DEFINE OFF;

DECLARE
  n NUMBER;
  PROCEDURE expect_count(p_label VARCHAR2, p_query VARCHAR2, p_expected NUMBER) IS
  BEGIN
    EXECUTE IMMEDIATE p_query INTO n;
    IF n <> p_expected THEN
      RAISE_APPLICATION_ERROR(-20801, p_label || ': 예상=' || p_expected || ' 실제=' || n);
    END IF;
    DBMS_OUTPUT.PUT_LINE('PASS [' || p_label || '] ' || n);
  END;
  PROCEDURE expect_positive(p_label VARCHAR2, p_query VARCHAR2) IS
  BEGIN
    EXECUTE IMMEDIATE p_query INTO n;
    IF n <= 0 THEN
      RAISE_APPLICATION_ERROR(-20802, p_label || ': 실제=' || n);
    END IF;
    DBMS_OUTPUT.PUT_LINE('PASS [' || p_label || '] ' || n);
  END;
BEGIN
  expect_count('직원 100명', 'SELECT COUNT(*) FROM 직원', 100);
  expect_count('개발자 70명', 'SELECT COUNT(*) FROM 개발자', 70);
  expect_count('프로젝트 30건', 'SELECT COUNT(*) FROM 프로젝트', 30);
  expect_count('투입 190건', 'SELECT COUNT(*) FROM 프로젝트투입', 190);
  expect_count('투입요청 136건', 'SELECT COUNT(*) FROM 투입요청', 136);
  expect_count('평가 512건', 'SELECT COUNT(*) FROM 프로젝트평가', 512);
  expect_count('평가항목 결과 1024건', 'SELECT COUNT(*) FROM 평가항목결과', 1024);
  expect_count('고객평가 의뢰 16건', 'SELECT COUNT(*) FROM 고객평가의뢰', 16);
  expect_count('PM/PL에 초급·중급 없음',
    q'[SELECT COUNT(*) FROM 프로젝트투입 a JOIN 개발자 d ON d.직원번호=a.직원번호
        JOIN 직무 j ON j.직무번호=a.직무번호
        WHERE j.직무명 IN ('PM','PL') AND d.기술등급 NOT IN ('고급','특급')]',0);
  expect_count('고급·특급에 외부경력 누락 없음',
    q'[SELECT COUNT(*) FROM 개발자 d
        WHERE d.기술등급 IN ('고급','특급')
        AND NOT EXISTS (SELECT 1 FROM 외부경력 c WHERE c.직원번호=d.직원번호)]',0);
  expect_count('일반 투입의 요청번호 누락 없음',
    q'[SELECT COUNT(*) FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호
       WHERE j.직무명<>'PM' AND a.요청번호 IS NULL]',0);
  expect_count('투입 요청과 비율/직무/프로젝트 불일치 없음',
    q'[SELECT COUNT(*) FROM 프로젝트투입 a JOIN 투입요청 r ON r.요청번호=a.요청번호
       WHERE a.프로젝트번호<>r.프로젝트번호 OR a.직무번호<>r.직무번호
       OR a.투입률<>r.승인투입률]',0);
  expect_count('실제 투입이 승인 요청 기간을 벗어나지 않음',
    q'[SELECT COUNT(*) FROM 프로젝트투입 a
       JOIN 투입요청 r ON r.요청번호=a.요청번호
       JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호
       WHERE a.투입시작일<r.요청시작일 OR a.투입시작일>r.요청종료일
       OR NVL(a.투입종료일, p.종료예정일자)>r.요청종료일]',0);
  expect_count('직원번호의 연도-입사연도 불일치 없음',
    q'[SELECT COUNT(*) FROM 직원 WHERE SUBSTR(직원번호,2,4)<>TO_CHAR(입사일,'YYYY')]',0);
  -- 날짜별 PM 존재 여부를 검증한다. 단일 PM이 전체 기간을 덮어야 한다는 가정은 하지 않는다.
  -- 날짜별 중간 공백, 교체 PM의 인수인계 누락도 잡는다.
  expect_count('2026년 11~12월 진행 프로젝트 일별 PM 공백 없음',
    q'[WITH 기간 AS (
         SELECT DATE '2026-11-01' + LEVEL - 1 AS 기준일
         FROM dual CONNECT BY LEVEL <= 61
       )
       SELECT COUNT(*) FROM 프로젝트 p CROSS JOIN 기간 d
       WHERE d.기준일 BETWEEN p.착수일자 AND p.종료예정일자
         AND (p.종료일자 IS NULL OR d.기준일 <= p.종료일자)
         AND (p.중단상태 IS NULL OR p.중단상태 NOT IN ('보류','취소'))
         AND NOT EXISTS (
           SELECT 1 FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호
           WHERE a.프로젝트번호=p.프로젝트번호 AND j.직무명='PM'
             AND a.투입시작일<=d.기준일
             AND NVL(a.투입종료일,p.종료예정일자)>=d.기준일
         )]',0);
  expect_count('중복 PM 없음',
    q'[SELECT COUNT(*) FROM 프로젝트투입 a JOIN 프로젝트투입 b
      ON a.프로젝트번호=b.프로젝트번호 AND a.투입번호<b.투입번호
      JOIN 직무 ja ON ja.직무번호=a.직무번호
      JOIN 직무 jb ON jb.직무번호=b.직무번호
      WHERE ja.직무명='PM' AND jb.직무명='PM'
      AND a.투입시작일<=NVL(b.투입종료일,DATE '9999-12-31')
      AND b.투입시작일<=NVL(a.투입종료일,DATE '9999-12-31')]',0);
  expect_count('동시 투입률 100% 초과 시점 없음',
    q'[SELECT COUNT(*) FROM (
       SELECT s.직원번호,s.투입시작일
       FROM (SELECT DISTINCT 직원번호,투입시작일 FROM 프로젝트투입) s
       JOIN 프로젝트투입 b ON b.직원번호=s.직원번호
         AND b.투입시작일<=s.투입시작일
         AND NVL(b.투입종료일,DATE '9999-12-31')>=s.투입시작일
       GROUP BY s.직원번호,s.투입시작일
       HAVING SUM(b.투입률)>100)]',0);
  expect_positive('20% 투입 있음', 'SELECT COUNT(*) FROM 프로젝트투입 WHERE 투입률=20');
  expect_positive('50% 투입 있음', 'SELECT COUNT(*) FROM 프로젝트투입 WHERE 투입률=50');
  expect_positive('100% 투입 있음', 'SELECT COUNT(*) FROM 프로젝트투입 WHERE 투입률=100');
  expect_positive('중간 투입 있음',
    'SELECT COUNT(*) FROM 프로젝트투입 a JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호 WHERE a.투입시작일>p.착수일자');
  expect_positive('중도 종료 투입 있음',
    'SELECT COUNT(*) FROM 프로젝트투입 a JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호 WHERE a.투입종료일<p.종료예정일자');
  expect_count('요청상태 요청 2건', q'[SELECT COUNT(*) FROM 투입요청 WHERE 요청상태='요청']',2);
  expect_count('요청상태 반려 2건', q'[SELECT COUNT(*) FROM 투입요청 WHERE 요청상태='반려']',2);
  expect_count('요청상태 충원중 2건', q'[SELECT COUNT(*) FROM 투입요청 WHERE 요청상태='충원중']',2);
  expect_count('요청상태 충원완료 130건', q'[SELECT COUNT(*) FROM 투입요청 WHERE 요청상태='충원완료']',130);
  expect_count('휴직 직원 2명', q'[SELECT COUNT(*) FROM 직원 WHERE 재직상태='휴직']',2);
  expect_count('퇴사 직원 2명', q'[SELECT COUNT(*) FROM 직원 WHERE 재직상태='퇴사']',2);
  expect_count('관리자 계정 2개', q'[SELECT COUNT(*) FROM 계정 WHERE 시스템권한='ADMIN']',2);
  expect_count('입사연도 12개 분산', 'SELECT COUNT(DISTINCT TO_CHAR(입사일,''YYYY'')) FROM 직원',12);
  DBP_BR.check_all;
  DBMS_OUTPUT.PUT_LINE('PASS [DBP_BR.check_all] B01~B30 핵심 업무규칙 점검');
  DBMS_OUTPUT.PUT_LINE('===== 07 현실성 및 정합성 점검 통과 =====');
END;
/

-- 업무 시연용, 조회 전용: 프로젝트별 기술등급/투입 현황
SELECT p.프로젝트번호, p.프로젝트명, e.직원명, j.직무명,
       d.기술등급, a.투입률,
       TO_CHAR(a.투입시작일,'YYYY-MM-DD') AS 투입시작일,
       TO_CHAR(a.투입종료일,'YYYY-MM-DD') AS 투입종료일
FROM 프로젝트투입 a
JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호
JOIN 직원 e ON e.직원번호=a.직원번호
JOIN 개발자 d ON d.직원번호=a.직원번호
JOIN 직무 j ON j.직무번호=a.직무번호
WHERE p.프로젝트번호 IN ('P2026021','P2026022','P2026023','P2026024','P2026025','P2026026')
ORDER BY p.프로젝트번호,j.직무번호,e.직원번호;
