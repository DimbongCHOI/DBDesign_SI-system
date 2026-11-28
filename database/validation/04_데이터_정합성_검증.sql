-- 04_데이터_정합성_검증.sql / 현재 DB 상태를 변경하지 않는 읽기 전용 점검
-- 03 설치 후 같은 스키마에서 F5로 실행. 데이터를 삭제/수정하지 않음.
-- 아래 검사는 현재 데이터의 정합성을 진단함. 규칙을 어기는 입력의 차단은 03(패키지·트리거)에서 수행함.
-- 단위: 위반건수 = 0 이어야 정상 (계획·승인 관련 규칙은 정책에 따라 결과 검토)
-- B11: 정의서상 PM을 제외한 일반 투입은 요청번호 필수 (02 적재 데이터는 모두 충족).
SET PAGESIZE 100;
SET LINESIZE 200;
COLUMN 코드 FORMAT A5;
COLUMN 검사규칙 FORMAT A48;
COLUMN 위반건수 FORMAT 999999;

WITH subtype AS (
  SELECT 직원번호, '개발자' AS 직원구분 FROM 개발자
  UNION ALL SELECT 직원번호, '마케팅직원' FROM 마케팅직원
  UNION ALL SELECT 직원번호, '경영관리직원' FROM 경영관리직원
  UNION ALL SELECT 직원번호, '연구개발직원' FROM 연구개발직원
),
peaks AS (
  SELECT s.직원번호, s.투입시작일, SUM(b.투입률) AS 합계투입률
  FROM (SELECT DISTINCT 직원번호, 투입시작일 FROM 프로젝트투입) s
  JOIN 프로젝트투입 b ON b.직원번호=s.직원번호
    AND b.투입시작일<=s.투입시작일
    AND NVL(b.투입종료일,DATE '9999-12-31')>=s.투입시작일
  GROUP BY s.직원번호, s.투입시작일
),
assignments AS (
  SELECT 요청번호, COUNT(*) AS 실투입 FROM 프로젝트투입
  WHERE 요청번호 IS NOT NULL GROUP BY 요청번호
),
weights AS (
  SELECT 회차번호, COUNT(*) AS 가중치개수, SUM(가중치) AS 합계
  FROM 평가유형가중치 GROUP BY 회차번호
)
SELECT 'B01' AS 코드, '직원구분-서브타입 불일치' AS 검사규칙,
  (SELECT COUNT(*) FROM 직원 e WHERE (SELECT COUNT(*) FROM subtype s WHERE s.직원번호=e.직원번호) <> 1 OR (SELECT COUNT(*) FROM subtype s WHERE s.직원번호=e.직원번호 AND s.직원구분=e.직원구분) <> 1) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B02' AS 코드, '퇴사 후 남아 있는 투입' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 직원 e ON e.직원번호=a.직원번호 WHERE e.재직상태='퇴사' AND (a.투입시작일>e.퇴사일 OR NVL(a.투입종료일,DATE '9999-12-31')>e.퇴사일)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B03' AS 코드, '외부경력 종료일이 입사일 이후' AS 검사규칙,
  (SELECT COUNT(*) FROM 외부경력 x JOIN 직원 e ON e.직원번호=x.직원번호 WHERE x.근무종료일>=e.입사일) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B04' AS 코드, '인력계획이 프로젝트 기간 밖' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트인력계획 r JOIN 프로젝트 p ON p.프로젝트번호=r.프로젝트번호 WHERE r.계획시작일<p.착수일자 OR r.계획종료일>p.종료예정일자) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B05' AS 코드, '투입요청 요청자가 해당 시점 PM 아님' AS 검사규칙,
  (SELECT COUNT(*) FROM 투입요청 r WHERE NOT EXISTS (SELECT 1 FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호 WHERE a.프로젝트번호=r.프로젝트번호 AND a.직원번호=r.요청자직원번호 AND j.직무명='PM' AND a.투입시작일<=CAST(r.요청일시 AS DATE) AND NVL(a.투입종료일,DATE '9999-12-31')>=CAST(r.요청일시 AS DATE))) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B06' AS 코드, '중단/종료 뒤 생성된 투입요청' AS 검사규칙,
  (SELECT COUNT(*) FROM 투입요청 r JOIN 프로젝트 p ON p.프로젝트번호=r.프로젝트번호 WHERE (p.종료일자 IS NOT NULL AND CAST(r.요청일시 AS DATE)>p.종료일자) OR (p.중단상태='취소' AND CAST(r.요청일시 AS DATE)>=p.종료일자)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B07' AS 코드, '재직 아닌 직원의 새 투입' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 직원 e ON e.직원번호=a.직원번호 WHERE (e.재직상태='퇴사' AND a.투입시작일>e.퇴사일) OR (e.입사일>a.투입시작일)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B08' AS 코드, '투입 기간 프로젝트 범위 이탈' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호 WHERE a.투입시작일<p.착수일자 OR a.투입시작일>p.종료예정일자 OR (a.투입종료일 IS NOT NULL AND a.투입종료일>NVL(p.종료일자,p.종료예정일자))) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B09' AS 코드, '동시 투입률 100% 초과 시점' AS 검사규칙,
  (SELECT COUNT(*) FROM peaks WHERE 합계투입률>100) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B10' AS 코드, '동일 기간 PM 중복' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 프로젝트투입 b ON a.프로젝트번호=b.프로젝트번호 AND a.투입번호<b.투입번호 JOIN 직무 ja ON ja.직무번호=a.직무번호 JOIN 직무 jb ON jb.직무번호=b.직무번호 WHERE ja.직무명='PM' AND jb.직무명='PM' AND a.투입시작일<=NVL(b.투입종료일,DATE '9999-12-31') AND b.투입시작일<=NVL(a.투입종료일,DATE '9999-12-31')) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B11' AS 코드, '일반 투입의 요청번호 누락' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호 WHERE a.요청번호 IS NULL AND j.직무명<>'PM') AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B12' AS 코드, '투입과 요청의 프로젝트/직무/비율 불일치' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 투입요청 r ON r.요청번호=a.요청번호 WHERE a.프로젝트번호<>r.프로젝트번호 OR a.직무번호<>r.직무번호 OR a.투입률<>r.승인투입률 OR r.요청상태 NOT IN ('충원중','충원완료')) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B13' AS 코드, '요청별 실제 투입인원 승인 초과' AS 검사규칙,
  (SELECT COUNT(*) FROM 투입요청 r LEFT JOIN assignments x ON x.요청번호=r.요청번호 WHERE NVL(x.실투입,0)>NVL(r.승인인원,0)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B14' AS 코드, '충원완료인데 승인인원 미달' AS 검사규칙,
  (SELECT COUNT(*) FROM 투입요청 r LEFT JOIN assignments x ON x.요청번호=r.요청번호 WHERE r.요청상태='충원완료' AND NVL(x.실투입,0)<>r.승인인원) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B15' AS 코드, '고객평가의뢰-발주처/PM 관계 불일치' AS 검사규칙,
  (SELECT COUNT(*) FROM 고객평가의뢰 c JOIN 프로젝트 p ON p.프로젝트번호=c.프로젝트번호 JOIN 고객사담당자 k ON k.고객사담당자번호=c.고객사담당자번호 JOIN 프로젝트투입 a ON a.투입번호=c."담당PM투입번호" JOIN 직무 j ON j.직무번호=a.직무번호 WHERE p.종료일자 IS NULL OR p.중단상태 IS NOT NULL OR p.발주처번호 IS NULL OR p.발주처번호<>k.발주처번호 OR a.프로젝트번호<>c.프로젝트번호 OR j.직무명<>'PM') AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B16' AS 코드, '평가회차 기간 중복 (쌍)' AS 검사규칙,
  (SELECT COUNT(*) FROM 평가회차 a JOIN 평가회차 b ON a.회차번호<b.회차번호 AND a.시작일<=b.종료일 AND b.시작일<=a.종료일) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B17' AS 코드, '등록된 평가회차 가중치 4종/합계 위반' AS 검사규칙,
  (SELECT COUNT(*) FROM (SELECT e.회차번호 FROM 프로젝트평가 e LEFT JOIN weights w ON w.회차번호=e.회차번호 GROUP BY e.회차번호, w.가중치개수, w.합계 HAVING NVL(w.가중치개수,0)<>4 OR NVL(w.합계,0)<>100)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B18' AS 코드, '프로젝트평가 대상/시점 불일치' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트평가 e JOIN 프로젝트 p ON p.프로젝트번호=e.프로젝트번호 JOIN 평가회차 r ON r.회차번호=e.회차번호 WHERE p.종료일자 IS NULL OR p.중단상태 IS NOT NULL OR e.평가일자<=p.종료일자 OR e.평가일자<r.시작일 OR e.평가일자>r.종료일 OR NOT EXISTS (SELECT 1 FROM 프로젝트투입 a WHERE a.프로젝트번호=e.프로젝트번호 AND a.직원번호=e.피평가자직원번호)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B19' AS 코드, '평가유형-서브타입 불일치' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트평가 e LEFT JOIN 고객평가 c ON c.평가번호=e.평가번호 LEFT JOIN PM평가 m ON m.평가번호=e.평가번호 LEFT JOIN 동료평가 p ON p.평가번호=e.평가번호 LEFT JOIN 자기평가 s ON s.평가번호=e.평가번호 WHERE (CASE WHEN c.평가번호 IS NOT NULL THEN 1 ELSE 0 END+CASE WHEN m.평가번호 IS NOT NULL THEN 1 ELSE 0 END+CASE WHEN p.평가번호 IS NOT NULL THEN 1 ELSE 0 END+CASE WHEN s.평가번호 IS NOT NULL THEN 1 ELSE 0 END)<>1 OR (e.평가유형='고객' AND c.평가번호 IS NULL) OR (e.평가유형='PM' AND m.평가번호 IS NULL) OR (e.평가유형='동료' AND p.평가번호 IS NULL) OR (e.평가유형='자기' AND s.평가번호 IS NULL)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B20' AS 코드, '고객평가 의뢰 미회신/프로젝트 불일치' AS 검사규칙,
  (SELECT COUNT(*) FROM 고객평가 c JOIN 프로젝트평가 e ON e.평가번호=c.평가번호 JOIN 고객평가의뢰 r ON r.의뢰번호=c.의뢰번호 WHERE r.회신일자 IS NULL OR r.프로젝트번호<>e.프로젝트번호) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B21' AS 코드, '동일 의뢰의 동일인 고객평가 중복' AS 검사규칙,
  (SELECT COUNT(*) FROM (SELECT c.의뢰번호, e.피평가자직원번호 FROM 고객평가 c JOIN 프로젝트평가 e ON e.평가번호=c.평가번호 GROUP BY c.의뢰번호,e.피평가자직원번호 HAVING COUNT(*)>1)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B22' AS 코드, 'PM평가자 자격/피평가자 PM 불가 위반' AS 검사규칙,
  (SELECT COUNT(*) FROM PM평가 x JOIN 프로젝트평가 e ON e.평가번호=x.평가번호 JOIN 프로젝트투입 a ON a.투입번호=x.평가자투입번호 JOIN 직무 j ON j.직무번호=a.직무번호 WHERE j.직무명<>'PM' OR a.프로젝트번호<>e.프로젝트번호 OR a.직원번호=e.피평가자직원번호 OR EXISTS (SELECT 1 FROM 프로젝트투입 target JOIN 직무 jt ON jt.직무번호=target.직무번호 WHERE target.프로젝트번호=e.프로젝트번호 AND target.직원번호=e.피평가자직원번호 AND jt.직무명='PM')) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B23' AS 코드, '동료평가자 자격/자기 자신 평가' AS 검사규칙,
  (SELECT COUNT(*) FROM 동료평가 x JOIN 프로젝트평가 e ON e.평가번호=x.평가번호 JOIN 프로젝트투입 a ON a.투입번호=x.평가자투입번호 JOIN 직무 j ON j.직무번호=a.직무번호 WHERE a.프로젝트번호<>e.프로젝트번호 OR a.직원번호=e.피평가자직원번호 OR j.직무명='PM') AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B24' AS 코드, '동일 프로젝트-동일직원 자기평가 중복' AS 검사규칙,
  (SELECT COUNT(*) FROM (SELECT e.프로젝트번호,e.피평가자직원번호 FROM 자기평가 x JOIN 프로젝트평가 e ON e.평가번호=x.평가번호 GROUP BY e.프로젝트번호,e.피평가자직원번호 HAVING COUNT(*)>1)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B25' AS 코드, '확정 회차의 평가항목 결과 누락' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트평가 e JOIN 평가회차 r ON r.회차번호=e.회차번호 WHERE r.확정여부='Y' AND (SELECT COUNT(*) FROM 평가항목결과 z WHERE z.평가번호=e.평가번호)<>(SELECT COUNT(*) FROM 평가항목)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B26' AS 코드, '완료 프로젝트의 열린/미래 투입' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호 WHERE p.종료일자 IS NOT NULL AND (a.투입시작일>p.종료일자 OR a.투입종료일 IS NULL OR a.투입종료일>p.종료일자)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B27' AS 코드, '평가 결과가 0개 또는 미완성' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트평가 e WHERE (SELECT COUNT(*) FROM 평가항목결과 z WHERE z.평가번호=e.평가번호)<>(SELECT COUNT(*) FROM 평가항목)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B28' AS 코드, '요청 처리자 중 경영관리직원 아님' AS 검사규칙,
  (SELECT COUNT(*) FROM 투입요청 r WHERE r.처리자직원번호 IS NOT NULL AND NOT EXISTS (SELECT 1 FROM 경영관리직원 m WHERE m.직원번호=r.처리자직원번호)) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B29' AS 코드, '퇴사·휴직 직원의 진행중 배정' AS 검사규칙,
  (SELECT COUNT(*) FROM 프로젝트투입 a JOIN 직원 e ON e.직원번호=a.직원번호 WHERE e.재직상태 IN ('퇴사','휴직') AND a.투입종료일 IS NULL) AS 위반건수 FROM DUAL
UNION ALL
SELECT 'B30' AS 코드, '고객사담당자 전화/이메일 둘 다 없음' AS 검사규칙,
  (SELECT COUNT(*) FROM 고객사담당자 WHERE 전화번호 IS NULL AND 이메일 IS NULL) AS 위반건수 FROM DUAL
ORDER BY 코드;

-- 위반 B11 상세: 최초 PM을 제외한 일반 투입인데 요청번호가 빠진 경우
SELECT a.투입번호, a.프로젝트번호, a.직원번호, j.직무명,
       a.투입시작일, a.투입률, a.요청번호
FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호
WHERE a.요청번호 IS NULL AND j.직무명<>'PM'
ORDER BY a.투입번호 FETCH FIRST 30 ROWS ONLY;

-- 위반 B09 상세: 모든 투입 시작시점에서 실제 동시 투입률 집계
WITH peaks AS (
  SELECT s.직원번호, s.투입시작일, SUM(b.투입률) AS 합계투입률
  FROM (SELECT DISTINCT 직원번호,투입시작일 FROM 프로젝트투입) s
  JOIN 프로젝트투입 b ON b.직원번호=s.직원번호
   AND b.투입시작일<=s.투입시작일
   AND NVL(b.투입종료일, DATE '9999-12-31')>=s.투입시작일
  GROUP BY s.직원번호,s.투입시작일
)
SELECT * FROM peaks WHERE 합계투입률>100 ORDER BY 직원번호,투입시작일;
