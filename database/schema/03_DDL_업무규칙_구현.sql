-- 03_DDL_업무규칙_구현.sql / Oracle Database Free 26ai / 작업 스키마 예: DBPROJECT
-- 반드시 01(테이블 생성) -> 02(테스트 데이터 적재) 완료 뒤 같은 스키마에서 최초 1회 실행.
-- 기존 데이터 변경 없음. 패키지/트리거만 설치하며 DDL은 Oracle에서 자동 COMMIT됨.
-- Oracle 변이 테이블(ORA-04091) 방지: 행 트리거에서는 자기 테이블을 조회하지 않고,
-- 집계/다중행 검사는 compound trigger의 AFTER STATEMENT에서 수행한다.
-- 날짜/직무/평가유형 기준은 01_DDL_테이블_및_제약조건_생성.sql과 04_데이터_정합성_검증.sql(B01~B30)과 같음.
-- 주의: 03을 먼저 설치한 뒤 빈 테이블에 02를 적재하는 순서는 지원하지 않음.
-- 주의: 공용 스키마 연결로 직접 SQL을 실행하면 '행위자 신원'을 신뢰할 수 없어
--       직원별 조회 권한/ADMIN/PM 인증은 애플리케이션 인증 및 DB GRANT/VPD에서 처리해야 함.
--       본 파일은 데이터 무결성 중심; 등록/퇴사/종료 등의 원자적 절차를 제공함.

SET DEFINE OFF;
SET SERVEROUTPUT ON SIZE UNLIMITED;

-- 직원번호 자동 채번: 01에서 생성한 시퀀스를 재사용한다. (기존 DB에 03만 적용할 때는 안전하게 초기화)
-- E + 입사연도(YYYY) + 순번(001~999). 기존 직원번호는 변경하지 않는다.
-- 이 시퀀스는 최초 설치 시에만 생성하며, 03 재실행 시 재생성하지 않는다.
-- 한 해 999명을 초과하거나 전체 연도에 걸쳐 999번까지 소진하면 명시적 오류로 중단한다.
DECLARE
  l_exists NUMBER;
  l_start NUMBER;
BEGIN
  SELECT COUNT(*) INTO l_exists FROM USER_SEQUENCES WHERE SEQUENCE_NAME='DBP_EMP_NO_SEQ';
  IF l_exists=0 THEN
    SELECT NVL(MAX(TO_NUMBER(SUBSTR(직원번호,6,3))),0)+1 INTO l_start FROM 직원;
    IF l_start>999 THEN
      RAISE_APPLICATION_ERROR(-20540,'직원번호 3자리 순번 공간 부족');
    END IF;
    EXECUTE IMMEDIATE 'CREATE SEQUENCE DBP_EMP_NO_SEQ START WITH '||l_start||' INCREMENT BY 1 MAXVALUE 999 NOCYCLE NOCACHE';
  END IF;
END;
/

CREATE OR REPLACE PACKAGE DBP_BR AUTHID DEFINER AS
  FUNCTION is_registering RETURN BOOLEAN; -- 내부 업무절차 여부를 읽기만 허용
  FUNCTION is_lifecycle RETURN BOOLEAN;
  PROCEDURE check_subtypes;
  PROCEDURE check_staff;
  PROCEDURE check_projects;
  PROCEDURE check_requests;
  PROCEDURE check_assignments;
  PROCEDURE check_customer;
  PROCEDURE check_rounds;
  PROCEDURE check_weights;
  PROCEDURE check_eval_base;
  PROCEDURE check_eval_child;
  PROCEDURE check_eval_complete;
  PROCEDURE check_all;
  PROCEDURE check_finish(p_round IN NUMBER);
  PROCEDURE subtype_is(p_employee IN VARCHAR2, p_type IN VARCHAR2);
  PROCEDURE eval_is(p_eval IN NUMBER, p_type IN VARCHAR2);
  PROCEDURE eval_editable(p_eval IN NUMBER);
  PROCEDURE round_editable(p_round IN NUMBER);
  PROCEDURE register_employee(
    p_id IN VARCHAR2, p_name IN VARCHAR2, p_cipher IN VARCHAR2,
    p_rrn_hash IN VARCHAR2, p_education IN VARCHAR2,
    p_hire_date IN DATE, p_type IN VARCHAR2, p_child_value IN VARCHAR2,
    p_login IN VARCHAR2, p_password_hash IN VARCHAR2,
    p_email IN VARCHAR2 DEFAULT NULL
  );
  PROCEDURE retire_employee(p_id IN VARCHAR2, p_retire_date IN DATE);
  PROCEDURE leave_employee(p_id IN VARCHAR2, p_leave_date IN DATE);
  PROCEDURE delete_unstarted_project(p_project IN VARCHAR2);
  PROCEDURE close_project(p_project IN VARCHAR2, p_end_date IN DATE,
                          p_cancel IN CHAR DEFAULT 'N');
  PROCEDURE finalize_round(p_round IN NUMBER);
  PROCEDURE approve_request(p_manager IN VARCHAR2, p_request IN NUMBER,
                            p_count IN NUMBER, p_rate IN NUMBER);
  PROCEDURE complete_request(p_manager IN VARCHAR2, p_request IN NUMBER);
  PROCEDURE auto_complete_requests;
  PROCEDURE login_eligible(p_employee IN VARCHAR2);
END DBP_BR;
/
SHOW ERRORS PACKAGE DBP_BR;

CREATE OR REPLACE PACKAGE BODY DBP_BR AS
  -- 외부에서 값을 설정할 수 없는 내부 상태. 세션별 패키지 변수.
  g_registering BOOLEAN := FALSE;
  g_lifecycle BOOLEAN := FALSE;
  FUNCTION is_registering RETURN BOOLEAN IS
  BEGIN RETURN g_registering; END;
  FUNCTION is_lifecycle RETURN BOOLEAN IS
  BEGIN RETURN g_lifecycle; END;
  PROCEDURE assert_zero(p_name IN VARCHAR2, p_count IN NUMBER, p_err IN PLS_INTEGER) IS
  BEGIN
    IF p_count <> 0 THEN
      RAISE_APPLICATION_ERROR(p_err, p_name || ': 위반 ' || p_count || '건');
    END IF;
  END;

  PROCEDURE check_subtypes IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 직원 e
    WHERE (SELECT COUNT(*) FROM (
      SELECT 직원번호,'개발자' AS kind FROM 개발자
      UNION ALL SELECT 직원번호,'마케팅직원' FROM 마케팅직원
      UNION ALL SELECT 직원번호,'경영관리직원' FROM 경영관리직원
      UNION ALL SELECT 직원번호,'연구개발직원' FROM 연구개발직원
    ) s WHERE s.직원번호=e.직원번호) <> 1
    OR (SELECT COUNT(*) FROM (
      SELECT 직원번호,'개발자' AS kind FROM 개발자
      UNION ALL SELECT 직원번호,'마케팅직원' FROM 마케팅직원
      UNION ALL SELECT 직원번호,'경영관리직원' FROM 경영관리직원
      UNION ALL SELECT 직원번호,'연구개발직원' FROM 연구개발직원
    ) s WHERE s.직원번호=e.직원번호 AND s.kind=e.직원구분) <> 1;
    assert_zero('B01 직원/서브타입', n, -20501);
  END;

  PROCEDURE check_staff IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n
    FROM 외부경력 x JOIN 직원 e ON e.직원번호=x.직원번호
    WHERE x.근무종료일 >= e.입사일;
    assert_zero('B03 외부경력/입사일', n, -20503);

    SELECT COUNT(*) INTO n
    FROM 프로젝트투입 a JOIN 직원 e ON e.직원번호=a.직원번호
    WHERE e.재직상태='퇴사'
      AND (a.투입시작일>e.퇴사일
           OR NVL(a.투입종료일,DATE '9999-12-31')>e.퇴사일);
    assert_zero('B02 퇴사 후 투입', n, -20502);

    SELECT COUNT(*) INTO n
    FROM 프로젝트투입 a JOIN 직원 e ON e.직원번호=a.직원번호
    WHERE a.투입시작일 < e.입사일;
    assert_zero('B07 입사 이전 투입', n, -20507);

    SELECT COUNT(*) INTO n
    FROM 프로젝트투입 a JOIN 직원 e ON e.직원번호=a.직원번호
    WHERE e.재직상태 IN ('퇴사','휴직') AND a.투입종료일 IS NULL;
    assert_zero('B29 비재직 열린 투입', n, -20529);
  END;

  PROCEDURE check_projects IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 프로젝트인력계획 r
    JOIN 프로젝트 p ON p.프로젝트번호=r.프로젝트번호
    WHERE r.계획시작일<p.착수일자 OR r.계획종료일>p.종료예정일자;
    assert_zero('B04 인력계획 기간', n, -20504);

    SELECT COUNT(*) INTO n FROM 프로젝트투입 a
    JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호
    WHERE a.투입시작일<p.착수일자
       OR a.투입시작일>p.종료예정일자
       OR (a.투입종료일 IS NOT NULL
           AND a.투입종료일>NVL(p.종료일자,p.종료예정일자));
    assert_zero('B08 투입/프로젝트 기간', n, -20508);

    SELECT COUNT(*) INTO n FROM 프로젝트투입 a
    JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호
    WHERE p.종료일자 IS NOT NULL
      AND (a.투입시작일>p.종료일자 OR a.투입종료일 IS NULL
           OR a.투입종료일>p.종료일자);
    assert_zero('B26 완료 프로젝트 잔여 투입', n, -20526);

    SELECT COUNT(*) INTO n FROM 투입요청 r
    JOIN 프로젝트 p ON p.프로젝트번호=r.프로젝트번호
    WHERE (p.종료일자 IS NOT NULL AND CAST(r.요청일시 AS DATE)>p.종료일자)
       OR (p.중단상태='취소' AND CAST(r.요청일시 AS DATE)>=p.종료일자);
    assert_zero('B06 종료 후 요청', n, -20506);
  END;

  PROCEDURE check_requests IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 투입요청 r
    WHERE NOT EXISTS (
      SELECT 1 FROM 프로젝트투입 a JOIN 직무 j ON j.직무번호=a.직무번호
      WHERE a.프로젝트번호=r.프로젝트번호
        AND a.직원번호=r.요청자직원번호 AND j.직무명='PM'
        AND a.투입시작일<=CAST(r.요청일시 AS DATE)
        AND NVL(a.투입종료일, DATE '9999-12-31')>=CAST(r.요청일시 AS DATE)
    );
    assert_zero('B05 요청자 PM 자격', n, -20505);

    SELECT COUNT(*) INTO n FROM 투입요청 r
    JOIN 프로젝트 p ON p.프로젝트번호=r.프로젝트번호
    WHERE (p.종료일자 IS NOT NULL AND CAST(r.요청일시 AS DATE)>p.종료일자)
       OR (p.중단상태='취소' AND CAST(r.요청일시 AS DATE)>=p.종료일자);
    assert_zero('B06 종료 후 요청', n, -20506);

    SELECT COUNT(*) INTO n FROM 프로젝트투입 a
    JOIN 투입요청 r ON r.요청번호=a.요청번호
    WHERE a.프로젝트번호<>r.프로젝트번호
       OR a.직무번호<>r.직무번호
       OR a.투입률<>r.승인투입률
       OR r.요청상태 NOT IN ('충원중','충원완료');
    assert_zero('B12 투입/승인 불일치', n, -20512);

    -- 승인 요청 기간을 벗어난 투입 차단.
    -- 투입종료일 NULL은 프로젝트 종료예정일까지 열린 배정으로 해석한다.
    -- 따라서 요청종료일 축소 시 열린 투입도 반드시 재검증한다.
    SELECT COUNT(*) INTO n FROM 프로젝트투입 a
    JOIN 투입요청 r ON r.요청번호=a.요청번호
    JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호
    WHERE a.투입시작일 < r.요청시작일
       OR a.투입시작일 > r.요청종료일
       OR NVL(a.투입종료일, p.종료예정일자) > r.요청종료일;
    assert_zero('B12 승인 요청 기간 이탈', n, -20512);

    SELECT COUNT(*) INTO n FROM 투입요청 r
    WHERE (SELECT COUNT(*) FROM 프로젝트투입 a WHERE a.요청번호=r.요청번호)
          > NVL(r.승인인원,0);
    assert_zero('B13 승인 인원 초과', n, -20513);

    SELECT COUNT(*) INTO n FROM 투입요청 r
    WHERE r.요청상태='충원완료'
      AND (SELECT COUNT(*) FROM 프로젝트투입 a WHERE a.요청번호=r.요청번호)
          <> r.승인인원;
    assert_zero('B14 충원완료 인원 불일치', n, -20514);
  END;

  PROCEDURE check_assignments IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 프로젝트투입 a
    JOIN 직무 j ON j.직무번호=a.직무번호
    WHERE a.요청번호 IS NULL AND j.직무명<>'PM';
    assert_zero('B11 일반 투입 요청번호', n, -20511);

    SELECT COUNT(*) INTO n FROM (
      SELECT s.직원번호,s.투입시작일
      FROM (SELECT DISTINCT 직원번호,투입시작일 FROM 프로젝트투입) s
      JOIN 프로젝트투입 b ON b.직원번호=s.직원번호
        AND b.투입시작일<=s.투입시작일
        AND NVL(b.투입종료일, DATE '9999-12-31')>=s.투입시작일
      GROUP BY s.직원번호,s.투입시작일
      HAVING SUM(b.투입률)>100
    );
    assert_zero('B09 동시 투입률 100%', n, -20509);

    SELECT COUNT(*) INTO n FROM 프로젝트투입 a
    JOIN 프로젝트투입 b
      ON a.프로젝트번호=b.프로젝트번호 AND a.투입번호<b.투입번호
    JOIN 직무 ja ON ja.직무번호=a.직무번호
    JOIN 직무 jb ON jb.직무번호=b.직무번호
    WHERE ja.직무명='PM' AND jb.직무명='PM'
      AND a.투입시작일<=NVL(b.투입종료일, DATE '9999-12-31')
      AND b.투입시작일<=NVL(a.투입종료일, DATE '9999-12-31');
    assert_zero('B10 기간 중복 PM', n, -20510);

    check_staff;
    check_projects;
    check_requests;
  END;

  PROCEDURE check_customer IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 고객평가의뢰 c
    JOIN 프로젝트 p ON p.프로젝트번호=c.프로젝트번호
    JOIN 고객사담당자 k ON k.고객사담당자번호=c.고객사담당자번호
    JOIN 프로젝트투입 a ON a.투입번호=c."담당PM투입번호"
    JOIN 직무 j ON j.직무번호=a.직무번호
    WHERE p.종료일자 IS NULL OR p.중단상태 IS NOT NULL
       OR p.발주처번호 IS NULL OR p.발주처번호<>k.발주처번호
       OR a.프로젝트번호<>c.프로젝트번호 OR j.직무명<>'PM';
    assert_zero('B15 고객평가의뢰 관계', n, -20515);

    SELECT COUNT(*) INTO n FROM 고객평가 c
    JOIN 프로젝트평가 e ON e.평가번호=c.평가번호
    JOIN 고객평가의뢰 r ON r.의뢰번호=c.의뢰번호
    WHERE r.회신일자 IS NULL OR r.프로젝트번호<>e.프로젝트번호;
    assert_zero('B20 고객평가 회신/프로젝트', n, -20520);
  END;

  PROCEDURE check_weights IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM (
      SELECT e.회차번호 FROM 프로젝트평가 e
      LEFT JOIN (SELECT 회차번호,COUNT(*) cnt,SUM(가중치) total
                 FROM 평가유형가중치 GROUP BY 회차번호) w
        ON w.회차번호=e.회차번호
      GROUP BY e.회차번호,w.cnt,w.total
      HAVING NVL(w.cnt,0)<>4 OR NVL(w.total,0)<>100
    );
    assert_zero('B17 평가회차 가중치 100%', n, -20517);
  END;

  PROCEDURE check_rounds IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 평가회차 a JOIN 평가회차 b
      ON a.회차번호<b.회차번호 AND a.시작일<=b.종료일
     AND b.시작일<=a.종료일;
    assert_zero('B16 평가회차 기간 중복', n, -20516);

    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    JOIN 평가회차 r ON r.회차번호=e.회차번호
    WHERE r.확정여부='Y'
      AND (SELECT COUNT(*) FROM 평가항목결과 z
           WHERE z.평가번호=e.평가번호) <> (SELECT COUNT(*) FROM 평가항목);
    assert_zero('B25 확정 후 평가항목 미완성', n, -20525);
  END;

  PROCEDURE check_eval_base IS
    n NUMBER;
  BEGIN
    check_weights;
    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    JOIN 프로젝트 p ON p.프로젝트번호=e.프로젝트번호
    JOIN 평가회차 r ON r.회차번호=e.회차번호
    WHERE p.종료일자 IS NULL OR p.중단상태 IS NOT NULL
       OR e.평가일자<=p.종료일자
       OR e.평가일자<r.시작일 OR e.평가일자>r.종료일
       OR NOT EXISTS (SELECT 1 FROM 프로젝트투입 a
                      WHERE a.프로젝트번호=e.프로젝트번호
                        AND a.직원번호=e.피평가자직원번호);
    assert_zero('B18 평가 대상/시점', n, -20518);
  END;

  PROCEDURE check_eval_child IS
    n NUMBER;
  BEGIN
    -- 기존 부모에 다른 유형의 자식이 연결되는 것을 즉시 금지.
    -- 부모 생성 직후 자식이 아직 없는 중간상태는 여기서 허용하고 회차 확정 때 검사.
    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    LEFT JOIN 고객평가 c ON c.평가번호=e.평가번호
    LEFT JOIN PM평가 m ON m.평가번호=e.평가번호
    LEFT JOIN 동료평가 d ON d.평가번호=e.평가번호
    LEFT JOIN 자기평가 s ON s.평가번호=e.평가번호
    WHERE (c.평가번호 IS NOT NULL AND e.평가유형<>'고객')
       OR (m.평가번호 IS NOT NULL AND e.평가유형<>'PM')
       OR (d.평가번호 IS NOT NULL AND e.평가유형<>'동료')
       OR (s.평가번호 IS NOT NULL AND e.평가유형<>'자기');
    assert_zero('B19 평가 자식유형 오류', n, -20519);

    SELECT COUNT(*) INTO n FROM (
      SELECT c.의뢰번호,e.피평가자직원번호
      FROM 고객평가 c JOIN 프로젝트평가 e ON e.평가번호=c.평가번호
      GROUP BY c.의뢰번호,e.피평가자직원번호 HAVING COUNT(*)>1
    );
    assert_zero('B21 동일 고객평가 중복', n, -20521);

    SELECT COUNT(*) INTO n FROM PM평가 x
    JOIN 프로젝트평가 e ON e.평가번호=x.평가번호
    JOIN 프로젝트투입 a ON a.투입번호=x.평가자투입번호
    JOIN 직무 j ON j.직무번호=a.직무번호
    WHERE j.직무명<>'PM' OR a.프로젝트번호<>e.프로젝트번호
       OR a.직원번호=e.피평가자직원번호
       OR EXISTS (SELECT 1 FROM 프로젝트투입 target
                  JOIN 직무 jt ON jt.직무번호=target.직무번호
                  WHERE target.프로젝트번호=e.프로젝트번호
                    AND target.직원번호=e.피평가자직원번호
                    AND jt.직무명='PM');
    assert_zero('B22 PM평가자/피평가자', n, -20522);

    SELECT COUNT(*) INTO n FROM 동료평가 x
    JOIN 프로젝트평가 e ON e.평가번호=x.평가번호
    JOIN 프로젝트투입 a ON a.투입번호=x.평가자투입번호
    JOIN 직무 j ON j.직무번호=a.직무번호
    WHERE a.프로젝트번호<>e.프로젝트번호
       OR a.직원번호=e.피평가자직원번호 OR j.직무명='PM';
    assert_zero('B23 동료평가자 자격', n, -20523);

    SELECT COUNT(*) INTO n FROM (
      SELECT e.프로젝트번호,e.피평가자직원번호
      FROM 자기평가 x JOIN 프로젝트평가 e ON e.평가번호=x.평가번호
      GROUP BY e.프로젝트번호,e.피평가자직원번호 HAVING COUNT(*)>1
    );
    assert_zero('B24 자기평가 중복', n, -20524);

    -- 추가 중복: 동일 평가자→동일 피평가자 PM/동료평가가 복수인 경우.
    SELECT COUNT(*) INTO n FROM (
      SELECT e.프로젝트번호,e.피평가자직원번호,x.평가자투입번호
      FROM PM평가 x JOIN 프로젝트평가 e ON e.평가번호=x.평가번호
      GROUP BY e.프로젝트번호,e.피평가자직원번호,x.평가자투입번호
      HAVING COUNT(*)>1
    );
    assert_zero('PM평가 중복', n, -20532);

    SELECT COUNT(*) INTO n FROM (
      SELECT e.프로젝트번호,e.피평가자직원번호,x.평가자투입번호
      FROM 동료평가 x JOIN 프로젝트평가 e ON e.평가번호=x.평가번호
      GROUP BY e.프로젝트번호,e.피평가자직원번호,x.평가자투입번호
      HAVING COUNT(*)>1
    );
    assert_zero('동료평가 중복', n, -20533);
    check_customer;
  END;

  PROCEDURE check_eval_complete IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    LEFT JOIN 고객평가 c ON c.평가번호=e.평가번호
    LEFT JOIN PM평가 m ON m.평가번호=e.평가번호
    LEFT JOIN 동료평가 d ON d.평가번호=e.평가번호
    LEFT JOIN 자기평가 s ON s.평가번호=e.평가번호
    WHERE (CASE WHEN c.평가번호 IS NOT NULL THEN 1 ELSE 0 END
         + CASE WHEN m.평가번호 IS NOT NULL THEN 1 ELSE 0 END
         + CASE WHEN d.평가번호 IS NOT NULL THEN 1 ELSE 0 END
         + CASE WHEN s.평가번호 IS NOT NULL THEN 1 ELSE 0 END) <> 1
       OR (e.평가유형='고객' AND c.평가번호 IS NULL)
       OR (e.평가유형='PM' AND m.평가번호 IS NULL)
       OR (e.평가유형='동료' AND d.평가번호 IS NULL)
       OR (e.평가유형='자기' AND s.평가번호 IS NULL);
    assert_zero('B19 평가 서브타입 완전성', n, -20519);

    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    WHERE (SELECT COUNT(*) FROM 평가항목결과 z WHERE z.평가번호=e.평가번호)
          <> (SELECT COUNT(*) FROM 평가항목);
    assert_zero('B27 평가항목 결과 완전성', n, -20527);
  END;

  PROCEDURE check_finish(p_round IN NUMBER) IS
    n NUMBER;
    t NUMBER;
  BEGIN
    SELECT COUNT(*),NVL(SUM(가중치),0) INTO n,t
    FROM 평가유형가중치 WHERE 회차번호=p_round;
    IF n<>4 OR t<>100 THEN
      RAISE_APPLICATION_ERROR(-20517,'회차 확정 불가: 평가 가중치 4개/합계 100 필요');
    END IF;

    SELECT COUNT(*) INTO n FROM 프로젝트평가 e WHERE e.회차번호=p_round;
    IF n=0 THEN
      RAISE_APPLICATION_ERROR(-20530,'회차 확정 불가: 평가가 없음');
    END IF;

    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    LEFT JOIN 고객평가 c ON c.평가번호=e.평가번호
    LEFT JOIN PM평가 m ON m.평가번호=e.평가번호
    LEFT JOIN 동료평가 d ON d.평가번호=e.평가번호
    LEFT JOIN 자기평가 s ON s.평가번호=e.평가번호
    WHERE e.회차번호=p_round AND
      ((CASE WHEN c.평가번호 IS NOT NULL THEN 1 ELSE 0 END
       + CASE WHEN m.평가번호 IS NOT NULL THEN 1 ELSE 0 END
       + CASE WHEN d.평가번호 IS NOT NULL THEN 1 ELSE 0 END
       + CASE WHEN s.평가번호 IS NOT NULL THEN 1 ELSE 0 END) <> 1
       OR (e.평가유형='고객' AND c.평가번호 IS NULL)
       OR (e.평가유형='PM' AND m.평가번호 IS NULL)
       OR (e.평가유형='동료' AND d.평가번호 IS NULL)
       OR (e.평가유형='자기' AND s.평가번호 IS NULL));
    assert_zero('회차 확정: B19 서브타입', n, -20519);

    SELECT COUNT(*) INTO n FROM 프로젝트평가 e
    WHERE e.회차번호=p_round
      AND (SELECT COUNT(*) FROM 평가항목결과 z WHERE z.평가번호=e.평가번호)
          <> (SELECT COUNT(*) FROM 평가항목);
    assert_zero('회차 확정: B27 평가항목', n, -20527);
  END;

  PROCEDURE check_all IS
    n NUMBER;
  BEGIN
    check_subtypes;
    check_assignments;
    check_customer;
    check_rounds;
    check_eval_base;
    check_eval_child;
    check_eval_complete;
    SELECT COUNT(*) INTO n FROM 고객사담당자
    WHERE 전화번호 IS NULL AND 이메일 IS NULL;
    assert_zero('B30 고객사 연락처', n, -20531);
  END;

  PROCEDURE subtype_is(p_employee IN VARCHAR2, p_type IN VARCHAR2) IS
    l_type 직원.직원구분%TYPE;
  BEGIN
    SELECT 직원구분 INTO l_type FROM 직원 WHERE 직원번호=p_employee;
    IF l_type<>p_type THEN
      RAISE_APPLICATION_ERROR(-20501, '직원구분과 서브타입 불일치: '||p_employee);
    END IF;
  END;

  PROCEDURE round_editable(p_round IN NUMBER) IS
    l_conf CHAR(1);
  BEGIN
    SELECT 확정여부 INTO l_conf FROM 평가회차 WHERE 회차번호=p_round FOR UPDATE;
    IF l_conf='Y' THEN
      RAISE_APPLICATION_ERROR(-20525, '확정된 평가회차 변경 불가');
    END IF;
  END;

  PROCEDURE eval_editable(p_eval IN NUMBER) IS
    l_round NUMBER;
  BEGIN
    SELECT 회차번호 INTO l_round FROM 프로젝트평가 WHERE 평가번호=p_eval;
    round_editable(l_round);
  END;

  PROCEDURE eval_is(p_eval IN NUMBER, p_type IN VARCHAR2) IS
    l_kind 프로젝트평가.평가유형%TYPE;
  BEGIN
    SELECT 평가유형 INTO l_kind FROM 프로젝트평가 WHERE 평가번호=p_eval;
    IF l_kind<>p_type THEN
      RAISE_APPLICATION_ERROR(-20519, '평가유형/서브타입 불일치');
    END IF;
    eval_editable(p_eval);
  END;

  PROCEDURE register_employee(
    p_id IN VARCHAR2,p_name IN VARCHAR2,p_cipher IN VARCHAR2,
    p_rrn_hash IN VARCHAR2,p_education IN VARCHAR2,
    p_hire_date IN DATE,p_type IN VARCHAR2,p_child_value IN VARCHAR2,
    p_login IN VARCHAR2,p_password_hash IN VARCHAR2,
    p_email IN VARCHAR2 DEFAULT NULL
  ) IS
    l_id 직원.직원번호%TYPE;
  BEGIN
    IF g_registering THEN
      RAISE_APPLICATION_ERROR(-20535,'중첩 등록 불가');
    END IF;
    SAVEPOINT br_register_save;
    g_registering:=TRUE;
    BEGIN
      INSERT INTO 직원(직원번호,직원명,주민등록번호,주민등록번호해시,
                       최종학력,입사일,직원구분,이메일)
      VALUES(p_id,p_name,p_cipher,p_rrn_hash,p_education,p_hire_date,p_type,p_email)
      RETURNING 직원번호 INTO l_id;
      CASE p_type
        WHEN '개발자' THEN
          INSERT INTO 개발자(직원번호,기술등급) VALUES(l_id,p_child_value);
        WHEN '마케팅직원' THEN
          INSERT INTO 마케팅직원(직원번호,담당영역) VALUES(l_id,p_child_value);
        WHEN '경영관리직원' THEN
          INSERT INTO 경영관리직원(직원번호,직책) VALUES(l_id,p_child_value);
        WHEN '연구개발직원' THEN
          INSERT INTO 연구개발직원(직원번호,연구분야) VALUES(l_id,p_child_value);
        ELSE
          RAISE_APPLICATION_ERROR(-20501,'잘못된 직원 유형');
      END CASE;
      INSERT INTO 계정(직원번호,"로그인ID",비밀번호해시)
      VALUES(l_id,p_login,p_password_hash);
      check_subtypes;
      g_registering:=FALSE;
    EXCEPTION WHEN OTHERS THEN
      g_registering:=FALSE;
      ROLLBACK TO br_register_save;
      RAISE;
    END;
    -- COMMIT은 호출자 책임. 오류 발생시 호출자가 트랜잭션을 ROLLBACK해야 함.
  END;

  PROCEDURE retire_employee(p_id IN VARCHAR2,p_retire_date IN DATE) IS
    l_status 직원.재직상태%TYPE;
  BEGIN
    SELECT 재직상태 INTO l_status FROM 직원 WHERE 직원번호=p_id FOR UPDATE;
    IF l_status='퇴사' THEN
      RAISE_APPLICATION_ERROR(-20536,'이미 퇴사한 직원');
    END IF;
    -- 미래 투입을 삭제하려면 해당 요청의 '충원완료' 상태를 먼저 해제한다.
    SAVEPOINT br_retire_save;
    g_lifecycle:=TRUE;
    BEGIN
      UPDATE 투입요청 r SET 요청상태='충원중'
      WHERE 요청상태='충원완료' AND EXISTS (
        SELECT 1 FROM 프로젝트투입 a
        WHERE a.요청번호=r.요청번호 AND a.직원번호=p_id
          AND a.투입시작일>p_retire_date);
      DELETE FROM 프로젝트투입
      WHERE 직원번호=p_id AND 투입시작일>p_retire_date;
      UPDATE 프로젝트투입 SET 투입종료일=p_retire_date
      WHERE 직원번호=p_id AND 투입시작일<=p_retire_date
        AND (투입종료일 IS NULL OR 투입종료일>p_retire_date);
      UPDATE 직원 SET 재직상태='퇴사',퇴사일=p_retire_date WHERE 직원번호=p_id;
      g_lifecycle:=FALSE;
    EXCEPTION WHEN OTHERS THEN
      g_lifecycle:=FALSE;
      ROLLBACK TO br_retire_save;
      RAISE;
    END;
  END;

  PROCEDURE leave_employee(p_id IN VARCHAR2,p_leave_date IN DATE) IS
    l_status 직원.재직상태%TYPE;
  BEGIN
    SELECT 재직상태 INTO l_status FROM 직원 WHERE 직원번호=p_id FOR UPDATE;
    IF l_status<>'재직' THEN
      RAISE_APPLICATION_ERROR(-20536,'재직 중인 직원만 휴직 처리 가능');
    END IF;
    SAVEPOINT br_leave_save;
    g_lifecycle:=TRUE;
    BEGIN
      UPDATE 투입요청 r SET 요청상태='충원중'
      WHERE 요청상태='충원완료' AND EXISTS (
        SELECT 1 FROM 프로젝트투입 a
        WHERE a.요청번호=r.요청번호 AND a.직원번호=p_id
          AND a.투입시작일>p_leave_date);
      DELETE FROM 프로젝트투입
      WHERE 직원번호=p_id AND 투입시작일>p_leave_date;
      UPDATE 프로젝트투입 SET 투입종료일=p_leave_date
      WHERE 직원번호=p_id AND 투입시작일<=p_leave_date
        AND (투입종료일 IS NULL OR 투입종료일>p_leave_date);
      UPDATE 직원 SET 재직상태='휴직',퇴사일=NULL WHERE 직원번호=p_id;
      g_lifecycle:=FALSE;
    EXCEPTION WHEN OTHERS THEN
      g_lifecycle:=FALSE;
      ROLLBACK TO br_leave_save;
      RAISE;
    END;
  END;

  PROCEDURE delete_unstarted_project(p_project IN VARCHAR2) IS
    l_start DATE;
    n NUMBER;
  BEGIN
    SELECT 착수일자 INTO l_start FROM 프로젝트
    WHERE 프로젝트번호=p_project FOR UPDATE;
    IF l_start <= TRUNC(SYSDATE) THEN
      RAISE_APPLICATION_ERROR(-20543,'이미 착수한 프로젝트는 삭제할 수 없음');
    END IF;
    SELECT COUNT(*) INTO n FROM 프로젝트평가 WHERE 프로젝트번호=p_project;
    IF n>0 THEN
      RAISE_APPLICATION_ERROR(-20543,'평가 이력이 있는 프로젝트는 삭제할 수 없음');
    END IF;
    SELECT COUNT(*) INTO n FROM 프로젝트투입
    WHERE 프로젝트번호=p_project AND 투입시작일<=TRUNC(SYSDATE);
    IF n>0 THEN
      RAISE_APPLICATION_ERROR(-20543,'실제 시작된 투입이 있는 프로젝트는 삭제할 수 없음');
    END IF;
    SELECT COUNT(*) INTO n FROM 고객평가의뢰 WHERE 프로젝트번호=p_project;
    IF n>0 THEN
      RAISE_APPLICATION_ERROR(-20543,'고객평가 의뢰가 존재하면 삭제할 수 없음');
    END IF;
    SAVEPOINT br_delete_project_save;
    g_lifecycle:=TRUE;
    BEGIN
      UPDATE 투입요청 SET 요청상태='충원중'
      WHERE 프로젝트번호=p_project AND 요청상태='충원완료';
      -- 일반 투입 → 요청 → 초기 PM 순으로 삭제: 요청의 PM 자격 검사 유지.
      DELETE FROM 프로젝트투입
      WHERE 프로젝트번호=p_project AND 요청번호 IS NOT NULL;
      DELETE FROM 투입요청 WHERE 프로젝트번호=p_project;
      DELETE FROM 프로젝트투입 WHERE 프로젝트번호=p_project;
      DELETE FROM 프로젝트인력계획 WHERE 프로젝트번호=p_project;
      DELETE FROM 프로젝트요구기술 WHERE 프로젝트번호=p_project;
      DELETE FROM 프로젝트 WHERE 프로젝트번호=p_project;
      g_lifecycle:=FALSE;
    EXCEPTION WHEN OTHERS THEN
      g_lifecycle:=FALSE;
      ROLLBACK TO br_delete_project_save;
      RAISE;
    END;
  END;

  PROCEDURE close_project(p_project IN VARCHAR2,p_end_date IN DATE,
                          p_cancel IN CHAR DEFAULT 'N') IS
    l_start DATE;
    l_status VARCHAR2(10);
  BEGIN
    IF p_cancel NOT IN ('Y','N') OR p_cancel IS NULL THEN
      RAISE_APPLICATION_ERROR(-20537,'취소 여부는 Y/N');
    END IF;
    SELECT 착수일자,중단상태 INTO l_start,l_status FROM 프로젝트
    WHERE 프로젝트번호=p_project FOR UPDATE;
    IF p_end_date<l_start AND p_cancel='N' THEN
      RAISE_APPLICATION_ERROR(-20537,'정상 종료일은 착수일 이후여야 함');
    END IF;
    SAVEPOINT br_close_save;
    g_lifecycle:=TRUE;
    BEGIN
      UPDATE 투입요청 r SET 요청상태='충원중'
      WHERE r.프로젝트번호=p_project AND r.요청상태='충원완료'
        AND EXISTS(SELECT 1 FROM 프로젝트투입 a WHERE a.요청번호=r.요청번호
                   AND a.투입시작일>p_end_date);
      DELETE FROM 프로젝트투입
      WHERE 프로젝트번호=p_project AND 투입시작일>p_end_date;
      UPDATE 프로젝트투입 SET 투입종료일=p_end_date
      WHERE 프로젝트번호=p_project AND 투입시작일<=p_end_date
        AND (투입종료일 IS NULL OR 투입종료일>p_end_date);
      UPDATE 프로젝트 SET 종료일자=p_end_date,
        중단상태=CASE WHEN p_cancel='Y' THEN '취소' ELSE NULL END
      WHERE 프로젝트번호=p_project;
      g_lifecycle:=FALSE;
    EXCEPTION WHEN OTHERS THEN
      g_lifecycle:=FALSE;
      ROLLBACK TO br_close_save;
      RAISE;
    END;
  END;

  PROCEDURE finalize_round(p_round IN NUMBER) IS
    l_status CHAR(1);
  BEGIN
    SELECT 확정여부 INTO l_status FROM 평가회차 WHERE 회차번호=p_round FOR UPDATE;
    IF l_status='Y' THEN
      RAISE_APPLICATION_ERROR(-20525,'이미 확정된 회차');
    END IF;
    check_finish(p_round);
    UPDATE 평가회차 SET 확정여부='Y',확정일시=SYSTIMESTAMP
    WHERE 회차번호=p_round;
  END;

  PROCEDURE approve_request(p_manager IN VARCHAR2, p_request IN NUMBER,
                            p_count IN NUMBER, p_rate IN NUMBER) IS
    n NUMBER;
    l_rate NUMBER;
    l_count NUMBER;
    l_status 투입요청.요청상태%TYPE;
  BEGIN
    SELECT COUNT(*) INTO n FROM 경영관리직원 m
    JOIN 직원 e ON e.직원번호=m.직원번호
    WHERE m.직원번호=p_manager AND e.재직상태='재직';
    IF n<>1 THEN RAISE_APPLICATION_ERROR(-20541,'경영관리 재직 직원만 승인 가능'); END IF;
    SELECT 요청투입률,필요인원,요청상태 INTO l_rate,l_count,l_status
    FROM 투입요청 WHERE 요청번호=p_request FOR UPDATE;
    IF l_status<>'요청' THEN
      RAISE_APPLICATION_ERROR(-20540,'요청 상태에서만 승인 가능');
    END IF;
    IF p_count<1 OR p_count>l_count OR p_rate>l_rate
       OR p_rate NOT IN (20,50,100) THEN
      RAISE_APPLICATION_ERROR(-20541,'승인 인원/투입률 범위 위반');
    END IF;
    UPDATE 투입요청 SET 요청상태='충원중', 처리자직원번호=p_manager,
      처리일시=SYSTIMESTAMP, 승인인원=p_count, 승인투입률=p_rate,
      처리의견=CASE WHEN p_count<필요인원 OR p_rate<요청투입률
                    THEN '일부 승인' ELSE '승인' END
    WHERE 요청번호=p_request;
  END;

  PROCEDURE complete_request(p_manager IN VARCHAR2, p_request IN NUMBER) IS
    n NUMBER;
    l_manager VARCHAR2(8);
    l_status 투입요청.요청상태%TYPE;
  BEGIN
    SELECT COUNT(*) INTO n FROM 경영관리직원 m
    JOIN 직원 e ON e.직원번호=m.직원번호
    WHERE m.직원번호=p_manager AND e.재직상태='재직';
    IF n<>1 THEN RAISE_APPLICATION_ERROR(-20541,'경영관리 재직 직원만 완료 가능'); END IF;
    SELECT 처리자직원번호,요청상태 INTO l_manager,l_status
    FROM 투입요청 WHERE 요청번호=p_request FOR UPDATE;
    IF l_status='충원완료' THEN
      RETURN; -- 자동 완료 이후 동일 완료 호출은 무해하게 처리
    ELSIF l_status<>'충원중' THEN
      RAISE_APPLICATION_ERROR(-20540,'충원중 상태만 완료 가능');
    END IF;
    -- 승인 당시의 처리자와 처리일시를 보존한다.
    UPDATE 투입요청 SET 요청상태='충원완료'
    WHERE 요청번호=p_request;
    -- B14: 연결된 인원이 승인인원에 못 미치면 문장 단계 검사에서 자동 거부.
  END;

  -- AFTER STATEMENT of 프로젝트투입: 충원중 요청의 승인인원 충족 시 자동 완료.
  -- 최초 승인 처리자/처리일시는 덮어쓰지 않는다.
  -- 행 트리거에서 투입 테이블을 조회하면 ORA-04091이 발생할 수 있으므로
  -- 반드시 DBP_TR_ASSIGN의 AFTER STATEMENT에서 호출한다.
  PROCEDURE auto_complete_requests IS
  BEGIN
    UPDATE 투입요청 r
       SET 요청상태='충원완료'
     WHERE r.요청상태='충원중'
       AND r.승인인원 IS NOT NULL
       AND (SELECT COUNT(*) FROM 프로젝트투입 a
             WHERE a.요청번호=r.요청번호)=r.승인인원;
  END;

  PROCEDURE login_eligible(p_employee IN VARCHAR2) IS
    l_status 직원.재직상태%TYPE;
    l_fail   계정.로그인실패횟수%TYPE;
  BEGIN
    SELECT e.재직상태,a.로그인실패횟수 INTO l_status,l_fail
    FROM 계정 a JOIN 직원 e ON e.직원번호=a.직원번호
    WHERE a.직원번호=p_employee;
    IF l_status<>'재직' OR l_fail>=5 THEN
      RAISE_APPLICATION_ERROR(-20538,'로그인 불가: 비재직/잠금 계정');
    END IF;
  END;
END DBP_BR;
/
SHOW ERRORS PACKAGE BODY DBP_BR;

-- 직원/서브타입: 직접 직원 INSERT만으로는 서브타입 완전성이 깨지므로 등록 API를 이용.
CREATE OR REPLACE TRIGGER DBP_TR_EMP
FOR INSERT OR UPDATE OR DELETE ON 직원
COMPOUND TRIGGER
  BEFORE EACH ROW IS
    l_seq NUMBER;
  BEGIN
    IF INSERTING AND :NEW.직원번호 IS NULL THEN
      IF :NEW.입사일 IS NULL THEN
        RAISE_APPLICATION_ERROR(-20541,'직원번호 자동 생성에는 입사일이 필요합니다');
      END IF;
      SELECT DBP_EMP_NO_SEQ.NEXTVAL INTO l_seq FROM DUAL;
      :NEW.직원번호 := 'E'||TO_CHAR(:NEW.입사일,'YYYY')||LPAD(l_seq,3,'0');
    END IF;
    IF UPDATING THEN
      IF :NEW.직원구분<>:OLD.직원구분 OR :NEW.직원번호<>:OLD.직원번호 THEN
        RAISE_APPLICATION_ERROR(-20501,'직원번호/직원구분 변경 불가');
      END IF;
    END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN
    IF NOT DBP_BR.is_registering THEN DBP_BR.check_subtypes; END IF;
    DBP_BR.check_staff;
  END AFTER STATEMENT;
END DBP_TR_EMP;
/
SHOW ERRORS TRIGGER DBP_TR_EMP;

CREATE OR REPLACE TRIGGER DBP_TR_DEV
BEFORE INSERT OR UPDATE OR DELETE ON 개발자 FOR EACH ROW
BEGIN
  IF DELETING THEN RAISE_APPLICATION_ERROR(-20501,'개발자 서브타입 직접 삭제 금지'); END IF;
  IF UPDATING AND :NEW.직원번호<>:OLD.직원번호 THEN
    RAISE_APPLICATION_ERROR(-20501,'서브타입 식별자 수정 금지'); END IF;
  DBP_BR.subtype_is(:NEW.직원번호,'개발자');
END;
/
SHOW ERRORS TRIGGER DBP_TR_DEV;
CREATE OR REPLACE TRIGGER DBP_TR_MARKETING
BEFORE INSERT OR UPDATE OR DELETE ON 마케팅직원 FOR EACH ROW
BEGIN
  IF DELETING THEN RAISE_APPLICATION_ERROR(-20501,'마케팅 서브타입 직접 삭제 금지'); END IF;
  IF UPDATING AND :NEW.직원번호<>:OLD.직원번호 THEN
    RAISE_APPLICATION_ERROR(-20501,'서브타입 식별자 수정 금지'); END IF;
  DBP_BR.subtype_is(:NEW.직원번호,'마케팅직원');
END;
/
SHOW ERRORS TRIGGER DBP_TR_MARKETING;
CREATE OR REPLACE TRIGGER DBP_TR_MANAGEMENT
BEFORE INSERT OR UPDATE OR DELETE ON 경영관리직원 FOR EACH ROW
BEGIN
  IF DELETING THEN RAISE_APPLICATION_ERROR(-20501,'경영관리 서브타입 직접 삭제 금지'); END IF;
  IF UPDATING AND :NEW.직원번호<>:OLD.직원번호 THEN
    RAISE_APPLICATION_ERROR(-20501,'서브타입 식별자 수정 금지'); END IF;
  DBP_BR.subtype_is(:NEW.직원번호,'경영관리직원');
END;
/
SHOW ERRORS TRIGGER DBP_TR_MANAGEMENT;
CREATE OR REPLACE TRIGGER DBP_TR_RESEARCH
BEFORE INSERT OR UPDATE OR DELETE ON 연구개발직원 FOR EACH ROW
BEGIN
  IF DELETING THEN RAISE_APPLICATION_ERROR(-20501,'연구개발 서브타입 직접 삭제 금지'); END IF;
  IF UPDATING AND :NEW.직원번호<>:OLD.직원번호 THEN
    RAISE_APPLICATION_ERROR(-20501,'서브타입 식별자 수정 금지'); END IF;
  DBP_BR.subtype_is(:NEW.직원번호,'연구개발직원');
END;
/
SHOW ERRORS TRIGGER DBP_TR_RESEARCH;

CREATE OR REPLACE TRIGGER DBP_TR_CAREER
AFTER INSERT OR UPDATE OR DELETE ON 외부경력
BEGIN DBP_BR.check_staff; END;
/
SHOW ERRORS TRIGGER DBP_TR_CAREER;

-- 직무명과 식별번호는 업무규칙의 의미를 결정하므로 참조 중인 직무는 변경 금지.
CREATE OR REPLACE TRIGGER DBP_TR_JOB
BEFORE UPDATE OR DELETE ON 직무 FOR EACH ROW
DECLARE
  n NUMBER;
BEGIN
  SELECT (SELECT COUNT(*) FROM 프로젝트투입 WHERE 직무번호=:OLD.직무번호)
       + (SELECT COUNT(*) FROM 투입요청 WHERE 직무번호=:OLD.직무번호)
       + (SELECT COUNT(*) FROM 프로젝트인력계획 WHERE 직무번호=:OLD.직무번호)
  INTO n FROM DUAL;
  IF n>0 THEN
    RAISE_APPLICATION_ERROR(-20542,'참조 중인 직무는 수정/삭제할 수 없음');
  END IF;
END;
/
SHOW ERRORS TRIGGER DBP_TR_JOB;

CREATE OR REPLACE TRIGGER DBP_TR_PROJECT
FOR INSERT OR UPDATE OR DELETE ON 프로젝트
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    IF INSERTING THEN
      IF :NEW.최초종료예정일자 IS NULL THEN
        :NEW.최초종료예정일자 := :NEW.종료예정일자;
      ELSIF :NEW.최초종료예정일자<>:NEW.종료예정일자 THEN
        RAISE_APPLICATION_ERROR(-20539,'최초 종료예정일자와 종료예정일자는 동일하게 등록');
      END IF;
    END IF;
    IF UPDATING THEN
      IF :NEW.최초종료예정일자 IS NULL OR
         :NEW.최초종료예정일자<>:OLD.최초종료예정일자 THEN
        RAISE_APPLICATION_ERROR(-20539,'최초 종료예정일자 변경 금지');
      END IF;
      IF :NEW.종료일자 IS NOT NULL AND :OLD.종료일자 IS NULL
         AND NOT DBP_BR.is_lifecycle THEN
        RAISE_APPLICATION_ERROR(-20539,'프로젝트 종료는 DBP_BR.close_project 사용');
      END IF;
    END IF;
    IF DELETING AND NOT DBP_BR.is_lifecycle THEN
      RAISE_APPLICATION_ERROR(-20539,'프로젝트 직접 삭제 금지: 삭제 프로시저 이용');
    END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN
    DBP_BR.check_projects;
    DBP_BR.check_customer;
    DBP_BR.check_eval_base;
  END AFTER STATEMENT;
END DBP_TR_PROJECT;
/
SHOW ERRORS TRIGGER DBP_TR_PROJECT;

CREATE OR REPLACE TRIGGER DBP_TR_PLAN
AFTER INSERT OR UPDATE OR DELETE ON 프로젝트인력계획
BEGIN DBP_BR.check_projects; END;
/
SHOW ERRORS TRIGGER DBP_TR_PLAN;

-- 행 단계: 프로젝트/직원/요청 부모 행을 잠가 동시 변경을 직렬화.
-- 문장 단계: 프로젝트투입을 조회하는 복합 업무규칙 B09/B10/B11~B14 등 검사.
CREATE OR REPLACE TRIGGER DBP_TR_ASSIGN
FOR INSERT OR UPDATE OR DELETE ON 프로젝트투입
COMPOUND TRIGGER
  l_status 직원.재직상태%TYPE;
  l_closed DATE;
  l_pause VARCHAR2(10);
  BEFORE EACH ROW IS
  BEGIN
    FOR p IN (SELECT 프로젝트번호 FROM 프로젝트
              WHERE 프로젝트번호 IN (:OLD.프로젝트번호,:NEW.프로젝트번호)
              ORDER BY 프로젝트번호 FOR UPDATE) LOOP NULL; END LOOP;
    FOR e IN (SELECT 직원번호 FROM 직원
              WHERE 직원번호 IN (:OLD.직원번호,:NEW.직원번호)
              ORDER BY 직원번호 FOR UPDATE) LOOP NULL; END LOOP;
    FOR r IN (SELECT 요청번호 FROM 투입요청
              WHERE 요청번호 IN (:OLD.요청번호,:NEW.요청번호)
              ORDER BY 요청번호 FOR UPDATE) LOOP NULL; END LOOP;
    IF INSERTING THEN
      SELECT 종료일자,중단상태 INTO l_closed,l_pause FROM 프로젝트
      WHERE 프로젝트번호=:NEW.프로젝트번호;
      IF l_closed IS NOT NULL OR l_pause IS NOT NULL THEN
        RAISE_APPLICATION_ERROR(-20526,'종료/보류/취소 프로젝트 신규 투입 금지');
      END IF;
      SELECT 재직상태 INTO l_status FROM 직원 WHERE 직원번호=:NEW.직원번호;
      IF l_status<>'재직' THEN
        RAISE_APPLICATION_ERROR(-20507,'비재직 직원 신규 투입 금지');
      END IF;
    END IF;
    IF UPDATING AND (:NEW.직원번호<>:OLD.직원번호 OR
                     :NEW.프로젝트번호<>:OLD.프로젝트번호) THEN
      SELECT 재직상태 INTO l_status FROM 직원 WHERE 직원번호=:NEW.직원번호;
      IF l_status<>'재직' THEN
        RAISE_APPLICATION_ERROR(-20507,'비재직 직원으로 투입 변경 금지');
      END IF;
    END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN
    DBP_BR.auto_complete_requests;
    DBP_BR.check_assignments;
    DBP_BR.check_customer;
    DBP_BR.check_eval_base;
    DBP_BR.check_eval_child;
  END AFTER STATEMENT;
END DBP_TR_ASSIGN;
/
SHOW ERRORS TRIGGER DBP_TR_ASSIGN;

CREATE OR REPLACE TRIGGER DBP_TR_REQUEST
FOR INSERT OR UPDATE OR DELETE ON 투입요청
COMPOUND TRIGGER
  l_closed DATE;
  l_pause VARCHAR2(10);
  BEFORE EACH ROW IS
  BEGIN
    -- 요청과 프로젝트 종료 간 경합 방지: 같은 프로젝트 부모 행 잠금.
    FOR p IN (SELECT 프로젝트번호 FROM 프로젝트
              WHERE 프로젝트번호 IN (:OLD.프로젝트번호,:NEW.프로젝트번호)
              ORDER BY 프로젝트번호 FOR UPDATE) LOOP NULL; END LOOP;
    IF INSERTING THEN
      IF :NEW.요청상태<>'요청' THEN
        RAISE_APPLICATION_ERROR(-20540,'신규 충원요청의 최초 상태는 요청이어야 함');
      END IF;
      SELECT 종료일자,중단상태 INTO l_closed,l_pause FROM 프로젝트
      WHERE 프로젝트번호=:NEW.프로젝트번호;
      IF l_closed IS NOT NULL OR l_pause IS NOT NULL THEN
        RAISE_APPLICATION_ERROR(-20506,'종료/보류/취소 프로젝트 신규 요청 금지');
      END IF;
    END IF;
    IF UPDATING AND :OLD.요청상태<>:NEW.요청상태 AND
       NOT DBP_BR.is_lifecycle THEN
      IF NOT ((:OLD.요청상태='요청' AND :NEW.요청상태 IN ('충원중','반려'))
           OR (:OLD.요청상태='충원중' AND :NEW.요청상태='충원완료')) THEN
        RAISE_APPLICATION_ERROR(-20540,'허용되지 않는 투입요청 상태 전이');
      END IF;
    END IF;
    IF UPDATING AND :OLD.요청번호<>:NEW.요청번호 THEN
      RAISE_APPLICATION_ERROR(-20540,'요청번호 수정 금지');
    END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN
    DBP_BR.check_requests;
    DBP_BR.check_projects;
  END AFTER STATEMENT;
END DBP_TR_REQUEST;
/
SHOW ERRORS TRIGGER DBP_TR_REQUEST;

CREATE OR REPLACE TRIGGER DBP_TR_CUSTOMER_CONTACT
AFTER INSERT OR UPDATE OR DELETE ON 고객사담당자
BEGIN DBP_BR.check_customer; END;
/
SHOW ERRORS TRIGGER DBP_TR_CUSTOMER_CONTACT;

CREATE OR REPLACE TRIGGER DBP_TR_CUSTOMER_REQ
AFTER INSERT OR UPDATE OR DELETE ON 고객평가의뢰
BEGIN DBP_BR.check_customer; END;
/
SHOW ERRORS TRIGGER DBP_TR_CUSTOMER_REQ;

CREATE OR REPLACE TRIGGER DBP_TR_ROUND
FOR INSERT OR UPDATE OR DELETE ON 평가회차
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    IF UPDATING AND :OLD.확정여부='Y' THEN
      RAISE_APPLICATION_ERROR(-20525,'확정 평가회차 수정/취소 금지');
    END IF;
    IF UPDATING AND :OLD.확정여부='N' AND :NEW.확정여부='Y' THEN
      DBP_BR.check_finish(:NEW.회차번호);
    END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN
    DBP_BR.check_rounds;
    DBP_BR.check_eval_base;
  END AFTER STATEMENT;
END DBP_TR_ROUND;
/
SHOW ERRORS TRIGGER DBP_TR_ROUND;

CREATE OR REPLACE TRIGGER DBP_TR_WEIGHTS
FOR INSERT OR UPDATE OR DELETE ON 평가유형가중치
COMPOUND TRIGGER
  BEFORE EACH ROW IS
    n NUMBER;
  BEGIN
    IF INSERTING OR UPDATING THEN DBP_BR.round_editable(:NEW.회차번호); END IF;
    IF UPDATING OR DELETING THEN DBP_BR.round_editable(:OLD.회차번호); END IF;
    SELECT COUNT(*) INTO n FROM 프로젝트평가
    WHERE 회차번호=COALESCE(:NEW.회차번호,:OLD.회차번호);
    IF n>0 THEN
      RAISE_APPLICATION_ERROR(-20517,'평가가 등록된 회차의 가중치 변경 금지');
    END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN DBP_BR.check_weights; END AFTER STATEMENT;
END DBP_TR_WEIGHTS;
/
SHOW ERRORS TRIGGER DBP_TR_WEIGHTS;

CREATE OR REPLACE TRIGGER DBP_TR_EVAL
FOR INSERT OR UPDATE OR DELETE ON 프로젝트평가
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    -- 평가 등록과 프로젝트 종료 간 경합 방지.
    FOR p IN (SELECT 프로젝트번호 FROM 프로젝트
              WHERE 프로젝트번호 IN (:OLD.프로젝트번호,:NEW.프로젝트번호)
              ORDER BY 프로젝트번호 FOR UPDATE) LOOP NULL; END LOOP;
    IF INSERTING OR UPDATING THEN DBP_BR.round_editable(:NEW.회차번호); END IF;
    IF UPDATING OR DELETING THEN DBP_BR.round_editable(:OLD.회차번호); END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN
    DBP_BR.check_eval_base;
    DBP_BR.check_eval_child;
  END AFTER STATEMENT;
END DBP_TR_EVAL;
/
SHOW ERRORS TRIGGER DBP_TR_EVAL;

CREATE OR REPLACE TRIGGER DBP_TR_CUSTOMER_EVAL
FOR INSERT OR UPDATE OR DELETE ON 고객평가
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    IF INSERTING OR UPDATING THEN DBP_BR.eval_is(:NEW.평가번호,'고객'); END IF;
    IF UPDATING OR DELETING THEN DBP_BR.eval_editable(:OLD.평가번호); END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN DBP_BR.check_eval_child; END AFTER STATEMENT;
END DBP_TR_CUSTOMER_EVAL;
/
SHOW ERRORS TRIGGER DBP_TR_CUSTOMER_EVAL;

CREATE OR REPLACE TRIGGER DBP_TR_PM_EVAL
FOR INSERT OR UPDATE OR DELETE ON PM평가
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    IF INSERTING OR UPDATING THEN DBP_BR.eval_is(:NEW.평가번호,'PM'); END IF;
    IF UPDATING OR DELETING THEN DBP_BR.eval_editable(:OLD.평가번호); END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN DBP_BR.check_eval_child; END AFTER STATEMENT;
END DBP_TR_PM_EVAL;
/
SHOW ERRORS TRIGGER DBP_TR_PM_EVAL;

CREATE OR REPLACE TRIGGER DBP_TR_PEER_EVAL
FOR INSERT OR UPDATE OR DELETE ON 동료평가
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    IF INSERTING OR UPDATING THEN DBP_BR.eval_is(:NEW.평가번호,'동료'); END IF;
    IF UPDATING OR DELETING THEN DBP_BR.eval_editable(:OLD.평가번호); END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN DBP_BR.check_eval_child; END AFTER STATEMENT;
END DBP_TR_PEER_EVAL;
/
SHOW ERRORS TRIGGER DBP_TR_PEER_EVAL;

CREATE OR REPLACE TRIGGER DBP_TR_SELF_EVAL
FOR INSERT OR UPDATE OR DELETE ON 자기평가
COMPOUND TRIGGER
  BEFORE EACH ROW IS
  BEGIN
    IF INSERTING OR UPDATING THEN DBP_BR.eval_is(:NEW.평가번호,'자기'); END IF;
    IF UPDATING OR DELETING THEN DBP_BR.eval_editable(:OLD.평가번호); END IF;
  END BEFORE EACH ROW;
  AFTER STATEMENT IS
  BEGIN DBP_BR.check_eval_child; END AFTER STATEMENT;
END DBP_TR_SELF_EVAL;
/
SHOW ERRORS TRIGGER DBP_TR_SELF_EVAL;

CREATE OR REPLACE TRIGGER DBP_TR_RESULT
BEFORE INSERT OR UPDATE OR DELETE ON 평가항목결과 FOR EACH ROW
BEGIN
  IF INSERTING OR UPDATING THEN DBP_BR.eval_editable(:NEW.평가번호); END IF;
  IF UPDATING OR DELETING THEN DBP_BR.eval_editable(:OLD.평가번호); END IF;
END;
/
SHOW ERRORS TRIGGER DBP_TR_RESULT;

CREATE OR REPLACE TRIGGER DBP_TR_CRITERIA
BEFORE INSERT OR UPDATE OR DELETE ON 평가항목 FOR EACH ROW
DECLARE
  n NUMBER;
BEGIN
  SELECT COUNT(*) INTO n FROM 평가회차 WHERE 확정여부='Y';
  IF n>0 THEN RAISE_APPLICATION_ERROR(-20525,'확정 회차 이후 평가항목 변경 불가'); END IF;
END;
/
SHOW ERRORS TRIGGER DBP_TR_CRITERIA;

-- 생성만 성공했다고 가정하지 않고, 03에서 만든 객체들의 VALID 상태를 확인.
SELECT OBJECT_TYPE,OBJECT_NAME,STATUS
FROM USER_OBJECTS
WHERE OBJECT_NAME='DBP_BR' OR OBJECT_NAME LIKE 'DBP_TR_%'
ORDER BY OBJECT_TYPE,OBJECT_NAME;

SELECT TYPE,NAME,LINE,POSITION,TEXT
FROM USER_ERRORS
WHERE NAME='DBP_BR' OR NAME LIKE 'DBP_TR_%'
ORDER BY NAME,SEQUENCE;

DECLARE
  n NUMBER;
BEGIN
  SELECT COUNT(*) INTO n FROM USER_ERRORS
  WHERE NAME='DBP_BR' OR NAME LIKE 'DBP_TR_%';
  IF n>0 THEN
    RAISE_APPLICATION_ERROR(-20798,'03 설치 실패: USER_ERRORS '||n||'건. 위 컴파일 오류 확인');
  END IF;
  SELECT COUNT(*) INTO n FROM USER_OBJECTS
  WHERE (OBJECT_NAME='DBP_BR' OR OBJECT_NAME LIKE 'DBP_TR_%')
    AND STATUS<>'VALID';
  IF n>0 THEN
    RAISE_APPLICATION_ERROR(-20799,'03 설치 실패: INVALID 객체 '||n||'개');
  END IF;
  DBP_BR.check_all;
  DBMS_OUTPUT.PUT_LINE('===== 03 업무규칙 설치 후 전체 정합성 검사 통과 =====');
END;
/
