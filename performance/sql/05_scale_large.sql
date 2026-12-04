-- DBPROJECT_PERF_LARGE 전용. 01 구축 DDL과 02 시드 적재 후, 03 업무규칙 설치 전에 1회 실행.
-- 28반기 × 7웨이브의 합성 실험 데이터. 기존 성능·시연 스키마에는 연결하지 않는다.
SET SERVEROUTPUT ON
WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK

DECLARE
  rounds CONSTANT PLS_INTEGER := 28;
  waves CONSTANT PLS_INTEGER := 7;
  n NUMBER;
  base_count NUMBER;
  new_count NUMBER;
  round_key NUMBER;
  round_start DATE;
  slot_start DATE;
  key_offset NUMBER;
  project_offset NUMBER;
  wave_index PLS_INTEGER;
  round_evaluations NUMBER;
  round_items NUMBER;
BEGIN
  IF SYS_CONTEXT('USERENV','SESSION_USER') <> 'DBPROJECT_PERF_LARGE'
     OR SYS_CONTEXT('USERENV','CURRENT_SCHEMA') <> 'DBPROJECT_PERF_LARGE'
     OR SYS_CONTEXT('USERENV','PROXY_USER') IS NOT NULL THEN
    RAISE_APPLICATION_ERROR(-20980,'실험 소유자 전용 스크립트입니다.');
  END IF;
  SELECT COUNT(*) INTO n FROM USER_OBJECTS WHERE OBJECT_NAME = 'DBP_BR';
  IF n <> 0 THEN
    RAISE_APPLICATION_ERROR(-20982,'03 설치 전의 초기 시드를 준비하세요.');
  END IF;
  SELECT COUNT(*) INTO n FROM USER_TRIGGERS WHERE TRIGGER_NAME = 'DBP_TR_EMP' AND STATUS = 'ENABLED';
  IF n <> 1 THEN
    RAISE_APPLICATION_ERROR(-20982,'초기 직원 채번 트리거를 확인하세요.');
  END IF;
  SELECT COUNT(*) INTO n FROM USER_TABLES;
  IF n <> 27 THEN RAISE_APPLICATION_ERROR(-20982,'27개 초기 테이블이 필요합니다.'); END IF;
  SELECT COUNT(*) INTO n FROM 직원;
  SELECT COUNT(*) INTO base_count FROM 프로젝트평가;
  SELECT COUNT(*) INTO new_count FROM 평가항목결과;
  IF n <> 100 OR base_count <> 512 OR new_count <> 1024 THEN
    RAISE_APPLICATION_ERROR(-20982,'초기 시드 100명·평가 512건·항목 1024건을 확인하세요.');
  END IF;
  SELECT COUNT(*) INTO n FROM 개발자 WHERE TO_NUMBER(SUBSTR(직원번호,6)) BETWEEN 1 AND 70;
  IF n <> 70 THEN RAISE_APPLICATION_ERROR(-20982,'초기 개발자 번호 범위를 확인하세요.'); END IF;
  SELECT COUNT(*) INTO n FROM 프로젝트 WHERE 프로젝트번호 BETWEEN 'P2026001' AND 'P2026020'
    AND 종료일자 IS NOT NULL AND 중단상태 IS NULL;
  IF n <> 20 THEN RAISE_APPLICATION_ERROR(-20982,'시드 종료 프로젝트 20건이 필요합니다.'); END IF;
  SELECT COUNT(*) INTO n FROM 평가회차 WHERE 연도 = 2026 AND 회차번호 IN (1,2);
  IF n <> 2 THEN RAISE_APPLICATION_ERROR(-20982,'초기 2026년 두 회차가 필요합니다.'); END IF;

  -- 70명의 시드 역할을 유지한 채 5개 집단을 만들고, 역할 1~50에만 여섯째 집단을 둡니다.
  -- 각 역할의 직원번호는 E2027 + (역할 + 70×집단번호)이며 최대 순번은 400입니다.
  INSERT INTO 직원 (직원번호, 직원명, 주민등록번호, 주민등록번호해시, 최종학력, 입사일, 직원구분)
  SELECT id, '대규모실험개발자 '||SUBSTR(id,6), 'PERF_PLACEHOLDER_'||SUBSTR(id,6),
         RAWTOHEX(STANDARD_HASH('PERF_EMP_'||SUBSTR(id,6),'SHA256')),
         최종학력, DATE '2027-01-01', '개발자'
  FROM (
    SELECT 'E2027'||TO_CHAR(TO_NUMBER(SUBSTR(d.직원번호,6))+70*b.bucket,'FM000') AS id, e.최종학력
    FROM 개발자 d JOIN 직원 e ON e.직원번호=d.직원번호
    CROSS JOIN (SELECT LEVEL-1 AS bucket FROM DUAL CONNECT BY LEVEL<=6) b
    WHERE TO_NUMBER(SUBSTR(d.직원번호,6))+70*b.bucket<=400
  );
  INSERT INTO 개발자 (직원번호, 기술등급)
  SELECT e.직원번호, d.기술등급 FROM 직원 e JOIN 개발자 d
    ON TO_NUMBER(SUBSTR(d.직원번호,6))=MOD(TO_NUMBER(SUBSTR(e.직원번호,6))-1,70)+1
  WHERE SUBSTR(e.직원번호,2,4)='2027';
  INSERT INTO 계정 (직원번호,"로그인ID",비밀번호해시)
  SELECT 직원번호, 'perf_large_'||직원번호, 'PERF_SYNTHETIC_DISABLED'
  FROM 개발자 WHERE SUBSTR(직원번호,2,4)='2027';
  INSERT INTO 보유기술 (직원번호, 기술번호, 숙련도, 경험개월수)
  SELECT d.직원번호, s.기술번호, s.숙련도, s.경험개월수
  FROM 개발자 d JOIN 보유기술 s
    ON TO_NUMBER(SUBSTR(s.직원번호,6))=MOD(TO_NUMBER(SUBSTR(d.직원번호,6))-1,70)+1
  WHERE SUBSTR(d.직원번호,2,4)='2027' AND SUBSTR(s.직원번호,2,4)<>'2027';
  INSERT INTO 외부경력 (경력번호, 직원번호, 회사명, 담당직무, 근무시작일, 근무종료일, 담당업무)
  SELECT 1000000+10000*TRUNC((TO_NUMBER(SUBSTR(d.직원번호,6))-1)/70)+s.경력번호,
         d.직원번호, s.회사명, s.담당직무, s.근무시작일, s.근무종료일, s.담당업무
  FROM 개발자 d JOIN 외부경력 s
    ON TO_NUMBER(SUBSTR(s.직원번호,6))=MOD(TO_NUMBER(SUBSTR(d.직원번호,6))-1,70)+1
  WHERE SUBSTR(d.직원번호,2,4)='2027' AND SUBSTR(s.직원번호,2,4)<>'2027';

  FOR r IN 1..rounds LOOP
    round_key := 1000+r;
    round_start := ADD_MONTHS(DATE '2027-01-01', 6*(r-1));
    INSERT INTO 평가회차 (회차번호, 연도, 회차구분, 시작일, 종료일)
    VALUES (round_key, EXTRACT(YEAR FROM round_start),
            CASE WHEN MOD(r,2)=1 THEN '상반기' ELSE '하반기' END,
            round_start, ADD_MONTHS(round_start,6)-1);
    INSERT INTO 평가유형가중치 (회차번호, 평가유형, 가중치)
    SELECT round_key, 평가유형, 가중치 FROM 평가유형가중치
    WHERE 회차번호 = CASE WHEN MOD(r,2)=1 THEN 1 ELSE 2 END;

    FOR w IN 1..waves LOOP
      -- 웨이브마다 같은 역할의 다른 개발자를 쓰므로 PM·요청·배정·피평가자 대응이 유지됩니다.
      wave_index := (r-1)*waves + w-1;
      slot_start := round_start + 16*(w-1);
      key_offset := 1000000 + 1000*(11*(r-1)+w);
      project_offset := 1000000 + 100*(11*(r-1)+w);
      INSERT INTO 프로젝트
        (프로젝트번호, 프로젝트명, 착수일자, 종료예정일자, 최초종료예정일자, 종료일자, 발주처번호)
      SELECT 'P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(p.프로젝트번호,6))),
             p.프로젝트명, slot_start+CASE WHEN p.프로젝트번호 > 'P2026010' THEN 8 ELSE 0 END,
             slot_start+CASE WHEN p.프로젝트번호 > 'P2026010' THEN 12 ELSE 4 END,
             slot_start+CASE WHEN p.프로젝트번호 > 'P2026010' THEN 12 ELSE 4 END,
             slot_start+CASE WHEN p.프로젝트번호 > 'P2026010' THEN 12 ELSE 4 END, p.발주처번호
      FROM 프로젝트 p WHERE p.프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';

      INSERT INTO 프로젝트요구기술 (프로젝트번호, 기술번호, 필수여부, 최소기술등급)
      SELECT 'P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(프로젝트번호,6))), 기술번호, 필수여부, 최소기술등급
      FROM 프로젝트요구기술 WHERE 프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';

      INSERT INTO 프로젝트인력계획
        (계획번호, 프로젝트번호, 직무번호, 계획시작일, 계획종료일, 필요인원, 필요투입률, 비고)
      SELECT key_offset+s.계획번호, p.프로젝트번호, s.직무번호,
             p.착수일자, p.종료일자, s.필요인원, s.필요투입률, s.비고
      FROM 프로젝트인력계획 s JOIN 프로젝트 p
        ON p.프로젝트번호='P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(s.프로젝트번호,6)))
      WHERE s.프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';

      INSERT INTO 투입요청
        (요청번호, 프로젝트번호, 요청자직원번호, 직무번호, 필요인원, 요청시작일, 요청종료일,
         요청투입률, 요청사유, 요청상태, 처리자직원번호, 요청일시, 처리일시, 승인인원, 승인투입률, 처리의견)
      SELECT key_offset+s.요청번호, p.프로젝트번호, 'E2027'||TO_CHAR(TO_NUMBER(SUBSTR(s.요청자직원번호,6))
                 +70*MOD(wave_index,CASE WHEN TO_NUMBER(SUBSTR(s.요청자직원번호,6))<=50 THEN 6 ELSE 5 END),'FM000'),
             s.직무번호, s.필요인원, p.착수일자, p.종료일자, s.요청투입률, s.요청사유, s.요청상태,
             s.처리자직원번호, CAST(p.착수일자 AS TIMESTAMP)+INTERVAL '8' HOUR,
             CAST(p.착수일자 AS TIMESTAMP)+INTERVAL '9' HOUR, s.승인인원, s.승인투입률, s.처리의견
      FROM 투입요청 s JOIN 프로젝트 p
        ON p.프로젝트번호='P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(s.프로젝트번호,6)))
      WHERE s.프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';

      INSERT INTO 프로젝트투입 (투입번호, 프로젝트번호, 직원번호, 직무번호, 투입시작일, 투입종료일, 투입률, 요청번호)
      SELECT key_offset+s.투입번호, p.프로젝트번호, 'E2027'||TO_CHAR(TO_NUMBER(SUBSTR(s.직원번호,6))
                 +70*MOD(wave_index,CASE WHEN TO_NUMBER(SUBSTR(s.직원번호,6))<=50 THEN 6 ELSE 5 END),'FM000'), s.직무번호,
             p.착수일자, p.종료일자, s.투입률, key_offset+s.요청번호
      FROM 프로젝트투입 s JOIN 프로젝트 p
        ON p.프로젝트번호='P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(s.프로젝트번호,6)))
      WHERE s.프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';

      INSERT INTO 고객평가의뢰
        (의뢰번호, 프로젝트번호, 고객사담당자번호, "담당PM투입번호", 평가의뢰일자, 회신일자, 결과보고일자)
      SELECT key_offset+s.의뢰번호, p.프로젝트번호, s.고객사담당자번호, key_offset+s."담당PM투입번호",
             p.종료일자+1, p.종료일자+2, p.종료일자+3
      FROM 고객평가의뢰 s JOIN 프로젝트 p
        ON p.프로젝트번호='P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(s.프로젝트번호,6)))
      WHERE s.프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';

      INSERT INTO 프로젝트평가 (평가번호, 프로젝트번호, 피평가자직원번호, 평가유형, 평가일자, 회차번호)
      SELECT key_offset+s.평가번호, p.프로젝트번호, 'E2027'||TO_CHAR(TO_NUMBER(SUBSTR(s.피평가자직원번호,6))
                 +70*MOD(wave_index,CASE WHEN TO_NUMBER(SUBSTR(s.피평가자직원번호,6))<=50 THEN 6 ELSE 5 END),'FM000'),
             s.평가유형, p.종료일자+3, round_key
      FROM 프로젝트평가 s JOIN 프로젝트 p
        ON p.프로젝트번호='P'||TO_CHAR(project_offset+TO_NUMBER(SUBSTR(s.프로젝트번호,6)))
      WHERE s.프로젝트번호 BETWEEN 'P2026001' AND 'P2026020';
      IF SQL%ROWCOUNT <> 512 THEN RAISE_APPLICATION_ERROR(-20983,'웨이브 평가 512건 불일치'); END IF;

      INSERT INTO PM평가 (평가번호, 평가자투입번호)
      SELECT key_offset+평가번호, key_offset+평가자투입번호 FROM PM평가 WHERE 평가번호 BETWEEN 1 AND 512;
      INSERT INTO 고객평가 (평가번호, 의뢰번호)
      SELECT key_offset+평가번호, key_offset+의뢰번호 FROM 고객평가 WHERE 평가번호 BETWEEN 1 AND 512;
      INSERT INTO 동료평가 (평가번호, 평가자투입번호)
      SELECT key_offset+평가번호, key_offset+평가자투입번호 FROM 동료평가 WHERE 평가번호 BETWEEN 1 AND 512;
      INSERT INTO 자기평가 (평가번호)
      SELECT key_offset+평가번호 FROM 자기평가 WHERE 평가번호 BETWEEN 1 AND 512;
      INSERT INTO 평가항목결과 (평가번호, 평가항목번호, 평점, 평가내용)
      SELECT key_offset+평가번호, 평가항목번호,
             1+MOD(평점-1+r+w+평가항목번호,5), '합성 평가 근거'
      FROM 평가항목결과 WHERE 평가번호 BETWEEN 1 AND 512;
      IF SQL%ROWCOUNT <> 1024 THEN RAISE_APPLICATION_ERROR(-20983,'웨이브 항목 1024건 불일치'); END IF;
    END LOOP;
  END LOOP;

  SELECT COUNT(*) INTO n FROM 직원;
  SELECT COUNT(*) INTO base_count FROM 프로젝트평가;
  SELECT COUNT(*) INTO new_count FROM 평가항목결과;
  IF n <> 500 OR base_count <> 512*(1+rounds*waves)
     OR new_count <> 1024*(1+rounds*waves) THEN
    RAISE_APPLICATION_ERROR(-20984,'확대 적재 건수가 예상과 다릅니다.');
  END IF;
  SELECT COUNT(*) INTO round_evaluations FROM 프로젝트평가 WHERE 회차번호=1001;
  SELECT COUNT(*) INTO round_items FROM 평가항목결과 i
    JOIN 프로젝트평가 p ON p.평가번호=i.평가번호 WHERE p.회차번호=1001;
  IF round_evaluations<>3584 OR round_items<>7168 THEN
    RAISE_APPLICATION_ERROR(-20984,'1001회차 평가·항목 수 불일치');
  END IF;
  SELECT COUNT(*) INTO n FROM 개발자 d
  WHERE SUBSTR(d.직원번호,2,4)='2027'
    AND EXISTS (SELECT 1 FROM 계정 a WHERE a.직원번호=d.직원번호)
    AND EXISTS (SELECT 1 FROM 보유기술 s WHERE s.직원번호=d.직원번호)
    AND EXISTS (SELECT 1 FROM 프로젝트투입 a WHERE a.직원번호=d.직원번호)
    AND EXISTS (SELECT 1 FROM 프로젝트평가 p WHERE p.피평가자직원번호=d.직원번호 AND p.회차번호=1001);
  IF n<>400 THEN RAISE_APPLICATION_ERROR(-20984,'합성 개발자 400명의 계정·기술·투입·평가 연결 불일치'); END IF;
  n := 500;
  COMMIT;
  DBMS_OUTPUT.PUT_LINE('직원='||n||', 평가='||base_count||', 항목='||new_count);
  DBMS_OUTPUT.PUT_LINE('이어서 03의 업무규칙 설치 및 DBP_BR.check_all을 완료하세요.');
EXCEPTION
  WHEN OTHERS THEN
    ROLLBACK;
    RAISE;
END;
/
