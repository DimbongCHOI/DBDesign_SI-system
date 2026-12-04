-- Oracle SQL Developer에서 DEMO_RESTORE_CHECK 전용 워크시트를 열고 F5로 실행합니다.
-- 인덱스 적용 전후에 동일한 시연 데이터를 사용합니다. 테스트 행은 SAVEPOINT에서 원복합니다.
SET SERVEROUTPUT ON SIZE UNLIMITED

DECLARE
  index_installed PLS_INTEGER;
  state_value 투입요청.요청상태%TYPE;
  approver 투입요청.처리자직원번호%TYPE;
  approved_at 투입요청.처리일시%TYPE;
  saved_approved_at 투입요청.처리일시%TYPE;
  error_text VARCHAR2(1000);
  matched PLS_INTEGER;

  PROCEDURE add_request(request_id NUMBER, slots NUMBER) IS
  BEGIN
    INSERT INTO 투입요청 (
      요청번호, 프로젝트번호, 요청자직원번호, 직무번호, 필요인원,
      요청시작일, 요청종료일, 요청투입률, 요청상태, 요청일시
    ) VALUES (request_id, 'P2027998', 'E2014020', 3, slots,
      DATE '2027-01-02', DATE '2027-01-31', 20, '요청', TIMESTAMP '2026-12-03 00:00:00');
    DBP_BR.approve_request('E2025081', request_id, slots, 20);
  END;

  PROCEDURE add_allocation(assignment_id NUMBER, employee_id VARCHAR2, request_id NUMBER,
                           starts_on DATE, ends_on DATE) IS
  BEGIN
    INSERT INTO 프로젝트투입 (
      투입번호, 프로젝트번호, 직원번호, 직무번호, 투입시작일, 투입종료일, 투입률, 요청번호
    ) VALUES (assignment_id, 'P2027998', employee_id, 3, starts_on, ends_on, 20, request_id);
  END;
BEGIN
  IF SYS_CONTEXT('USERENV','SESSION_USER') <> 'DEMO_RESTORE_CHECK'
     OR SYS_CONTEXT('USERENV','CURRENT_SCHEMA') <> 'DEMO_RESTORE_CHECK'
     OR SYS_CONTEXT('USERENV','CON_NAME') <> 'FREEPDB1'
     OR SYS_CONTEXT('USERENV','PROXY_USER') IS NOT NULL THEN
    RAISE_APPLICATION_ERROR(-20980,'별도 복원 검증 스키마에서만 실행합니다.');
  END IF;

  SAVEPOINT uq_test_start;
  BEGIN
    SELECT COUNT(*) INTO index_installed FROM USER_INDEXES
    WHERE index_name='UQ_ASSIGN_REQ_EMP' AND uniqueness='UNIQUE' AND status='VALID';
    INSERT INTO 프로젝트 (프로젝트번호, 프로젝트명, 착수일자, 종료예정일자, 최초종료예정일자)
    VALUES ('P2027998', '중복 배정 검증 1', DATE '2026-12-03', DATE '2027-01-31', DATE '2027-01-31');
    INSERT INTO 프로젝트 (프로젝트번호, 프로젝트명, 착수일자, 종료예정일자, 최초종료예정일자)
    VALUES ('P2027999', '중복 배정 검증 2', DATE '2027-02-01', DATE '2027-02-08', DATE '2027-02-08');
    INSERT INTO 프로젝트투입 (투입번호, 프로젝트번호, 직원번호, 직무번호, 투입시작일, 투입종료일, 투입률)
    VALUES (9909111, 'P2027998', 'E2014020', 1, DATE '2026-12-03', DATE '2027-01-31', 100);
    INSERT INTO 프로젝트투입 (투입번호, 프로젝트번호, 직원번호, 직무번호, 투입시작일, 투입종료일, 투입률)
    VALUES (9909112, 'P2027999', 'E2014020', 1, DATE '2027-02-01', DATE '2027-02-08', 100);
    SELECT COUNT(*) INTO matched FROM 프로젝트투입 WHERE 투입번호 IN (9909111,9909112) AND 요청번호 IS NULL;
    IF matched<>2 THEN RAISE_APPLICATION_ERROR(-20982,'NULL 요청 정상 배정 불일치'); END IF;
    DBMS_OUTPUT.PUT_LINE('PASS | 동일 PM, 요청번호 NULL, 서로 다른 기간의 정상 배정 2건');

    add_request(9909101, 2);
    add_request(9909102, 1);
    SELECT 처리일시 INTO saved_approved_at FROM 투입요청 WHERE 요청번호=9909101;
    add_allocation(9909121, 'E2016012', 9909101, DATE '2027-01-10', DATE '2027-01-12');
    SELECT 요청상태 INTO state_value FROM 투입요청 WHERE 요청번호=9909101;
    IF state_value<>'충원중' THEN RAISE_APPLICATION_ERROR(-20982,'첫 배정 후 상태 불일치'); END IF;

    SAVEPOINT uq_duplicate_probe;
    BEGIN
      add_allocation(9909122, 'E2016012', 9909101, DATE '2027-01-13', DATE '2027-01-14');
      IF index_installed=1 THEN RAISE_APPLICATION_ERROR(-20982,'중복 배정이 차단되지 않음'); END IF;
      SELECT 요청상태 INTO state_value FROM 투입요청 WHERE 요청번호=9909101;
      IF state_value<>'충원완료' THEN RAISE_APPLICATION_ERROR(-20982,'적용 전 중복 행 전이 불일치'); END IF;
      DBMS_OUTPUT.PUT_LINE('BEFORE | 동일인 2행 직접 SQL 허용, 이 두 행으로 충원완료');
    EXCEPTION WHEN DUP_VAL_ON_INDEX THEN
      error_text := SQLERRM;
      IF index_installed<>1 OR INSTR(UPPER(error_text),'UQ_ASSIGN_REQ_EMP')=0 THEN RAISE; END IF;
      DBMS_OUTPUT.PUT_LINE('PASS | 직접 SQL에서 같은 요청·직원 차단 | '||error_text);
    END;
    ROLLBACK TO uq_duplicate_probe;
    SELECT 요청상태 INTO state_value FROM 투입요청 WHERE 요청번호=9909101;
    IF state_value<>'충원중' THEN RAISE_APPLICATION_ERROR(-20982,'중복 검증 원복 후 상태 불일치'); END IF;

    add_allocation(9909123, 'E2016012', 9909102, DATE '2027-01-16', DATE '2027-01-17');
    DBMS_OUTPUT.PUT_LINE('PASS | 서로 다른 요청에 동일 개발자 배정');
    add_allocation(9909124, 'E2018014', 9909101, DATE '2027-01-10', DATE '2027-01-12');
    SELECT 요청상태, 처리자직원번호, 처리일시 INTO state_value, approver, approved_at
    FROM 투입요청 WHERE 요청번호=9909101;
    IF state_value<>'충원완료' OR approver<>'E2025081' OR approved_at<>saved_approved_at THEN
      RAISE_APPLICATION_ERROR(-20982,'자동 완료 또는 승인 정보 보존 불일치');
    END IF;
    DBMS_OUTPUT.PUT_LINE('PASS | 동일 요청에 서로 다른 2명 배정, 자동 충원완료, 승인 정보 보존');
    DBP_BR.check_all;
    DBMS_OUTPUT.PUT_LINE('PASS | 업무규칙 전체 검사');
    ROLLBACK TO uq_test_start;
    DBMS_OUTPUT.PUT_LINE('PASS | SAVEPOINT로 테스트 데이터 원복');
  EXCEPTION WHEN OTHERS THEN
    ROLLBACK TO uq_test_start;
    RAISE;
  END;
END;
/
