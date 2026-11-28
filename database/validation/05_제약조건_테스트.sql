-- 05_제약조건_테스트.sql (업무규칙 트리거 설치 이후 실행 버전)
-- DBPROJECT에서 F5 실행 / 기존 데이터를 남기는 안전한 음성(실패 기대) 테스트
-- COMMIT 없음. 각 테스트는 SAVEPOINT로 변경을 되돌림.
-- 03_DDL_업무규칙_구현.sql 이후에도 선언적 제약조건에 직접 도달하도록 테스트 DML 조정.
-- 임의로 트리거를 DISABLE하지 않음.
-- 메시지 PASS: 지정한 제약조건 오류가 발생함. FAIL: 코드 검토 필요.
SET SERVEROUTPUT ON SIZE UNLIMITED;
SET DEFINE OFF;

DECLARE
  v_total PLS_INTEGER := 0;
  v_pass  PLS_INTEGER := 0;
  v_rows PLS_INTEGER;

  PROCEDURE test_fail(
    p_name IN VARCHAR2,
    p_sql IN VARCHAR2,
    p_expected_code IN PLS_INTEGER
  ) IS
    v_actual_code PLS_INTEGER := 0;
    v_actual_msg VARCHAR2(1000) := '오류 없이 통과';
  BEGIN
    SAVEPOINT test_only;
    BEGIN
      EXECUTE IMMEDIATE p_sql;
    EXCEPTION
      WHEN OTHERS THEN
        v_actual_code := SQLCODE;
        v_actual_msg := SUBSTR(SQLERRM, 1, 300);
    END;
    ROLLBACK TO test_only;

    v_total := v_total + 1;
    IF v_actual_code = p_expected_code THEN
      v_pass := v_pass + 1;
      DBMS_OUTPUT.PUT_LINE('PASS ['||p_name||'] 기대 오류 '||p_expected_code);
    ELSE
      DBMS_OUTPUT.PUT_LINE('FAIL ['||p_name||'] 기대='||p_expected_code||
        ', 실제='||v_actual_code||', '||v_actual_msg);
    END IF;
  END test_fail;

BEGIN
  SELECT COUNT(*) INTO v_rows FROM 직원 WHERE 직원번호 = 'E2025001';
  IF v_rows <> 1 THEN
    RAISE_APPLICATION_ERROR(-20100, '테스트 전제 미충족: E2025001 직원 없음');
  END IF;

  SELECT COUNT(*) INTO v_rows FROM 프로젝트투입 WHERE 투입번호 = 1;
  IF v_rows <> 1 THEN
    RAISE_APPLICATION_ERROR(-20101, '테스트 전제 미충족: 투입번호 1 없음');
  END IF;

  SELECT COUNT(*) INTO v_rows FROM 평가항목결과
    WHERE 평가번호 = 1 AND 평가항목번호 = 1;
  IF v_rows <> 1 THEN
    RAISE_APPLICATION_ERROR(-20102, '테스트 전제 미충족: 평가번호 1 항목 1 없음');
  END IF;

  test_fail('직원 PK 중복',
    'INSERT INTO 직원 SELECT * FROM 직원 WHERE 직원번호 = ''E2025001''', -1);

  test_fail('로그인 ID UQ 중복',
    'UPDATE 계정 SET "로그인ID" = ''demo001'' WHERE 직원번호 = ''E2025002''', -1);

  test_fail('기술명 UQ 중복',
    'INSERT INTO 기술 (기술번호,기술명) VALUES (9001,''Java'')', -1);

  test_fail('직원명 NOT NULL',
    'UPDATE 직원 SET 직원명 = NULL WHERE 직원번호 = ''E2025001''', -1407);

  test_fail('존재하지 않는 개발자 FK',
    'INSERT INTO 보유기술 (직원번호, 기술번호, 숙련도, 경험개월수) '||
    'SELECT ''E9999999'', MIN(기술번호), ''중'', 0 FROM 기술', -2291);

  test_fail('투입률 CHECK (150)',
    'UPDATE 프로젝트투입 SET 투입률 = 150 WHERE 투입번호 = 1', -2290);

  test_fail('평점 CHECK (6점)',
    'UPDATE 평가항목결과 SET 평점 = 6 WHERE 평가번호 = 1 AND 평가항목번호 = 1', -2290);

  test_fail('투입요청 요청투입률 CHECK (70)',
    'UPDATE 투입요청 SET 요청투입률 = 70 WHERE 요청번호 = 1', -2290);

  test_fail('프로젝트 종료예정일 CHECK',
    'UPDATE 프로젝트 SET 종료예정일자 = DATE ''2025-01-01'' WHERE 프로젝트번호 = ''P2026001''', -2290);

  test_fail('직원구분 CHECK',
    'INSERT INTO 직원 (직원번호, 직원명, 주민등록번호, 주민등록번호해시, '||
    '최종학력, 입사일, 재직상태, 직원구분) '||
    'VALUES (''E2026999'', ''제약검사'', ''TEST-RRN-0001'', '||
    'RPAD(''Z'',64,''Z''), ''학사'', DATE ''2026-01-01'', ''재직'', ''영업'')', -2290);

  DBMS_OUTPUT.PUT_LINE('===== 결과: '||v_pass||'/'||v_total||' PASS =====');
  IF v_pass <> v_total THEN
    DBMS_OUTPUT.PUT_LINE('주의: 일부 테스트가 예상과 다름. 오류 메시지 확인.');
  END IF;
EXCEPTION
  WHEN OTHERS THEN
    DBMS_OUTPUT.PUT_LINE('테스트 자체 오류: '||SQLERRM);
    RAISE;
END;
/

-- 검증 후 기존 데이터 수가 그대로인지 확인 (읽기 전용)
SELECT '직원' AS 대상, COUNT(*) AS 건수 FROM 직원
UNION ALL SELECT '프로젝트투입', COUNT(*) FROM 프로젝트투입
UNION ALL SELECT '프로젝트평가', COUNT(*) FROM 프로젝트평가;
