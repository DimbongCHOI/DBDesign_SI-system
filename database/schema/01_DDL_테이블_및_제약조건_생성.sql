-- 데이터베이스설계 프로젝트 / Oracle Database Free 26ai (FREEPDB1) / 작업 스키마 예: DBPROJECT
-- 최신 ERD: 27 tables, 38 FK relationships
-- 이 스크립트는 빈 스키마에 1회만 실행합니다. 다시 구축하려면 스키마의 기존 객체를 모두 삭제한 뒤 실행하세요.
-- 실행 순서: 01_DDL_테이블_및_제약조건_생성.sql -> 02_DML_테스트_데이터_삽입.sql -> 03_DDL_업무규칙_구현.sql
--            -> 04_데이터_정합성_검증.sql -> 05_제약조건_테스트.sql -> 06_업무규칙_테스트.sql
-- SQL Developer에서 작업 스키마(예: DBPROJECT) 연결을 선택하고 F5로 실행하세요.
-- 시스템 계정(SYSTEM)에서 실행하지 마세요. 재실행하면 ORA-00955가 발생할 수 있습니다.
-- 이 파일은 선언적 제약조건(PK/FK/UQ/CK/DEFAULT)을 구현합니다.
-- 여러 행/테이블을 검사하는 업무규칙(투입률 합계, 서브타입 완전성 등)은 03_DDL_업무규칙_구현.sql에서 구현합니다.

SET DEFINE OFF;

CREATE TABLE 직원 (
 직원번호 VARCHAR2(8) CONSTRAINT PK_직원 PRIMARY KEY,
 직원명 VARCHAR2(50) NOT NULL,
 주민등록번호 VARCHAR2(256) NOT NULL,
 주민등록번호해시 CHAR(64) NOT NULL CONSTRAINT UQ_직원_주민등록번호해시 UNIQUE,
 최종학력 VARCHAR2(50) NOT NULL,
 이메일 VARCHAR2(100), 전화번호 VARCHAR2(20),
 입사일 DATE NOT NULL,
 재직상태 VARCHAR2(10) DEFAULT '재직' NOT NULL,
 퇴사일 DATE,
 직원구분 VARCHAR2(30) NOT NULL,
 CONSTRAINT CK_직원_번호형식 CHECK (REGEXP_LIKE(직원번호,'^E[0-9]{7}$')),
 CONSTRAINT CK_직원_입사연도 CHECK (SUBSTR(직원번호,2,4)=TO_CHAR(입사일,'YYYY')),
 CONSTRAINT CK_직원_최종학력 CHECK (최종학력 IN ('고졸','전문학사','학사','석사','박사')),
 CONSTRAINT CK_직원_재직상태 CHECK (재직상태 IN ('재직','휴직','퇴사')),
 CONSTRAINT CK_직원_직원구분 CHECK (직원구분 IN ('개발자','마케팅직원','경영관리직원','연구개발직원')),
 CONSTRAINT CK_직원_퇴사일필수 CHECK ((재직상태='퇴사' AND 퇴사일 IS NOT NULL) OR (재직상태<>'퇴사' AND 퇴사일 IS NULL)),
 CONSTRAINT CK_직원_퇴사일순서 CHECK (퇴사일 IS NULL OR 퇴사일>=입사일)
);

CREATE TABLE 기술 (
 기술번호 NUMBER(10) CONSTRAINT PK_기술 PRIMARY KEY,
 기술명 VARCHAR2(100) NOT NULL CONSTRAINT UQ_기술_기술명 UNIQUE
);
CREATE TABLE 발주처 (
 발주처번호 NUMBER(10) CONSTRAINT PK_발주처 PRIMARY KEY,
 발주처명 VARCHAR2(100) NOT NULL,
 대표연락처 VARCHAR2(20)
);
CREATE TABLE 직무 (
 직무번호 NUMBER(10) CONSTRAINT PK_직무 PRIMARY KEY,
 직무명 VARCHAR2(40) NOT NULL CONSTRAINT UQ_직무_직무명 UNIQUE
);
CREATE TABLE 평가회차 (
 회차번호 NUMBER(10) CONSTRAINT PK_평가회차 PRIMARY KEY,
 연도 NUMBER(4) NOT NULL,
 회차구분 VARCHAR2(10) NOT NULL,
 시작일 DATE NOT NULL, 종료일 DATE NOT NULL,
 확정여부 CHAR(1) DEFAULT 'N' NOT NULL,
 확정일시 TIMESTAMP,
 CONSTRAINT UQ_평가회차_연도구분 UNIQUE (연도,회차구분),
 CONSTRAINT CK_평가회차_회차구분 CHECK (회차구분 IN ('상반기','하반기')),
 CONSTRAINT CK_평가회차_기간 CHECK (종료일>=시작일),
 CONSTRAINT CK_평가회차_연도 CHECK (연도=EXTRACT(YEAR FROM 시작일)),
 CONSTRAINT CK_평가회차_확정여부 CHECK (확정여부 IN ('Y','N')),
 CONSTRAINT CK_평가회차_확정일시 CHECK ((확정여부='Y' AND 확정일시 IS NOT NULL) OR (확정여부='N' AND 확정일시 IS NULL))
);
CREATE TABLE 평가항목 (
 평가항목번호 NUMBER(10) CONSTRAINT PK_평가항목 PRIMARY KEY,
 평가항목명 VARCHAR2(50) NOT NULL CONSTRAINT UQ_평가항목_평가항목명 UNIQUE
);

-- 직원 서브타입: 식별 관계(PK와 FK 공유)
CREATE TABLE 개발자 (
 직원번호 VARCHAR2(8) CONSTRAINT PK_개발자 PRIMARY KEY,
 기술등급 VARCHAR2(10) NOT NULL,
 CONSTRAINT FK_개발자_직원 FOREIGN KEY (직원번호) REFERENCES 직원(직원번호),
 CONSTRAINT CK_개발자_기술등급 CHECK (기술등급 IN ('초급','중급','고급','특급'))
);
CREATE TABLE 마케팅직원 (
 직원번호 VARCHAR2(8) CONSTRAINT PK_마케팅직원 PRIMARY KEY,
 담당영역 VARCHAR2(100) NOT NULL,
 CONSTRAINT FK_마케팅직원_직원 FOREIGN KEY (직원번호) REFERENCES 직원(직원번호)
);
CREATE TABLE 경영관리직원 (
 직원번호 VARCHAR2(8) CONSTRAINT PK_경영관리직원 PRIMARY KEY,
 직책 VARCHAR2(100) NOT NULL,
 CONSTRAINT FK_경영관리직원_직원 FOREIGN KEY (직원번호) REFERENCES 직원(직원번호)
);
CREATE TABLE 연구개발직원 (
 직원번호 VARCHAR2(8) CONSTRAINT PK_연구개발직원 PRIMARY KEY,
 연구분야 VARCHAR2(100) NOT NULL,
 CONSTRAINT FK_연구개발직원_직원 FOREIGN KEY (직원번호) REFERENCES 직원(직원번호)
);
CREATE TABLE 계정 (
 직원번호 VARCHAR2(8) CONSTRAINT PK_계정 PRIMARY KEY,
 "로그인ID" VARCHAR2(50) NOT NULL CONSTRAINT UQ_계정_로그인ID UNIQUE,
 비밀번호해시 VARCHAR2(255) NOT NULL,
 시스템권한 VARCHAR2(10) DEFAULT 'EMPLOYEE' NOT NULL,
 로그인실패횟수 NUMBER(2) DEFAULT 0 NOT NULL,
 최종로그인일시 TIMESTAMP,
 CONSTRAINT FK_계정_직원 FOREIGN KEY (직원번호) REFERENCES 직원(직원번호),
 CONSTRAINT CK_계정_시스템권한 CHECK (시스템권한 IN ('ADMIN','EMPLOYEE')),
 CONSTRAINT CK_계정_로그인실패횟수 CHECK (로그인실패횟수>=0)
);
CREATE TABLE 보유기술 (
 직원번호 VARCHAR2(8) NOT NULL, 기술번호 NUMBER(10) NOT NULL,
 숙련도 VARCHAR2(10) DEFAULT '중' NOT NULL,
 경험개월수 NUMBER(4) DEFAULT 0 NOT NULL,
 CONSTRAINT PK_보유기술 PRIMARY KEY (직원번호,기술번호),
 CONSTRAINT FK_보유기술_개발자 FOREIGN KEY (직원번호) REFERENCES 개발자(직원번호),
 CONSTRAINT FK_보유기술_기술 FOREIGN KEY (기술번호) REFERENCES 기술(기술번호),
 CONSTRAINT CK_보유기술_숙련도 CHECK (숙련도 IN ('상','중','하')),
 CONSTRAINT CK_보유기술_경험개월수 CHECK (경험개월수>=0)
);
CREATE TABLE 외부경력 (
 경력번호 NUMBER(12) CONSTRAINT PK_외부경력 PRIMARY KEY,
 직원번호 VARCHAR2(8) NOT NULL,
 회사명 VARCHAR2(100) NOT NULL, 담당직무 VARCHAR2(100),
 근무시작일 DATE NOT NULL, 근무종료일 DATE NOT NULL, 담당업무 VARCHAR2(1000),
 CONSTRAINT FK_외부경력_개발자 FOREIGN KEY (직원번호) REFERENCES 개발자(직원번호),
 CONSTRAINT CK_외부경력_기간 CHECK (근무종료일>=근무시작일)
);
CREATE TABLE 고객사담당자 (
 고객사담당자번호 NUMBER(10) CONSTRAINT PK_고객사담당자 PRIMARY KEY,
 발주처번호 NUMBER(10) NOT NULL,
 담당자명 VARCHAR2(50) NOT NULL,
 전화번호 VARCHAR2(20), 이메일 VARCHAR2(100),
 CONSTRAINT FK_고객사담당자_발주처 FOREIGN KEY (발주처번호) REFERENCES 발주처(발주처번호),
 CONSTRAINT CK_고객사담당자_연락수단 CHECK (전화번호 IS NOT NULL OR 이메일 IS NOT NULL)
);
CREATE TABLE 프로젝트 (
 프로젝트번호 VARCHAR2(8) CONSTRAINT PK_프로젝트 PRIMARY KEY,
 프로젝트명 VARCHAR2(200) NOT NULL,
 착수일자 DATE NOT NULL, 종료예정일자 DATE NOT NULL, 최초종료예정일자 DATE NOT NULL,
 종료일자 DATE, 중단상태 VARCHAR2(10), 발주처번호 NUMBER(10),
 CONSTRAINT FK_프로젝트_발주처 FOREIGN KEY (발주처번호) REFERENCES 발주처(발주처번호),
 CONSTRAINT UQ_프로젝트_계약 UNIQUE (발주처번호,프로젝트명,착수일자),
 CONSTRAINT CK_프로젝트_번호형식 CHECK (REGEXP_LIKE(프로젝트번호,'^P[0-9]{7}$')),
 CONSTRAINT CK_프로젝트_종료예정일자 CHECK (종료예정일자>=착수일자),
 CONSTRAINT CK_프로젝트_최초종료예정일자 CHECK (최초종료예정일자>=착수일자),
 CONSTRAINT CK_프로젝트_종료일자 CHECK (종료일자 IS NULL OR 종료일자>=착수일자 OR 중단상태='취소'),
 CONSTRAINT CK_프로젝트_중단상태 CHECK (중단상태 IN ('보류','취소')),
 CONSTRAINT CK_프로젝트_취소종료 CHECK (중단상태 IS NULL OR 중단상태<>'취소' OR 종료일자 IS NOT NULL)
);
CREATE TABLE 프로젝트요구기술 (
 프로젝트번호 VARCHAR2(8) NOT NULL, 기술번호 NUMBER(10) NOT NULL,
 필수여부 VARCHAR2(10) DEFAULT '필수' NOT NULL,
 최소기술등급 VARCHAR2(10) NOT NULL,
 CONSTRAINT PK_프로젝트요구기술 PRIMARY KEY (프로젝트번호,기술번호),
 CONSTRAINT FK_요구기술_프로젝트 FOREIGN KEY (프로젝트번호) REFERENCES 프로젝트(프로젝트번호),
 CONSTRAINT FK_요구기술_기술 FOREIGN KEY (기술번호) REFERENCES 기술(기술번호),
 CONSTRAINT CK_요구기술_필수여부 CHECK (필수여부 IN ('필수','우대')),
 CONSTRAINT CK_요구기술_최소등급 CHECK (최소기술등급 IN ('초급','중급','고급','특급'))
);
CREATE TABLE 프로젝트인력계획 (
 계획번호 NUMBER(12) CONSTRAINT PK_프로젝트인력계획 PRIMARY KEY,
 프로젝트번호 VARCHAR2(8) NOT NULL, 직무번호 NUMBER(10) NOT NULL,
 계획시작일 DATE NOT NULL, 계획종료일 DATE NOT NULL,
 필요인원 NUMBER(4) NOT NULL, 필요투입률 NUMBER(3) DEFAULT 100 NOT NULL,
 비고 VARCHAR2(300),
 CONSTRAINT FK_인력계획_프로젝트 FOREIGN KEY (프로젝트번호) REFERENCES 프로젝트(프로젝트번호),
 CONSTRAINT FK_인력계획_직무 FOREIGN KEY (직무번호) REFERENCES 직무(직무번호),
 CONSTRAINT UQ_인력계획_중복 UNIQUE (프로젝트번호,직무번호,계획시작일),
 CONSTRAINT CK_인력계획_기간 CHECK (계획종료일>=계획시작일),
 CONSTRAINT CK_인력계획_필요인원 CHECK (필요인원>=1),
 CONSTRAINT CK_인력계획_필요투입률 CHECK (필요투입률 IN (100,50,20))
);
CREATE TABLE 투입요청 (
 요청번호 NUMBER(12) CONSTRAINT PK_투입요청 PRIMARY KEY,
 프로젝트번호 VARCHAR2(8) NOT NULL, 요청자직원번호 VARCHAR2(8) NOT NULL,
 직무번호 NUMBER(10) NOT NULL, 필요인원 NUMBER(4) NOT NULL,
 요청시작일 DATE NOT NULL, 요청종료일 DATE NOT NULL,
 요청투입률 NUMBER(3) NOT NULL, 요청사유 VARCHAR2(500),
 요청상태 VARCHAR2(20) DEFAULT '요청' NOT NULL,
 처리자직원번호 VARCHAR2(8),
 요청일시 TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
 처리일시 TIMESTAMP, 승인인원 NUMBER(4), 승인투입률 NUMBER(3), 처리의견 VARCHAR2(500),
 CONSTRAINT FK_투입요청_프로젝트 FOREIGN KEY (프로젝트번호) REFERENCES 프로젝트(프로젝트번호),
 CONSTRAINT FK_투입요청_요청자 FOREIGN KEY (요청자직원번호) REFERENCES 개발자(직원번호),
 CONSTRAINT FK_투입요청_직무 FOREIGN KEY (직무번호) REFERENCES 직무(직무번호),
 CONSTRAINT FK_투입요청_처리자 FOREIGN KEY (처리자직원번호) REFERENCES 경영관리직원(직원번호),
 CONSTRAINT CK_투입요청_필요인원 CHECK (필요인원>=1),
 CONSTRAINT CK_투입요청_기간 CHECK (요청종료일>=요청시작일),
 CONSTRAINT CK_투입요청_요청투입률 CHECK (요청투입률 IN (100,50,20)),
 CONSTRAINT CK_투입요청_요청상태 CHECK (요청상태 IN ('요청','충원중','충원완료','반려')),
 CONSTRAINT CK_투입요청_처리정보 CHECK ((요청상태='요청' AND 처리자직원번호 IS NULL AND 처리일시 IS NULL) OR (요청상태<>'요청' AND 처리자직원번호 IS NOT NULL AND 처리일시 IS NOT NULL)),
 CONSTRAINT CK_투입요청_승인값 CHECK ((요청상태 IN ('요청','반려') AND 승인인원 IS NULL AND 승인투입률 IS NULL) OR (요청상태 IN ('충원중','충원완료') AND 승인인원 IS NOT NULL AND 승인투입률 IS NOT NULL)),
 CONSTRAINT CK_투입요청_승인인원 CHECK (승인인원 IS NULL OR 승인인원 BETWEEN 1 AND 필요인원),
 CONSTRAINT CK_투입요청_승인투입률 CHECK (승인투입률 IS NULL OR (승인투입률 IN (100,50,20) AND 승인투입률<=요청투입률)),
 CONSTRAINT CK_투입요청_처리의견 CHECK (NOT (요청상태='반려' OR 승인인원<필요인원 OR 승인투입률<요청투입률) OR 처리의견 IS NOT NULL),
 CONSTRAINT CK_투입요청_처리일시 CHECK (처리일시 IS NULL OR 처리일시>=요청일시)
);
CREATE TABLE 프로젝트투입 (
 투입번호 NUMBER(12) CONSTRAINT PK_프로젝트투입 PRIMARY KEY,
 프로젝트번호 VARCHAR2(8) NOT NULL, 직원번호 VARCHAR2(8) NOT NULL,
 직무번호 NUMBER(10) NOT NULL, 투입시작일 DATE NOT NULL, 투입종료일 DATE,
 투입률 NUMBER(3) DEFAULT 100 NOT NULL, 요청번호 NUMBER(12),
 CONSTRAINT FK_투입_프로젝트 FOREIGN KEY (프로젝트번호) REFERENCES 프로젝트(프로젝트번호),
 CONSTRAINT FK_투입_개발자 FOREIGN KEY (직원번호) REFERENCES 개발자(직원번호),
 CONSTRAINT FK_투입_직무 FOREIGN KEY (직무번호) REFERENCES 직무(직무번호),
 CONSTRAINT FK_투입_투입요청 FOREIGN KEY (요청번호) REFERENCES 투입요청(요청번호),
 CONSTRAINT CK_투입_기간 CHECK (투입종료일 IS NULL OR 투입종료일>=투입시작일),
 CONSTRAINT CK_투입_투입률 CHECK (투입률 IN (100,50,20))
);

-- 요청에 연결된 배정에만 요청번호와 직원번호의 고유성을 적용한다.
CREATE UNIQUE INDEX UQ_ASSIGN_REQ_EMP
ON 프로젝트투입 (
    CASE WHEN 요청번호 IS NOT NULL THEN 요청번호 END,
    CASE WHEN 요청번호 IS NOT NULL THEN 직원번호 END
);

CREATE TABLE 고객평가의뢰 (
 의뢰번호 NUMBER(12) CONSTRAINT PK_고객평가의뢰 PRIMARY KEY,
 프로젝트번호 VARCHAR2(8) NOT NULL,
 고객사담당자번호 NUMBER(10) NOT NULL,
 "담당PM투입번호" NUMBER(12) NOT NULL,
 평가의뢰일자 DATE NOT NULL, 회신일자 DATE, 결과보고일자 DATE,
 CONSTRAINT FK_의뢰_프로젝트 FOREIGN KEY (프로젝트번호) REFERENCES 프로젝트(프로젝트번호),
 CONSTRAINT FK_의뢰_고객사담당자 FOREIGN KEY (고객사담당자번호) REFERENCES 고객사담당자(고객사담당자번호),
 CONSTRAINT FK_의뢰_담당PM FOREIGN KEY ("담당PM투입번호") REFERENCES 프로젝트투입(투입번호),
 CONSTRAINT UQ_의뢰_프로젝트담당자 UNIQUE (프로젝트번호,고객사담당자번호),
 CONSTRAINT CK_의뢰_회신일자 CHECK (회신일자 IS NULL OR 회신일자>=평가의뢰일자),
 CONSTRAINT CK_의뢰_보고일자 CHECK (결과보고일자 IS NULL OR (회신일자 IS NOT NULL AND 결과보고일자>=회신일자))
);
CREATE TABLE 평가유형가중치 (
 회차번호 NUMBER(10) NOT NULL, 평가유형 VARCHAR2(10) NOT NULL, 가중치 NUMBER(3) NOT NULL,
 CONSTRAINT PK_평가유형가중치 PRIMARY KEY (회차번호,평가유형),
 CONSTRAINT FK_가중치_평가회차 FOREIGN KEY (회차번호) REFERENCES 평가회차(회차번호),
 CONSTRAINT CK_가중치_평가유형 CHECK (평가유형 IN ('고객','PM','동료','자기')),
 CONSTRAINT CK_가중치_범위 CHECK (가중치 BETWEEN 0 AND 100)
);
CREATE TABLE 프로젝트평가 (
 평가번호 NUMBER(12) CONSTRAINT PK_프로젝트평가 PRIMARY KEY,
 프로젝트번호 VARCHAR2(8) NOT NULL,
 피평가자직원번호 VARCHAR2(8) NOT NULL,
 평가유형 VARCHAR2(10) NOT NULL, 평가일자 DATE NOT NULL, 회차번호 NUMBER(10) NOT NULL,
 CONSTRAINT FK_평가_프로젝트 FOREIGN KEY (프로젝트번호) REFERENCES 프로젝트(프로젝트번호),
 CONSTRAINT FK_평가_개발자 FOREIGN KEY (피평가자직원번호) REFERENCES 개발자(직원번호),
 CONSTRAINT FK_평가_평가회차 FOREIGN KEY (회차번호) REFERENCES 평가회차(회차번호),
 CONSTRAINT CK_평가_평가유형 CHECK (평가유형 IN ('고객','PM','동료','자기'))
);
CREATE TABLE 고객평가 (
 평가번호 NUMBER(12) CONSTRAINT PK_고객평가 PRIMARY KEY,
 의뢰번호 NUMBER(12) NOT NULL,
 CONSTRAINT FK_고객평가_프로젝트평가 FOREIGN KEY (평가번호) REFERENCES 프로젝트평가(평가번호),
 CONSTRAINT FK_고객평가_의뢰 FOREIGN KEY (의뢰번호) REFERENCES 고객평가의뢰(의뢰번호)
);
CREATE TABLE PM평가 (
 평가번호 NUMBER(12) CONSTRAINT PK_PM평가 PRIMARY KEY,
 평가자투입번호 NUMBER(12) NOT NULL,
 CONSTRAINT FK_PM평가_프로젝트평가 FOREIGN KEY (평가번호) REFERENCES 프로젝트평가(평가번호),
 CONSTRAINT FK_PM평가_투입 FOREIGN KEY (평가자투입번호) REFERENCES 프로젝트투입(투입번호)
);
CREATE TABLE 동료평가 (
 평가번호 NUMBER(12) CONSTRAINT PK_동료평가 PRIMARY KEY,
 평가자투입번호 NUMBER(12) NOT NULL,
 CONSTRAINT FK_동료평가_프로젝트평가 FOREIGN KEY (평가번호) REFERENCES 프로젝트평가(평가번호),
 CONSTRAINT FK_동료평가_투입 FOREIGN KEY (평가자투입번호) REFERENCES 프로젝트투입(투입번호)
);
CREATE TABLE 자기평가 (
 평가번호 NUMBER(12) CONSTRAINT PK_자기평가 PRIMARY KEY,
 CONSTRAINT FK_자기평가_프로젝트평가 FOREIGN KEY (평가번호) REFERENCES 프로젝트평가(평가번호)
);
CREATE TABLE 평가항목결과 (
 평가번호 NUMBER(12) NOT NULL, 평가항목번호 NUMBER(10) NOT NULL,
 평점 NUMBER(1) NOT NULL, 평가내용 VARCHAR2(1000),
 CONSTRAINT PK_평가항목결과 PRIMARY KEY (평가번호,평가항목번호),
 CONSTRAINT FK_결과_프로젝트평가 FOREIGN KEY (평가번호) REFERENCES 프로젝트평가(평가번호),
 CONSTRAINT FK_결과_평가항목 FOREIGN KEY (평가항목번호) REFERENCES 평가항목(평가항목번호),
 CONSTRAINT CK_결과_평점 CHECK (평점 BETWEEN 1 AND 5),
 CONSTRAINT CK_결과_평가내용 CHECK (평점 BETWEEN 2 AND 4 OR 평가내용 IS NOT NULL)
);

-- 직원번호 자동 채번: 02 적재 전부터 적용. 입사연도 + 전역 3자리 순번.
-- 테스트 데이터는 1..100번 순서로 생성되어 기존 참조 번호와 일치한다.
CREATE SEQUENCE DBP_EMP_NO_SEQ START WITH 1 INCREMENT BY 1 MAXVALUE 999 NOCYCLE NOCACHE;

-- 초기 적재 전용 트리거. 03에서 동일 이름의 업무규칙 복합 트리거로 교체.
CREATE OR REPLACE TRIGGER DBP_TR_EMP
BEFORE INSERT ON 직원 FOR EACH ROW
BEGIN
  IF :NEW.직원번호 IS NULL THEN
    :NEW.직원번호 := 'E'||TO_CHAR(:NEW.입사일,'YYYY')||LPAD(DBP_EMP_NO_SEQ.NEXTVAL,3,'0');
  END IF;
END DBP_TR_EMP;
/
SHOW ERRORS TRIGGER DBP_TR_EMP;

-- DDL 실행 검증: 테이블 27개 / 외래키 38개 예상
SELECT COUNT(*) AS TABLE_COUNT FROM USER_TABLES;
SELECT CONSTRAINT_TYPE, COUNT(*) AS CONSTRAINT_COUNT
FROM USER_CONSTRAINTS WHERE TABLE_NAME IN (SELECT TABLE_NAME FROM USER_TABLES)
GROUP BY CONSTRAINT_TYPE ORDER BY CONSTRAINT_TYPE;
SELECT TABLE_NAME FROM USER_TABLES ORDER BY TABLE_NAME;
