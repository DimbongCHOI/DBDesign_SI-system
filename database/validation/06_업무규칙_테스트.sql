-- 06_업무규칙_테스트.sql / Oracle Database Free 26ai / 작업 스키마 예: DBPROJECT
-- 03_DDL_업무규칙_구현.sql 의 PACKAGE/TRIGGER 설치 성공 및 USER_ERRORS=0 확인 후 실행.
-- 각 테스트는 SAVEPOINT + ROLLBACK TO SAVEPOINT: 기존 직원/프로젝트/평가 데이터 변경 없음.
-- 모든 테스트의 PASS는 '잘못된 값 거부' 또는 '정상 절차 성공+복구'를 의미.
-- SQL Developer에서 F5(전체 실행).

SET DEFINE OFF;
SET SERVEROUTPUT ON SIZE UNLIMITED;

DECLARE
  v_pass PLS_INTEGER := 0;
  v_fail PLS_INTEGER := 0;
  v_sqlcode PLS_INTEGER;
  v_n PLS_INTEGER;

  PROCEDURE neg(p_name VARCHAR2, p_stmt VARCHAR2, p_expected PLS_INTEGER) IS
    l_code PLS_INTEGER;
    l_msg VARCHAR2(500);
  BEGIN
    SAVEPOINT br_negative;
    BEGIN
      EXECUTE IMMEDIATE p_stmt;
      ROLLBACK TO br_negative;
      v_fail := v_fail+1;
      DBMS_OUTPUT.PUT_LINE('FAIL ['||p_name||'] 거부되어야 할 DML이 실행됨');
    EXCEPTION WHEN OTHERS THEN
      l_code:=SQLCODE;
      l_msg:=SUBSTR(SQLERRM,1,180);
      ROLLBACK TO br_negative;
      IF l_code=p_expected THEN
        v_pass:=v_pass+1;
        DBMS_OUTPUT.PUT_LINE('PASS ['||p_name||'] 기대 오류 '||l_code);
      ELSE
        v_fail:=v_fail+1;
        DBMS_OUTPUT.PUT_LINE('FAIL ['||p_name||'] 예상='||p_expected||
                             ', 실제='||l_code||' '||l_msg);
      END IF;
    END;
  END;

  PROCEDURE positive(p_name VARCHAR2,p_stmt VARCHAR2) IS
    l_msg VARCHAR2(500);
  BEGIN
    SAVEPOINT br_positive;
    BEGIN
      EXECUTE IMMEDIATE p_stmt;
      ROLLBACK TO br_positive;
      v_pass:=v_pass+1;
      DBMS_OUTPUT.PUT_LINE('PASS ['||p_name||'] 정상 처리 후 ROLLBACK');
    EXCEPTION WHEN OTHERS THEN
      l_msg:=SUBSTR(SQLERRM,1,180);
      ROLLBACK TO br_positive;
      v_fail:=v_fail+1;
      DBMS_OUTPUT.PUT_LINE('FAIL ['||p_name||'] '||l_msg);
    END;
  END;
BEGIN
  DBP_BR.check_all;
  DBMS_OUTPUT.PUT_LINE('===== 06 업무규칙 정상/오류 입력 시나리오 시작 =====');

  neg('B09 동일 직원 100% 중복 배정',
      q'[INSERT INTO 프로젝트투입(투입번호,프로젝트번호,직원번호,직무번호,투입시작일,투입종료일,투입률,요청번호)
         VALUES(990001,'P2026021','E2025001',1,DATE '2026-07-01',DATE '2026-12-31',100,NULL)]',-20509);

  neg('B10 동일 기간 PM 중복',
      q'[INSERT INTO 프로젝트투입(투입번호,프로젝트번호,직원번호,직무번호,투입시작일,투입종료일,투입률,요청번호)
         VALUES(990002,'P2026021','E2025021',1,DATE '2026-07-01',DATE '2026-12-31',100,NULL)]',-20510);

  neg('B11 일반 직무 요청번호 누락',
      q'[INSERT INTO 프로젝트투입(투입번호,프로젝트번호,직원번호,직무번호,투입시작일,투입종료일,투입률,요청번호)
         VALUES(990003,'P2026021','E2025021',3,DATE '2026-07-01',DATE '2026-12-31',100,NULL)]',-20511);

  neg('B08 프로젝트 범위를 벗어난 투입',
      q'[UPDATE 프로젝트투입 SET 투입시작일=DATE '2025-12-31' WHERE 투입번호=1]',-20508);

  neg('B12 요청 승인투입률과 실투입률 불일치',
      q'[UPDATE 프로젝트투입 SET 투입률=50 WHERE 투입번호=5]',-20512);

  neg('B14 충원완료 요청의 투입을 임의 삭제',
      q'[DELETE FROM 프로젝트투입 WHERE 투입번호=145]',-20514);

  neg('B26 종료 프로젝트에 신규 투입',
      q'[INSERT INTO 프로젝트투입(투입번호,프로젝트번호,직원번호,직무번호,투입시작일,투입종료일,투입률,요청번호)
         VALUES(990025,'P2026001','E2025021',1,DATE '2026-02-01',DATE '2026-03-31',100,NULL)]',-20526);

  neg('투입요청 완료→반려 잘못된 상태 전이',
      q'[UPDATE 투입요청 SET 요청상태='반려',승인인원=NULL,승인투입률=NULL,
         처리의견='정정 요청' WHERE 요청번호=21]',-20540);

  neg('B13 요청 승인인원 2명 초과',
      q'[INSERT INTO 프로젝트투입(투입번호,프로젝트번호,직원번호,직무번호,투입시작일,투입종료일,투입률,요청번호)
         VALUES(990006,'P2026021','E2025021',5,DATE '2026-07-01',DATE '2026-12-31',100,21)]',-20513);

  neg('B05 요청자가 프로젝트 PM이 아님',
      q'[UPDATE 투입요청 SET 요청자직원번호='E2025021' WHERE 요청번호=21]',-20505);

  neg('B03 외부경력 종료일이 입사일 뒤',
      q'[UPDATE 외부경력 SET 근무종료일=DATE '2026-01-01' WHERE 경력번호=1]',-20503);

  neg('B01 직원구분 변경 차단',
      q'[UPDATE 직원 SET 직원구분='마케팅직원' WHERE 직원번호='E2025001']',-20501);

  neg('B01 다른 직원구분의 서브타입 추가',
      q'[INSERT INTO 마케팅직원(직원번호,담당영역) VALUES('E2025001','영업')]',-20501);

  neg('B01 서브타입 없는 직원 직접 INSERT 차단',
      q'[INSERT INTO 직원(직원번호,직원명,주민등록번호,주민등록번호해시,최종학력,입사일,직원구분)
         VALUES('E2025998','서브타입 누락 테스트','TEST_ONLY',RPAD('T',64,'T'),'학사',DATE '2025-01-01','개발자')]',-20501);

  neg('B16 평가회차 기간 중복',
      q'[UPDATE 평가회차 SET 시작일=DATE '2026-06-01' WHERE 회차번호=2]',-20516);

  neg('B17 평가가 존재하는 회차의 가중치 변경',
      q'[UPDATE 평가유형가중치 SET 가중치=50 WHERE 회차번호=1 AND 평가유형='PM']',-20517);

  neg('B18 종료 이전 날짜로 평가 변경',
      q'[UPDATE 프로젝트평가 SET 평가일자=DATE '2026-03-31' WHERE 평가번호=1]',-20518);

  neg('B19 부모 평가유형/자식유형 불일치',
      q'[UPDATE 프로젝트평가 SET 평가유형='PM' WHERE 평가번호=1]',-20519);

  neg('B22 PL을 PM평가자로 지정',
      q'[UPDATE PM평가 SET 평가자투입번호=2 WHERE 평가번호=5]',-20522);

  neg('B23 PM을 동료평가자로 지정',
      q'[UPDATE 동료평가 SET 평가자투입번호=1 WHERE 평가번호=2]',-20523);

  neg('B24 동일 프로젝트 자기평가 중복',
      q'[BEGIN
           INSERT INTO 프로젝트평가(평가번호,프로젝트번호,피평가자직원번호,평가유형,평가일자,회차번호)
           VALUES(990024,'P2026001','E2025001','자기',DATE '2026-04-07',1);
           INSERT INTO 자기평가(평가번호) VALUES(990024);
         END;]',-20524);

  neg('B21 동일 의뢰-피평가자 고객평가 중복',
      q'[BEGIN
           INSERT INTO 프로젝트평가(평가번호,프로젝트번호,피평가자직원번호,평가유형,평가일자,회차번호)
           VALUES(990021,'P2026001','E2025001','고객',DATE '2026-04-07',1);
           INSERT INTO 고객평가(평가번호,의뢰번호) VALUES(990021,1);
         END;]',-20521);

  neg('B20 타 프로젝트 고객 의뢰로 평가 연결',
      q'[UPDATE 고객평가 SET 의뢰번호=2 WHERE 평가번호=1]',-20520);

  neg('B15 고객평가 의뢰에 PL을 PM으로 지정',
      q'[UPDATE 고객평가의뢰 SET "담당PM투입번호"=2 WHERE 의뢰번호=1]',-20515);

  neg('B02 진행 투입 마감 없이 직접 퇴사 처리',
      q'[UPDATE 직원 SET 재직상태='퇴사',퇴사일=DATE '2026-08-01'
         WHERE 직원번호='E2025001']',-20502);

  neg('프로젝트 최초 일정 불일치 등록',
      q'[INSERT INTO 프로젝트(프로젝트번호,프로젝트명,착수일자,종료예정일자,최초종료예정일자)
         VALUES('P2027998','일정 불일치 시험',DATE '2027-01-01',DATE '2027-12-31',DATE '2027-12-30')]',-20539);

  neg('B29 진행 중 투입을 두고 휴직 처리',
      q'[UPDATE 직원 SET 재직상태='휴직' WHERE 직원번호='E2025001']',-20529);

  -- 착수일이 과거인 미평가 프로젝트도 삭제 금지되어야 한다.
  -- 테스트는 SAVEPOINT로 복원되므로 실제 데이터를 영구 변경하지 않는다.
  neg('이미 착수한 프로젝트 삭제 차단',
      q'[BEGIN
           INSERT INTO 프로젝트(프로젝트번호,프로젝트명,착수일자,종료예정일자)
           VALUES('P2025999','착수후 삭제 금지 테스트',DATE '2025-01-01',DATE '2027-12-31');
           DBP_BR.delete_unstarted_project('P2025999');
         END;]',-20543);

  -- 기존 요청번호 21에 실제 배정이 연결되어 있는지 확인한 후
  -- 요청종료일을 요청시작일로 축소하여 범위 이탈을 유발한다.
  -- 데이터 상태가 다르면 조용히 통과시키지 않고 FAIL 처리한다.
  SAVEPOINT br_request_period;
  DECLARE
    l_start DATE;
    l_end DATE;
    l_assign_end DATE;
    l_code NUMBER;
  BEGIN
    SELECT r.요청시작일,r.요청종료일,MAX(NVL(a.투입종료일,DATE '9999-12-31'))
      INTO l_start,l_end,l_assign_end
      FROM 투입요청 r JOIN 프로젝트투입 a ON a.요청번호=r.요청번호
     WHERE r.요청번호=21
     GROUP BY r.요청시작일,r.요청종료일;
    IF l_assign_end <= l_start THEN
      RAISE_APPLICATION_ERROR(-20991,'요청기간 음성 테스트 전제 불충족');
    END IF;
    BEGIN
      UPDATE 투입요청 SET 요청종료일=l_start WHERE 요청번호=21;
      v_fail:=v_fail+1;
      DBMS_OUTPUT.PUT_LINE('FAIL [승인 요청 기간 이탈 차단] 기간 축소 허용됨');
    EXCEPTION WHEN OTHERS THEN
      l_code:=SQLCODE;
      IF l_code=-20512 THEN
        v_pass:=v_pass+1;
        DBMS_OUTPUT.PUT_LINE('PASS [승인 요청 기간 이탈 차단] -20512');
      ELSE
        v_fail:=v_fail+1;
        DBMS_OUTPUT.PUT_LINE('FAIL [승인 요청 기간 이탈 차단] 예상 -20512, 실제 '||l_code||' '||SUBSTR(SQLERRM,1,150));
      END IF;
    END;
  EXCEPTION WHEN OTHERS THEN
    v_fail:=v_fail+1;
    DBMS_OUTPUT.PUT_LINE('FAIL [승인 요청 기간 이탈 차단] 테스트 전제 오류 '||SQLERRM);
  END;
  ROLLBACK TO br_request_period;

  positive('최초 종료예정일 자동 채움 및 유지',
      q'[DECLARE l_date DATE; BEGIN
           INSERT INTO 프로젝트(프로젝트번호,프로젝트명,착수일자,종료예정일자)
           VALUES('P2027997','최초 일정 자동 설정 테스트',DATE '2027-01-01',DATE '2027-12-31');
           SELECT 최초종료예정일자 INTO l_date FROM 프로젝트
           WHERE 프로젝트번호='P2027997';
           IF l_date<>DATE '2027-12-31' THEN
             RAISE_APPLICATION_ERROR(-20982,'최초 일정 자동 설정 실패');
           END IF;
         END;]');

  positive('올바른 직원+마케팅 서브타입+계정 원자 등록',
      q'[BEGIN
           DBP_BR.register_employee(
             p_id=>'E2025998',p_name=>'신규 테스트직원',p_cipher=>'TEST_ONLY',
             p_rrn_hash=>RPAD('R',64,'R'),p_education=>'학사',
             p_hire_date=>DATE '2025-01-01',p_type=>'마케팅직원',
             p_child_value=>'고객관리',p_login=>'temp_signup_998',
             p_password_hash=>'TEST_ONLY_HASH',p_email=>'temp@example.invalid');
         END;]');

  positive('충원 요청→경영관리 승인→투입→충원완료',
      q'[BEGIN
           INSERT INTO 투입요청(
             요청번호,프로젝트번호,요청자직원번호,직무번호,필요인원,
             요청시작일,요청종료일,요청투입률,요청상태,요청일시)
           VALUES(9900901,'P2026021','E2025001',3,1,
             DATE '2026-11-21',DATE '2026-12-31',50,'요청',
             TIMESTAMP '2026-11-20 11:00:00');
           DBP_BR.approve_request('E2025081',9900901,1,50);
           INSERT INTO 프로젝트투입(
             투입번호,프로젝트번호,직원번호,직무번호,투입시작일,투입종료일,투입률,요청번호)
           VALUES(9900901,'P2026021','E2025021',3,
             DATE '2026-11-21',DATE '2026-12-31',50,9900901);
           DECLARE l_state VARCHAR2(20); l_manager VARCHAR2(8); l_approved TIMESTAMP; BEGIN
             SELECT 요청상태,처리자직원번호,처리일시
               INTO l_state,l_manager,l_approved
               FROM 투입요청 WHERE 요청번호=9900901;
             IF l_manager<>'E2025081' OR l_approved IS NULL THEN
               RAISE_APPLICATION_ERROR(-20983,'자동 완료 중 승인 처리정보 훼손');
             END IF;
             IF l_state<>'충원완료' THEN
               RAISE_APPLICATION_ERROR(-20981,'충원완료 자동 전환 실패');
             END IF;
           END;
           DBP_BR.complete_request('E2025081',9900901);
         END;]');

  positive('퇴사 시 진행 중 투입 마감',
      q'[BEGIN DBP_BR.retire_employee('E2025001', DATE '2026-11-21'); END;]');

  positive('휴직 시 진행 중 투입 마감',
      q'[BEGIN DBP_BR.leave_employee('E2025001', DATE '2026-11-21'); END;]');

  positive('미착수·미평가 프로젝트 안전 삭제',
      q'[BEGIN
           INSERT INTO 프로젝트(
             프로젝트번호,프로젝트명,착수일자,종료예정일자,최초종료예정일자)
           VALUES('P2027999','미착수 삭제 테스트',
             DATE '2027-01-01',DATE '2027-12-31',DATE '2027-12-31');
           INSERT INTO 프로젝트요구기술(
             프로젝트번호,기술번호,필수여부,최소기술등급)
           VALUES('P2027999',1,'필수','초급');
           INSERT INTO 프로젝트인력계획(
             계획번호,프로젝트번호,직무번호,계획시작일,계획종료일,필요인원,필요투입률)
           VALUES(9900903,'P2027999',1,
             DATE '2027-01-01',DATE '2027-12-31',1,100);
           DBP_BR.delete_unstarted_project('P2027999');
         END;]');

  positive('프로젝트 정상 종료 시 진행 중 투입 마감',
      q'[BEGIN DBP_BR.close_project('P2026021', DATE '2026-11-20', 'N'); END;]');

  positive('평가회차 확정 + 누락 항목 검증',
      q'[BEGIN DBP_BR.finalize_round(1); END;]');

  -- 확정 뒤 평가항목 수정이 반드시 차단되는지 검증.
  SAVEPOINT br_final_lock;
  BEGIN
    DBP_BR.finalize_round(1);
    BEGIN
      UPDATE 평가항목결과 SET 평가내용='확정후변경불가'
      WHERE 평가번호=1 AND 평가항목번호=1;
      v_fail:=v_fail+1;
      DBMS_OUTPUT.PUT_LINE('FAIL [확정회차 평가항목 수정 차단] UPDATE 성공함');
    EXCEPTION WHEN OTHERS THEN
      v_sqlcode:=SQLCODE;
      IF v_sqlcode=-20525 THEN
        v_pass:=v_pass+1;
        DBMS_OUTPUT.PUT_LINE('PASS [확정회차 평가항목 수정 차단] -20525');
      ELSE
        v_fail:=v_fail+1;
        DBMS_OUTPUT.PUT_LINE('FAIL [확정회차 평가항목 수정 차단] 예상 -20525, 실제 '||v_sqlcode);
      END IF;
    END;
  EXCEPTION WHEN OTHERS THEN
    v_fail:=v_fail+1;
    DBMS_OUTPUT.PUT_LINE('FAIL [확정회차 평가항목 수정 차단] 확정 단계 오류 '||SQLERRM);
  END;
  ROLLBACK TO br_final_lock;

  -- 로그인 실패횟수 5회 이상 계정 제한.
  SAVEPOINT br_login_test;
  BEGIN
    UPDATE 계정 SET 로그인실패횟수=5 WHERE 직원번호='E2025001';
    BEGIN
      DBP_BR.login_eligible('E2025001');
      v_fail:=v_fail+1;
      DBMS_OUTPUT.PUT_LINE('FAIL [로그인 5회 실패 잠금] 로그인 가능하다고 판정');
    EXCEPTION WHEN OTHERS THEN
      v_sqlcode:=SQLCODE;
      IF v_sqlcode=-20538 THEN
        v_pass:=v_pass+1;
        DBMS_OUTPUT.PUT_LINE('PASS [로그인 5회 실패 잠금] -20538');
      ELSE
        v_fail:=v_fail+1;
        DBMS_OUTPUT.PUT_LINE('FAIL [로그인 5회 실패 잠금] 예상 -20538, 실제 '||v_sqlcode);
      END IF;
    END;
  EXCEPTION WHEN OTHERS THEN
    v_fail:=v_fail+1;
    DBMS_OUTPUT.PUT_LINE('FAIL [로그인 5회 실패 잠금] '||SQLERRM);
  END;
  ROLLBACK TO br_login_test;

  DBP_BR.check_all;
  SELECT COUNT(*) INTO v_n FROM 직원;
  IF v_n<>100 THEN
    v_fail:=v_fail+1;
    DBMS_OUTPUT.PUT_LINE('FAIL [원본 복원] 직원 수: '||v_n);
  END IF;
  SELECT COUNT(*) INTO v_n FROM 프로젝트투입;
  IF v_n<>190 THEN
    v_fail:=v_fail+1;
    DBMS_OUTPUT.PUT_LINE('FAIL [원본 복원] 프로젝트투입 수: '||v_n);
  END IF;
  SELECT COUNT(*) INTO v_n FROM 프로젝트평가;
  IF v_n<>512 THEN
    v_fail:=v_fail+1;
    DBMS_OUTPUT.PUT_LINE('FAIL [원본 복원] 평가 수: '||v_n);
  END IF;

  DBMS_OUTPUT.PUT_LINE('===== 06 결과: PASS '||v_pass||', FAIL '||v_fail||' =====');
  IF v_fail>0 THEN
    RAISE_APPLICATION_ERROR(-20777,'업무규칙 오류/정상 시나리오 중 실패 '||v_fail||'건');
  END IF;
END;
/

-- 사용자에게 보일 최종 데이터 카운트 (테스트 이후에도 그대로여야 함)
SELECT '직원' AS 항목,COUNT(*) AS 건수 FROM 직원
UNION ALL SELECT '프로젝트',COUNT(*) FROM 프로젝트
UNION ALL SELECT '프로젝트투입',COUNT(*) FROM 프로젝트투입
UNION ALL SELECT '투입요청',COUNT(*) FROM 투입요청
UNION ALL SELECT '프로젝트평가',COUNT(*) FROM 프로젝트평가
UNION ALL SELECT '평가항목결과',COUNT(*) FROM 평가항목결과;
