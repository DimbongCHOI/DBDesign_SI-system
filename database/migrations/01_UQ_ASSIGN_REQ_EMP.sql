-- 요청에 연결된 배정만 요청번호·직원번호의 조합을 고유하게 유지합니다.
-- 기존 중복 조회가 0건이고 대상 스키마가 승인된 경우 별도 DDL 세션에서 적용합니다.
-- Oracle DDL은 암묵적으로 커밋됩니다. 원복은 승인된 대상에서 DROP INDEX UQ_ASSIGN_REQ_EMP입니다.
CREATE UNIQUE INDEX UQ_ASSIGN_REQ_EMP
ON 프로젝트투입 (
    CASE WHEN 요청번호 IS NOT NULL THEN 요청번호 END,
    CASE WHEN 요청번호 IS NOT NULL THEN 직원번호 END
);
