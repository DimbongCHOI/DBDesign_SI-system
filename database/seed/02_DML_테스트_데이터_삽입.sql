  -- 데이터베이스설계 / Oracle 테스트 데이터 적재 스크립트
  -- 먼저 01_DDL_테이블_및_제약조건_생성.sql로 27개 테이블 및 자동채번 시퀀스/트리거를 생성한 후 실행
  -- 실행 조건: 27개 테이블이 모두 비어 있어야 하며, 이 스크립트는 데이터를 삭제하지 않음
  -- 데이터 구성: 입사연도·기술등급·외부경력·직원 상태·투입률/기간·평가내용 등 다양한 업무 사례 포함
  -- 투입요청 136건: 프로그래머 2명 충원 요청 30건 + 기타 직무 요청 100건 + 미배정 요청 6건
  -- PM 투입을 제외한 모든 프로젝트투입은 승인된 투입요청과 연결됨
  -- SQL 전체가 성공할 때 한 번만 COMMIT; 실패하면 ROLLBACK.
  -- 과제 요구사항: 직원 100명(개발자 70명 + 기타 30명), 2026년 월별 진행 프로젝트 10개
  -- 전부 가상의 데모 데이터. 암호문/해시 표기는 실제 인증 및 암호화용이 아님.
  -- SQL Developer: 해당 Oracle 스키마 연결 후 F5(스크립트 실행)

  SET SERVEROUTPUT ON SIZE UNLIMITED;
  SET DEFINE OFF;

  DECLARE
    v_names SYS.ODCIVARCHAR2LIST := SYS.ODCIVARCHAR2LIST(
      '김민준','이서준','박도윤','최지호','정하준','강시우','조주원','윤예준','장현우','임도현',
      '김지훈','이준서','박민재','최서우','정우진','강지환','조건우','윤하율','장승우','임태윤',
      '김유진','이서연','박지우','최수빈','정지민','강하은','조예은','윤서윤','장채원','임다은',
      '김서현','이지윤','박나은','최민서','정하린','강소윤','조아린','윤시아','장윤서','임유나',
      '김준혁','이도현','박시현','최정우','정태민','강승현','조재윤','윤민성','장현준','임지한',
      '김예린','이지아','박서아','최가은','정채은','강유정','조다현','윤수아','장혜원','임나연',
      '김동현','이민규','박준영','최성민','정재현','강서진','조태현','윤건희','장민혁','임준호',
      '김하영','이소민','박예진','최은서','정수연','강채린','조유림','윤서희','장지은','임하나',
      '김진우','이태훈','박경민','최재민','정승민','강민호','조시윤','윤도겸','장준수','임성준',
      '김지은','이유진','박서윤','최지원','정예원','강민지','조서영','윤다빈','장수민','임지현'
    );
    TYPE t_emp_id_map IS TABLE OF VARCHAR2(8) INDEX BY PLS_INTEGER;
    TYPE t_hire_map IS TABLE OF DATE INDEX BY PLS_INTEGER;
    TYPE t_year_map IS TABLE OF PLS_INTEGER INDEX BY PLS_INTEGER;
    TYPE t_grade_map IS TABLE OF VARCHAR2(10) INDEX BY PLS_INTEGER;
    TYPE t_exp_map IS TABLE OF PLS_INTEGER INDEX BY PLS_INTEGER;
    v_ids          t_emp_id_map;
    v_hires        t_hire_map;
    v_years        t_year_map;
    v_grades       t_grade_map;
    v_exp_years    t_exp_map;
    v_emp_id       VARCHAR2(8);
    v_hire_date    DATE;
    v_hire_year    PLS_INTEGER;
    v_career_seq   PLS_INTEGER := 0;
    v_career_years PLS_INTEGER;
    v_exp_months   PLS_INTEGER;
    v_staff_status VARCHAR2(10);
    v_retire_date  DATE;
    v_project_names SYS.ODCIVARCHAR2LIST := SYS.ODCIVARCHAR2LIST(
      '공공 민원 통합포털 고도화','물류 주문 추적 시스템','전자문서 결재 플랫폼','대학 학사행정 통합','금융 고객센터 CRM',
      '의료 예약·접수 연계','제조 설비 모니터링','유통 재고관리 ERP','사내 협업 포털 개편','데이터 분석 대시보드',
      '공공기관 클라우드 전환','B2B 주문관리 시스템','인사·급여 데이터 통합','교육 콘텐츠 관리 플랫폼','보험 계약 처리 자동화',
      '병원 검사정보 연계','생산품질 추적 시스템','쇼핑몰 고객 데이터 통합','로그 수집·보안 관제','기업 API 게이트웨이 구축',
      '민원 처리 자동분류','스마트 창고 운영 플랫폼','대학 연구과제 관리','은행 내부 감사 시스템','구매·공급망 최적화',
      '전자세금계산서 연동','재택근무 협업 시스템','공정 이상탐지 시스템','고객 상담 이력 통합','디지털 자산관리 플랫폼'
    );
    v_emp_name     VARCHAR2(50);
    v_emp_type     VARCHAR2(30);
    v_grade        VARCHAR2(10);
    v_project_id   VARCHAR2(8);
    v_requester_id VARCHAR2(8);
    v_handler_id   VARCHAR2(8);
    v_staff_id     VARCHAR2(8);
    v_project_name VARCHAR2(200);
    v_start        DATE;
    v_assn_start   DATE;
    v_assn_end     DATE;
    v_assn_rate    PLS_INTEGER;
    v_program_rate PLS_INTEGER;
    v_secondary1   PLS_INTEGER;
    v_secondary2   PLS_INTEGER;
    v_new_req_status VARCHAR2(20);
    v_end          DATE;
    v_month        DATE;
    v_slot         PLS_INTEGER;
    v_staff        PLS_INTEGER;
    v_job          PLS_INTEGER;
    v_assn         PLS_INTEGER;
    v_req_id       PLS_INTEGER := 0;
    v_eval_id      PLS_INTEGER := 0;
    v_pm_assn      PLS_INTEGER;
    v_peer_assn    PLS_INTEGER;
    v_extra_req_seq PLS_INTEGER := 30;  -- 추가 일반 투입 요청번호 31~130
    v_extra_req_current PLS_INTEGER;
    v_count        PLS_INTEGER;
    v_eval_date    DATE;
    v_round        PLS_INTEGER;
    v_score1       PLS_INTEGER;
    v_score2       PLS_INTEGER;

    -- 중요: SQL 구문에는 지역 함수를 사용하지 않음. 변수만 INSERT에 전달.
    PROCEDURE add_eval(
      p_project_id IN VARCHAR2,
      p_project_no IN PLS_INTEGER,
      p_staff_id   IN VARCHAR2,
      p_kind       IN VARCHAR2,
      p_evaluator  IN PLS_INTEGER DEFAULT NULL,
      p_req_id     IN PLS_INTEGER DEFAULT NULL
    ) IS
    BEGIN
      v_eval_id := v_eval_id + 1;
      IF p_project_no <= 10 THEN
        v_eval_date := DATE '2026-04-07'; -- 상반기 평가회차 안의 날짜
        v_round := 1;
      ELSE
        v_eval_date := DATE '2026-07-07'; -- 하반기 평가회차 안의 날짜
        v_round := 2;
      END IF;

      INSERT INTO 프로젝트평가
        (평가번호, 프로젝트번호, 피평가자직원번호, 평가유형, 평가일자, 회차번호)
      VALUES
        (v_eval_id, p_project_id, p_staff_id, p_kind, v_eval_date, v_round);

      IF p_kind = '고객' THEN
        INSERT INTO 고객평가 (평가번호, 의뢰번호)
        VALUES (v_eval_id, p_req_id);
      ELSIF p_kind = 'PM' THEN
        INSERT INTO PM평가 (평가번호, 평가자투입번호)
        VALUES (v_eval_id, p_evaluator);
      ELSIF p_kind = '동료' THEN
        INSERT INTO 동료평가 (평가번호, 평가자투입번호)
        VALUES (v_eval_id, p_evaluator);
      ELSIF p_kind = '자기' THEN
        INSERT INTO 자기평가 (평가번호)
        VALUES (v_eval_id);
      ELSE
        RAISE_APPLICATION_ERROR(-20010, '알 수 없는 평가유형');
      END IF;

      -- 점수 1~5의 분포와 근거 문구를 다양화 (모든 내용은 허구의 평가 예시).
      v_score1 := 1 + MOD(v_eval_id * 7 + p_project_no, 5);
      v_score2 := 1 + MOD(v_eval_id * 3 + p_project_no + 2, 5);
      INSERT INTO 평가항목결과 (평가번호, 평가항목번호, 평점, 평가내용)
      VALUES (v_eval_id, 1, v_score1,
              CASE WHEN v_score1 = 5 THEN '업무 이해도가 높고 주요 산출물을 기한 내 제출함'
                  WHEN v_score1 = 4 THEN '담당 과제를 안정적으로 수행하고 결함 대응이 신속함'
                  WHEN v_score1 = 3 THEN '핵심 업무는 수행했으나 일부 일정 관리 개선이 필요함'
                  WHEN v_score1 = 2 THEN '변경 요구사항 대응이 지연되어 일정 조정이 필요했음'
                  ELSE '반복적인 산출물 검토 및 추가 교육이 필요했음' END);
      INSERT INTO 평가항목결과 (평가번호, 평가항목번호, 평점, 평가내용)
      VALUES (v_eval_id, 2, v_score2,
              CASE WHEN v_score2 = 5 THEN '고객과 팀원의 피드백을 선제적으로 공유함'
                  WHEN v_score2 = 4 THEN '이슈 발생 시 이해관계자에게 명확하게 전달함'
                  WHEN v_score2 = 3 THEN '정례 회의에 참여했으나 진행 상황 공유가 다소 늦었음'
                  WHEN v_score2 = 2 THEN '변경사항 전달이 누락되어 협의가 반복됨'
                  ELSE '협업 요청에 대한 응답과 보고 절차 개선이 필요했음' END);
    END add_eval;

  BEGIN
    -- 데이터 유무 전체 확인. 하나라도 있으면 삽입을 중단해 중복 실행 방지.
    -- 주의: USER_TABLES의 전체 테이블 수가 27개여야 하므로 새 전용 스키마를 권장.
    SELECT COUNT(*) INTO v_count FROM USER_TABLES;
    IF v_count <> 27 THEN
      RAISE_APPLICATION_ERROR(-20001, '테이블 수가 27개가 아닙니다: ' || v_count);
    END IF;
    FOR t IN (SELECT TABLE_NAME FROM USER_TABLES) LOOP
      EXECUTE IMMEDIATE
        'SELECT COUNT(*) FROM "' || t.TABLE_NAME || '"'
        INTO v_count;
      IF v_count > 0 THEN
        RAISE_APPLICATION_ERROR(-20002,
          '기존 데이터가 존재합니다: ' || t.TABLE_NAME || ' (' || v_count || '건)');
      END IF;
    END LOOP;

    -- 1. 기술 / 직무 / 평가항목 / 평가회차 / 평가 가중치
    INSERT INTO 기술 (기술번호, 기술명) VALUES (1, 'Java');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (2, 'SQL');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (3, 'Git');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (4, 'Spring Boot');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (5, 'Python');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (6, 'Oracle Database');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (7, 'React');
    INSERT INTO 기술 (기술번호, 기술명) VALUES (8, 'Docker');

    INSERT INTO 직무 (직무번호, 직무명) VALUES (1, 'PM');
    INSERT INTO 직무 (직무번호, 직무명) VALUES (2, 'PL');
    INSERT INTO 직무 (직무번호, 직무명) VALUES (3, '분석자');
    INSERT INTO 직무 (직무번호, 직무명) VALUES (4, '설계자');
    INSERT INTO 직무 (직무번호, 직무명) VALUES (5, '프로그래머');
    INSERT INTO 직무 (직무번호, 직무명) VALUES (6, '테스터');

    INSERT INTO 평가항목 (평가항목번호, 평가항목명) VALUES (1, '업무수행');
    INSERT INTO 평가항목 (평가항목번호, 평가항목명) VALUES (2, '커뮤니케이션 능력');
    INSERT INTO 평가회차 (회차번호, 연도, 회차구분, 시작일, 종료일, 확정여부)
    VALUES (1, 2026, '상반기', DATE '2026-01-01', DATE '2026-06-30', 'N');
    INSERT INTO 평가회차 (회차번호, 연도, 회차구분, 시작일, 종료일, 확정여부)
    VALUES (2, 2026, '하반기', DATE '2026-07-01', DATE '2026-12-31', 'N');

    FOR r IN 1..2 LOOP
      INSERT INTO 평가유형가중치 (회차번호, 평가유형, 가중치) VALUES (r, 'PM', 40);
      INSERT INTO 평가유형가중치 (회차번호, 평가유형, 가중치) VALUES (r, '고객', 30);
      INSERT INTO 평가유형가중치 (회차번호, 평가유형, 가중치) VALUES (r, '동료', 20);
      INSERT INTO 평가유형가중치 (회차번호, 평가유형, 가중치) VALUES (r, '자기', 10);
    END LOOP;

    -- 2. 가상의 발주처와 담당자: 현실적인 업종·업무명, 연락처는 사용 불가 테스트 주소.
    FOR i IN 1..8 LOOP
      INSERT INTO 발주처 (발주처번호, 발주처명, 대표연락처)
      VALUES (i, CASE i
        WHEN 1 THEN '(가상) 한빛물류' WHEN 2 THEN '(가상) 새봄커머스'
        WHEN 3 THEN '(가상) 미래교육재단' WHEN 4 THEN '(가상) 동해제조'
        WHEN 5 THEN '(가상) 그린헬스' WHEN 6 THEN '(가상) 나래금융'
        WHEN 7 THEN '(가상) 우람데이터' ELSE '(가상) 도담서비스' END,
        '02-000-' || LPAD(TO_CHAR(i), 4, '0'));
      INSERT INTO 고객사담당자
        (고객사담당자번호, 발주처번호, 담당자명, 전화번호, 이메일)
      VALUES (i, i, CASE i
        WHEN 1 THEN '한유림' WHEN 2 THEN '김서진'
        WHEN 3 THEN '박주희' WHEN 4 THEN '정영수'
        WHEN 5 THEN '조미래' WHEN 6 THEN '임세연'
        WHEN 7 THEN '최정민' ELSE '윤하빈' END,
        '02-000-' || LPAD(TO_CHAR(1000+i), 4, '0'),
        'contact' || TO_CHAR(i) || '@example.invalid');
    END LOOP;

    -- 3. 직원 100명: 입사연도와 기술등급/담당영역/상태를 자연스럽게 분산.
    -- 주의: 직원번호 E + 입사연도 + 3자리 번호 제약을 만족하게 ID와 입사일을 동시에 생성.
    FOR i IN 1..100 LOOP
      v_hire_year := CASE
        WHEN i IN (1,2,21,81) THEN 2025
        WHEN i BETWEEN 3 AND 10 THEN 2015 + MOD(i,8)
        WHEN i BETWEEN 11 AND 20 THEN 2014 + MOD(i,10)
        WHEN i BETWEEN 22 AND 30 THEN 2017 + MOD(i,8)
        WHEN i BETWEEN 31 AND 40 THEN 2019 + MOD(i,7)
        WHEN i BETWEEN 41 AND 60 THEN 2021 + MOD(i,5)
        WHEN i BETWEEN 61 AND 70 THEN 2022 + MOD(i,4)
        WHEN i BETWEEN 71 AND 80 THEN 2020 + MOD(i,6)
        WHEN i BETWEEN 82 AND 90 THEN 2016 + MOD(i,9)
        ELSE 2019 + MOD(i,7)
      END;
      v_hire_date := ADD_MONTHS(TO_DATE(TO_CHAR(v_hire_year)||'-01-01','YYYY-MM-DD'),
                              MOD(i*5, 11)) + MOD(i*3, 16);
      v_emp_id := NULL; -- DBP_TR_EMP가 직원번호를 자동 생성
      v_years(i) := v_hire_year;
      v_hires(i) := v_hire_date;
      v_emp_name := v_names(i);
      v_emp_type := CASE WHEN i<=70 THEN '개발자'
                        WHEN i<=80 THEN '마케팅직원'
                        WHEN i<=90 THEN '경영관리직원'
                        ELSE '연구개발직원' END;
      v_staff_status := CASE WHEN i IN (73,95) THEN '휴직'
                            WHEN i IN (76,98) THEN '퇴사'
                            ELSE '재직' END;
      v_retire_date := CASE WHEN i=76 THEN DATE '2026-05-31'
                            WHEN i=98 THEN DATE '2026-09-30' ELSE NULL END;

      INSERT INTO 직원
        (직원번호,직원명,주민등록번호,주민등록번호해시,최종학력,
        이메일,전화번호,입사일,재직상태,퇴사일,직원구분)
      VALUES
        (NULL,v_emp_name,'DEMO_CIPHER_'||TO_CHAR(i),
        RAWTOHEX(STANDARD_HASH('DEMO_EMP_'||TO_CHAR(i),'SHA256')),
        CASE WHEN i<=20 AND MOD(i,4)=0 THEN '석사'
              WHEN i>90 AND MOD(i,3)=0 THEN '박사'
              WHEN MOD(i,11)=0 THEN '전문학사'
              WHEN MOD(i,6)=0 THEN '석사' ELSE '학사' END,
        'employee'||TO_CHAR(i)||'@example.invalid',
        '010-0000-'||LPAD(TO_CHAR(i),4,'0'),
        v_hire_date,v_staff_status,v_retire_date,v_emp_type)
      RETURNING 직원번호 INTO v_emp_id;
      v_ids(i) := v_emp_id;
      IF v_emp_id <> 'E'||TO_CHAR(v_hire_year)||LPAD(i,3,'0') THEN
        RAISE_APPLICATION_ERROR(-20701,'초기 데이터 자동채번 순번 불일치: '||i||'/'||v_emp_id);
      END IF;

      INSERT INTO 계정 (직원번호,"로그인ID",비밀번호해시,시스템권한)
      VALUES (v_emp_id,'demo'||LPAD(TO_CHAR(i),3,'0'),
              'TEST_ONLY_NOT_A_PASSWORD_HASH',
              CASE WHEN i IN (81,82) THEN 'ADMIN' ELSE 'EMPLOYEE' END);

      IF i<=70 THEN
        v_grade := CASE
          WHEN i BETWEEN 1 AND 5 OR i BETWEEN 18 AND 20 THEN '특급'
          WHEN i BETWEEN 6 AND 17 OR i IN (21,22,31,32) THEN '고급'
          WHEN i BETWEEN 23 AND 40 OR i BETWEEN 41 AND 48 OR i BETWEEN 66 AND 70 THEN '중급'
          ELSE '초급' END;
        v_grades(i) := v_grade;
        INSERT INTO 개발자(직원번호,기술등급) VALUES(v_emp_id,v_grade);
      ELSIF i<=80 THEN
        INSERT INTO 마케팅직원(직원번호,담당영역)
        VALUES(v_emp_id,CASE MOD(i,4) WHEN 0 THEN '기술제안'
              WHEN 1 THEN '고객사 관리' WHEN 2 THEN 'B2B 영업' ELSE '계약 지원' END);
      ELSIF i<=90 THEN
        INSERT INTO 경영관리직원(직원번호,직책)
        VALUES(v_emp_id,CASE MOD(i,4) WHEN 0 THEN '인사책임자'
              WHEN 1 THEN '인력운영담당' WHEN 2 THEN '프로젝트관리담당' ELSE '사업관리담당' END);
      ELSE
        INSERT INTO 연구개발직원(직원번호,연구분야)
        VALUES(v_emp_id,CASE MOD(i,4) WHEN 0 THEN 'AI·데이터 분석'
              WHEN 1 THEN '클라우드 아키텍처' WHEN 2 THEN '정보보안' ELSE '자동화 플랫폼' END);
      END IF;
    END LOOP;

    -- 4. 개발자 기술 숙련도: 등급/근속기간/외부경력에 비례한 예시 경험개월수.
    -- 외부경력: 고급·특급은 모두 보유, 중급 일부는 이전 회사 경력이 있음.
    FOR i IN 1..70 LOOP
      v_emp_id := v_ids(i);
      v_grade := v_grades(i);
      v_hire_date := v_hires(i);
      v_career_years := CASE v_grade
        WHEN '특급' THEN 7 + MOD(i,5)
        WHEN '고급' THEN 4 + MOD(i,4)
        WHEN '중급' THEN CASE WHEN MOD(i,3)=0 THEN 2 + MOD(i,3) ELSE 0 END
        ELSE 0 END;
      v_exp_years(i) := v_career_years;
      IF v_career_years > 0 THEN
        v_career_seq := v_career_seq + 1;
        INSERT INTO 외부경력
          (경력번호,직원번호,회사명,담당직무,근무시작일,근무종료일,담당업무)
        VALUES (v_career_seq,v_emp_id,
          '(가상) SI기술파트너 '||TO_CHAR(1+MOD(i,12)),
          CASE WHEN i<=10 THEN '프로젝트 리드'
              WHEN i<=20 THEN '선임 개발자'
              WHEN i<=40 THEN '시스템 분석·설계'
              ELSE '애플리케이션 개발' END,
          ADD_MONTHS(TRUNC(v_hire_date)-45,-12*v_career_years)+1,
          TRUNC(v_hire_date)-45,
          CASE WHEN i<=20 THEN 'SI 프로젝트 구축 및 고객 대응'
              WHEN i<=40 THEN '요구사항 분석·시스템 설계'
              ELSE '서비스 개발 및 운영 자동화' END);
      END IF;
      v_exp_months := LEAST(240,(2026-v_years(i))*12 + v_career_years*12);
      FOR tech IN 1..3 LOOP
        INSERT INTO 보유기술(직원번호,기술번호,숙련도,경험개월수)
        VALUES(v_emp_id,tech,
          CASE WHEN v_exp_months>=96 THEN '상'
              WHEN v_exp_months>=36 THEN '중' ELSE '하' END,
          GREATEST(3,v_exp_months-(tech-1)*8));
      END LOOP;
      INSERT INTO 보유기술(직원번호,기술번호,숙련도,경험개월수)
      VALUES(v_emp_id,4+MOD(i,5),
            CASE WHEN v_exp_months>=96 THEN '상'
                  WHEN v_exp_months>=36 THEN '중' ELSE '하' END,
            GREATEST(3,v_exp_months-18));
    END LOOP;

    -- 6. 프로젝트 30건. 1~3월 10개, 4~6월 10개, 7~12월 10개
    FOR i IN 1..30 LOOP
      v_project_id := 'P2026' || LPAD(TO_CHAR(i), 3, '0');
      v_slot := MOD(i - 1, 10) + 1;
      IF i <= 10 THEN
        v_start := DATE '2026-01-01' + CASE WHEN i=1 THEN 0 ELSE MOD(i*3,10) END; v_end := DATE '2026-03-31';
      ELSIF i <= 20 THEN
        v_start := DATE '2026-04-01' + CASE WHEN i=11 THEN 0 ELSE MOD(i*3,10) END; v_end := DATE '2026-06-30';
      ELSE
        v_start := DATE '2026-07-01' + CASE WHEN i=21 THEN 0 ELSE MOD(i*3,10) END; v_end := DATE '2026-12-31';
      END IF;

      v_project_name := v_project_names(i);
      INSERT INTO 프로젝트
        (프로젝트번호, 프로젝트명, 착수일자, 종료예정일자,
        최초종료예정일자, 종료일자, 중단상태, 발주처번호)
      VALUES
        (v_project_id, v_project_name, v_start, v_end,
        v_end, CASE WHEN i <= 20 THEN v_end ELSE NULL END,
        NULL, CASE WHEN v_slot <= 8 THEN v_slot ELSE NULL END);

      INSERT INTO 프로젝트요구기술
        (프로젝트번호, 기술번호, 필수여부, 최소기술등급)
      VALUES (v_project_id, 1, '필수', CASE WHEN MOD(i,3)=0 THEN '중급' ELSE '초급' END);
      INSERT INTO 프로젝트요구기술
        (프로젝트번호, 기술번호, 필수여부, 최소기술등급)
      VALUES (v_project_id, 2, '필수', CASE WHEN MOD(i,4)=0 THEN '중급' ELSE '초급' END);
      INSERT INTO 프로젝트요구기술
        (프로젝트번호, 기술번호, 필수여부, 최소기술등급)
      VALUES (v_project_id, 3, '우대', '초급');
      INSERT INTO 프로젝트요구기술
        (프로젝트번호, 기술번호, 필수여부, 최소기술등급)
      VALUES (v_project_id, 4+MOD(i,5),
              CASE WHEN MOD(i,3)=0 THEN '필수' ELSE '우대' END,
              CASE WHEN MOD(i,2)=0 THEN '고급' ELSE '중급' END);

      -- 프로젝트별 인력계획의 필요투입률은 직무와 계약 범위에 따라 달라짐.
      v_program_rate := CASE WHEN i=21 THEN 100
                            WHEN i IN (22,23) THEN 50
                            WHEN MOD(i,7)=0 THEN 20
                            WHEN MOD(i,5)=0 THEN 50
                            ELSE 100 END;
      -- 2026년 하반기 프로젝트는 일부 직무를 아직 충원하지 못한 상태.
      v_secondary1 := CASE i WHEN 21 THEN 2 WHEN 22 THEN 2 WHEN 23 THEN 2
        WHEN 24 THEN 3 WHEN 25 THEN 4 WHEN 26 THEN 2 WHEN 27 THEN 3
        WHEN 28 THEN 2 WHEN 29 THEN 4 ELSE 2 END;
      v_secondary2 := CASE i WHEN 21 THEN 7 WHEN 22 THEN 3 WHEN 23 THEN 4
        WHEN 24 THEN 7 WHEN 25 THEN 7 WHEN 26 THEN 7 WHEN 27 THEN 4
        WHEN 28 THEN 3 WHEN 29 THEN 7 ELSE 7 END;
      FOR job_num IN 1..6 LOOP
        INSERT INTO 프로젝트인력계획
          (계획번호, 프로젝트번호, 직무번호, 계획시작일,
          계획종료일, 필요인원, 필요투입률, 비고)
        VALUES
          ((i - 1) * 6 + job_num, v_project_id, job_num,
          v_start, v_end, CASE WHEN job_num = 5 THEN 2 ELSE 1 END,
          CASE WHEN job_num=1 THEN 100
                WHEN job_num=5 THEN v_program_rate
                WHEN job_num IN (2,3) THEN 50
                ELSE 20 END,
          '직무별 계획 투입률 및 가상 인력 산정');
      END LOOP;

      v_requester_id := v_ids(v_slot);
      v_handler_id := v_ids(80+v_slot);
      INSERT INTO 투입요청
        (요청번호, 프로젝트번호, 요청자직원번호, 직무번호,
        필요인원, 요청시작일, 요청종료일, 요청투입률,
        요청사유, 요청상태, 처리자직원번호, 요청일시,
        처리일시, 승인인원, 승인투입률, 처리의견)
      VALUES
        (i, v_project_id, v_requester_id, 5,
        2, v_start, v_end, v_program_rate,
        '프로젝트 개발자 2명 충원', '충원완료', v_handler_id,
        CAST(v_start AS TIMESTAMP) + INTERVAL '9' HOUR,
        CAST(v_start AS TIMESTAMP) + INTERVAL '10' HOUR,
        2, v_program_rate, '계획에 따른 승인');

      -- 6-1. 직무별 투입 190건: 프로젝트당 직무 배치와 시작/종료/투입률을 다양화.
      FOR pos IN 1..7 LOOP
        v_staff := (pos-1)*10 + v_slot;
        -- 실제 겸직: 21·22번의 PL 50%+50%, 22·23번의 개발자 50%+50%,
        --           24·25·26번의 테스터 20%+20%+50%.
        IF i=22 AND pos=2 THEN v_staff := 11; END IF;
        IF i=23 AND pos=5 THEN v_staff := 42; END IF;
        IF i IN (25,26) AND pos=7 THEN v_staff := 64; END IF;
        v_staff_id := v_ids(v_staff);
        v_assn := (i-1)*7+pos;
        v_job := CASE pos WHEN 1 THEN 1 WHEN 2 THEN 2 WHEN 3 THEN 3
                          WHEN 4 THEN 4 WHEN 5 THEN 5 WHEN 6 THEN 5 ELSE 6 END;

        IF i<=20 OR pos IN (1,5,6,v_secondary1,v_secondary2) THEN
          v_extra_req_current := NULL;
          v_assn_rate := CASE
            WHEN pos=1 THEN 100
            WHEN pos IN (5,6) THEN v_program_rate
            WHEN pos=2 AND i IN (21,22) THEN 50
            WHEN pos=7 AND i IN (24,25) THEN 20
            WHEN pos=7 AND i=26 THEN 50
            WHEN pos=2 THEN CASE MOD(i,3) WHEN 0 THEN 20 WHEN 1 THEN 50 ELSE 100 END
            WHEN pos=3 THEN CASE WHEN MOD(i,3)=0 THEN 20 ELSE 50 END
            WHEN pos=4 THEN CASE WHEN MOD(i,4)=0 THEN 50 ELSE 100 END
            ELSE CASE WHEN MOD(i,3)=0 THEN 50 ELSE 20 END END;

          v_assn_start := CASE
            WHEN pos=1 OR (i IN (21,22) AND pos=2)
              OR (i IN (22,23) AND pos=5)
              OR (i IN (24,25,26) AND pos=7)
              OR (i=21 AND pos IN (5,6)) THEN v_start
            WHEN pos=2 THEN v_start+7
            WHEN pos=3 THEN v_start+14
            WHEN pos=4 THEN v_start+21
            WHEN pos=5 THEN v_start+7
            WHEN pos=6 THEN v_start+10
            ELSE v_start+28 END;
          IF i<=20 THEN
            v_assn_end := CASE WHEN pos=1 THEN v_end
              WHEN pos=2 THEN v_end-7
              WHEN pos=3 THEN v_end-14
              WHEN pos=4 THEN v_end-10
              WHEN pos=5 THEN v_end-5
              WHEN pos=6 THEN v_end-10
              ELSE v_end END;
          ELSIF (i>=21 AND pos=1) OR
                (i=21 AND pos IN (2,5,6)) OR
                (i=22 AND pos IN (2,5)) OR
                (i=23 AND pos=5) OR
                (i IN (24,25,26) AND pos=7) THEN
            v_assn_end := NULL;
          ELSIF MOD(i+pos,4)=0 THEN
            v_assn_end := DATE '2026-10-31';
          ELSE
            v_assn_end := NULL;
          END IF;

          -- PM은 최초 배정 예외, 개발자는 요청의 프로젝트/직무/비율 조건과 일치.
          IF pos IN (2,3,4,7) THEN
            v_extra_req_seq := v_extra_req_seq+1;
            v_extra_req_current := v_extra_req_seq;
            INSERT INTO 투입요청
              (요청번호,프로젝트번호,요청자직원번호,직무번호,
              필요인원,요청시작일,요청종료일,요청투입률,
              요청사유,요청상태,처리자직원번호,요청일시,
              처리일시,승인인원,승인투입률,처리의견)
            VALUES
              (v_extra_req_current,v_project_id,v_requester_id,v_job,
              1,v_start,v_end,v_assn_rate,
              '전문 직무 투입 인력 충원','충원완료',v_handler_id,
              CAST(v_start AS TIMESTAMP)+INTERVAL '8' HOUR,
              CAST(v_start AS TIMESTAMP)+INTERVAL '9' HOUR,
              1,v_assn_rate,'가용 인력 검토 후 승인');
          END IF;
          INSERT INTO 프로젝트투입
            (투입번호,프로젝트번호,직원번호,직무번호,
            투입시작일,투입종료일,투입률,요청번호)
          VALUES
            (v_assn,v_project_id,v_staff_id,v_job,
            v_assn_start,v_assn_end,v_assn_rate,
            CASE WHEN pos=1 THEN NULL
                  WHEN pos IN (5,6) THEN i
                  ELSE v_extra_req_current END);
        END IF;
      END LOOP;
    END LOOP;

    -- 6-2. 후반기 프로젝트의 미배정 인력요청 6건 (요청/반려/충원중 각 2건).
    -- 승인 완료 요청은 모두 실제 투입과 연결되며, 미배정 요청은 수급 현황을 보여줌.
    FOR i IN 1..6 LOOP
      v_staff := 21+i; -- 프로젝트22~27
      v_project_id := 'P2026'||LPAD(TO_CHAR(v_staff),3,'0');
      v_slot := MOD(v_staff-1,10)+1;
      v_requester_id := v_ids(v_slot);
      v_handler_id := v_ids(80+v_slot);
      v_job := CASE i WHEN 1 THEN 4 WHEN 2 THEN 3 WHEN 3 THEN 2
                      WHEN 4 THEN 3 WHEN 5 THEN 4 ELSE 6 END;
      v_new_req_status := CASE MOD(i,3) WHEN 1 THEN '요청'
                                WHEN 2 THEN '반려' ELSE '충원중' END;
      INSERT INTO 투입요청
        (요청번호,프로젝트번호,요청자직원번호,직무번호,필요인원,
        요청시작일,요청종료일,요청투입률,요청사유,요청상태,
        처리자직원번호,요청일시,처리일시,승인인원,승인투입률,처리의견)
      VALUES
        (130+i,v_project_id,v_requester_id,v_job,1,
        DATE '2026-11-01',DATE '2026-12-31',50,
        CASE WHEN i IN (2,5) THEN '필요 기술등급 인력 미확보'
              ELSE '연말 프로젝트 추가 인력 요청' END,
        v_new_req_status,
        CASE WHEN v_new_req_status='요청' THEN NULL ELSE v_handler_id END,
        TIMESTAMP '2026-10-20 09:00:00'+NUMTODSINTERVAL(i,'DAY'),
        CASE WHEN v_new_req_status='요청' THEN NULL
              ELSE TIMESTAMP '2026-10-21 16:00:00'+NUMTODSINTERVAL(i,'DAY') END,
        CASE WHEN v_new_req_status='충원중' THEN 1 ELSE NULL END,
        CASE WHEN v_new_req_status='충원중' THEN 50 ELSE NULL END,
        CASE WHEN v_new_req_status='반려' THEN '적합한 숙련 인력 부족으로 재요청 필요'
              WHEN v_new_req_status='충원중' THEN '승인 완료, 배정 대기'
              ELSE NULL END);
    END LOOP;

    -- 7. 종료 프로젝트(1~20) 중 외부고객 프로젝트 16건에 고객평가 의뢰
    FOR i IN 1..20 LOOP
      v_slot := MOD(i - 1, 10) + 1;
      IF v_slot <= 8 THEN
        v_req_id := v_req_id + 1;
        v_project_id := 'P2026' || LPAD(TO_CHAR(i), 3, '0');
        v_pm_assn := (i - 1) * 7 + 1;
        IF i <= 10 THEN v_end := DATE '2026-03-31';
        ELSE v_end := DATE '2026-06-30';
        END IF;
        INSERT INTO 고객평가의뢰
          (의뢰번호, 프로젝트번호, 고객사담당자번호, "담당PM투입번호",
          평가의뢰일자, 회신일자, 결과보고일자)
        VALUES
          (v_req_id, v_project_id, v_slot, v_pm_assn,
          v_end + 1, v_end + 4, v_end + 6);
      END IF;
    END LOOP;

    -- 8. 프로젝트 평가 512건 / 항목별 결과 1024건
    v_req_id := 0;
    FOR i IN 1..20 LOOP
      v_project_id := 'P2026' || LPAD(TO_CHAR(i), 3, '0');
      v_slot := MOD(i - 1, 10) + 1;
      v_pm_assn := (i - 1) * 7 + 1;
      IF v_slot <= 8 THEN v_req_id := v_req_id + 1; END IF;

      FOR pos IN 1..7 LOOP
        v_staff := (pos - 1) * 10 + v_slot;
        v_staff_id := v_ids(v_staff);
        IF v_slot <= 8 THEN
          add_eval(v_project_id, i, v_staff_id, '고객', p_req_id => v_req_id);
        END IF;
        IF pos <> 1 THEN
          add_eval(v_project_id, i, v_staff_id, 'PM', p_evaluator => v_pm_assn);
        END IF;
        IF pos = 1 OR pos = 7 THEN
          v_peer_assn := (i - 1) * 7 + 2;
        ELSE
          v_peer_assn := (i - 1) * 7 + pos + 1;
        END IF;
        add_eval(v_project_id, i, v_staff_id, '동료', p_evaluator => v_peer_assn);
        add_eval(v_project_id, i, v_staff_id, '자기');
      END LOOP;
    END LOOP;

    -- 9-1. 적재 완료 전 검증: 업무규칙(B11, B12)과 투입요청 건수 (어긋나면 자동 ROLLBACK)
    -- B11 검증: 일반 투입이 승인 요청 없이 저장되어서는 안 됨.
    SELECT COUNT(*) INTO v_count
    FROM 프로젝트투입 a
    JOIN 직무 j ON j.직무번호 = a.직무번호
    WHERE a.요청번호 IS NULL AND j.직무명 <> 'PM';
    IF v_count <> 0 THEN
      RAISE_APPLICATION_ERROR(-20019, 'B11 일반 투입 요청번호 누락: ' || v_count);
    END IF;

    -- B12 검증: 승인요청과 실제 투입 정보 일치
    SELECT COUNT(*) INTO v_count
    FROM 프로젝트투입 a
    JOIN 투입요청 r ON r.요청번호 = a.요청번호
    WHERE a.프로젝트번호 <> r.프로젝트번호
      OR a.직무번호 <> r.직무번호
      OR a.투입률 <> r.승인투입률
      OR r.요청상태 NOT IN ('충원중', '충원완료');
    IF v_count <> 0 THEN
      RAISE_APPLICATION_ERROR(-20020, 'B12 요청/투입 정보 불일치: ' || v_count);
    END IF;

    SELECT COUNT(*) INTO v_count FROM 투입요청;
    IF v_count <> 136 OR v_extra_req_seq <> 130 THEN
      RAISE_APPLICATION_ERROR(-20021,
        '투입요청 예상 136건 불일치: ' || v_count ||
        ', 최종 추가번호=' || v_extra_req_seq);
    END IF;

    -- 9-1b. 투입률·기술등급·경력·투입기간에 대한 추가 정합성 검증.
    SELECT COUNT(*) INTO v_count FROM (
      SELECT s.직원번호,s.투입시작일
      FROM (SELECT DISTINCT 직원번호,투입시작일 FROM 프로젝트투입) s
      JOIN 프로젝트투입 b ON b.직원번호=s.직원번호
        AND b.투입시작일<=s.투입시작일
        AND NVL(b.투입종료일,DATE '9999-12-31')>=s.투입시작일
      GROUP BY s.직원번호,s.투입시작일
      HAVING SUM(b.투입률)>100
    );
    IF v_count<>0 THEN
      RAISE_APPLICATION_ERROR(-20023,'동시 투입률 100% 초과: '||v_count);
    END IF;
    SELECT COUNT(*) INTO v_count
    FROM 프로젝트투입 a JOIN 개발자 d ON d.직원번호=a.직원번호
    JOIN 직무 j ON j.직무번호=a.직무번호
    WHERE j.직무명 IN ('PM','PL') AND d.기술등급 NOT IN ('고급','특급');
    IF v_count<>0 THEN
      RAISE_APPLICATION_ERROR(-20024,'PM/PL 기술등급 하향 배치: '||v_count);
    END IF;
    SELECT COUNT(*) INTO v_count FROM 개발자 d
    WHERE d.기술등급 IN ('고급','특급')
      AND NOT EXISTS(SELECT 1 FROM 외부경력 c WHERE c.직원번호=d.직원번호);
    IF v_count<>0 THEN
      RAISE_APPLICATION_ERROR(-20025,'고급/특급의 외부경력 누락: '||v_count);
    END IF;
    SELECT COUNT(DISTINCT 투입률) INTO v_count FROM 프로젝트투입;
    IF v_count<>3 THEN
      RAISE_APPLICATION_ERROR(-20026,'투입률 20/50/100 다양성 미충족: '||v_count);
    END IF;
    SELECT COUNT(*) INTO v_count FROM 프로젝트투입 a
    JOIN 투입요청 r ON r.요청번호=a.요청번호
    WHERE a.투입시작일<r.요청시작일 OR a.투입시작일>r.요청종료일
      OR (a.투입종료일 IS NOT NULL AND a.투입종료일>r.요청종료일);
    IF v_count<>0 THEN
      RAISE_APPLICATION_ERROR(-20027,'투입기간/승인기간 불일치: '||v_count);
    END IF;

    -- 9-2. 적재 완료 전 검증: PD와 데모 수치 (어긋나면 자동 ROLLBACK)
    SELECT COUNT(*) INTO v_count FROM 직원;
    IF v_count <> 100 THEN
      RAISE_APPLICATION_ERROR(-20011, '직원 100명 불일치');
    END IF;
    SELECT COUNT(*) INTO v_count FROM 개발자;
    IF v_count <> 70 THEN
      RAISE_APPLICATION_ERROR(-20012, '개발자 70명 불일치');
    END IF;
    SELECT (SELECT COUNT(*) FROM 마케팅직원)
        + (SELECT COUNT(*) FROM 경영관리직원)
        + (SELECT COUNT(*) FROM 연구개발직원)
    INTO v_count FROM DUAL;
    IF v_count <> 30 THEN
      RAISE_APPLICATION_ERROR(-20013, '기타 직원 30명 불일치');
    END IF;
    SELECT COUNT(*) INTO v_count FROM 프로젝트;
    IF v_count <> 30 THEN
      RAISE_APPLICATION_ERROR(-20014, '프로젝트 30개 불일치');
    END IF;
    SELECT COUNT(*) INTO v_count FROM 프로젝트투입;
    IF v_count <> 190 THEN
      RAISE_APPLICATION_ERROR(-20015, '프로젝트투입 190건 불일치');
    END IF;
    SELECT COUNT(*) INTO v_count FROM 프로젝트평가;
    IF v_count <> 512 THEN
      RAISE_APPLICATION_ERROR(-20016, '프로젝트평가 512건 불일치');
    END IF;
    SELECT COUNT(*) INTO v_count FROM 평가항목결과;
    IF v_count <> 1024 THEN
      RAISE_APPLICATION_ERROR(-20017, '평가항목결과 1024건 불일치');
    END IF;

    FOR m IN 1..12 LOOP
      v_month := ADD_MONTHS(DATE '2026-01-01', m - 1);
      SELECT COUNT(*) INTO v_count
      FROM 프로젝트
      WHERE 착수일자 <= LAST_DAY(v_month)
        AND NVL(종료일자, 종료예정일자) >= v_month
        AND 중단상태 IS NULL;
      IF v_count <> 10 THEN
        RAISE_APPLICATION_ERROR(-20018,
          TO_CHAR(v_month, 'YYYY-MM') || ' 진행 프로젝트 10개 불일치');
      END IF;
    END LOOP;

    COMMIT;
    DBMS_OUTPUT.PUT_LINE('===== DML 적재 성공 / COMMIT 완료 =====');
    DBMS_OUTPUT.PUT_LINE('직원 100명 = 개발자 70명 + 기타 30명');
    DBMS_OUTPUT.PUT_LINE('프로젝트 30개 / 매월 진행 프로젝트 10개');
    DBMS_OUTPUT.PUT_LINE('투입요청 136건 (요청 2 / 반려 2 / 충원중 2 포함) / 프로젝트투입 190건 / 프로젝트평가 512건 / 평가항목결과 1024건');
    DBMS_OUTPUT.PUT_LINE('B11 일반 투입 요청 누락 0건 / B12 불일치 0건');
    DBMS_OUTPUT.PUT_LINE('가상 직원 입사연도/경력/기술등급, 투입률·기간, 요청상태, 평가의견 다양화 완료');
  EXCEPTION
    WHEN OTHERS THEN
      ROLLBACK;
      DBMS_OUTPUT.PUT_LINE('===== DML 적재 실패 / ROLLBACK 완료 =====');
      DBMS_OUTPUT.PUT_LINE(SQLERRM);
      RAISE;
  END;
  /

  -- 10. 적재 결과 검증 및 주요 데이터 분포 확인
  SELECT '직원 전체' AS 항목, COUNT(*) AS 건수 FROM 직원
  UNION ALL SELECT '개발자', COUNT(*) FROM 개발자
  UNION ALL SELECT '마케팅직원', COUNT(*) FROM 마케팅직원
  UNION ALL SELECT '경영관리직원', COUNT(*) FROM 경영관리직원
  UNION ALL SELECT '연구개발직원', COUNT(*) FROM 연구개발직원
  UNION ALL SELECT '프로젝트', COUNT(*) FROM 프로젝트
  UNION ALL SELECT '프로젝트투입', COUNT(*) FROM 프로젝트투입
  UNION ALL SELECT '투입요청', COUNT(*) FROM 투입요청
  UNION ALL SELECT '고객평가의뢰', COUNT(*) FROM 고객평가의뢰
  UNION ALL SELECT '프로젝트평가', COUNT(*) FROM 프로젝트평가
  UNION ALL SELECT '평가항목결과', COUNT(*) FROM 평가항목결과
  UNION ALL SELECT '외부경력', COUNT(*) FROM 외부경력;

  WITH 월 AS (
    SELECT ADD_MONTHS(DATE '2026-01-01', LEVEL-1) AS 기준월
    FROM DUAL CONNECT BY LEVEL <= 12
  )
  SELECT TO_CHAR(m.기준월, 'YYYY-MM') AS 기준월,
        COUNT(p.프로젝트번호) AS 진행프로젝트수
  FROM 월 m LEFT JOIN 프로젝트 p
    ON p.착수일자 <= LAST_DAY(m.기준월)
  AND NVL(p.종료일자, p.종료예정일자) >= m.기준월
  AND p.중단상태 IS NULL
  GROUP BY m.기준월
  ORDER BY m.기준월;

  SELECT 직원번호, 직원명, 직원구분
  FROM 직원
  ORDER BY 직원번호
  FETCH FIRST 20 ROWS ONLY;

  -- 11. 직원·프로젝트투입 데이터 분포 확인 (읽기 전용)
  SELECT 직원구분, 재직상태, COUNT(*) AS 직원수
  FROM 직원 GROUP BY 직원구분,재직상태 ORDER BY 직원구분,재직상태;

  SELECT SUBSTR(직원번호,2,4) AS 입사연도,COUNT(*) AS 직원수
  FROM 직원 GROUP BY SUBSTR(직원번호,2,4) ORDER BY 입사연도;

  SELECT 기술등급,COUNT(*) AS 인원 FROM 개발자 GROUP BY 기술등급 ORDER BY 기술등급;

  SELECT 투입률,COUNT(*) AS 투입건수
  FROM 프로젝트투입 GROUP BY 투입률 ORDER BY 투입률;

  SELECT 요청상태,COUNT(*) AS 요청건수
  FROM 투입요청 GROUP BY 요청상태 ORDER BY 요청상태;

  SELECT SUM(CASE WHEN a.투입시작일>p.착수일자 THEN 1 ELSE 0 END) AS 중간투입건수,
        SUM(CASE WHEN a.투입종료일<p.종료예정일자 THEN 1 ELSE 0 END) AS 중도철수건수
  FROM 프로젝트투입 a JOIN 프로젝트 p ON p.프로젝트번호=a.프로젝트번호;
