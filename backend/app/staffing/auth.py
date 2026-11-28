import os
import re
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .schemas import Actor

bearer = HTTPBearer(auto_error=False)
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,256}")
EMPLOYEE_PATTERN = re.compile(r"E[0-9]{7}")


def authenticate(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Actor:
    unauthorized = HTTPException(
        401, "유효한 시연 토큰으로 로그인해 주세요.", headers={"WWW-Authenticate": "Bearer"}
    )
    token = credentials.credentials if credentials else ""
    if not TOKEN_PATTERN.fullmatch(token):
        raise unauthorized

    pm_id = os.getenv("DEMO_PM_EMPLOYEE_ID", "")
    manager_id = os.getenv("DEMO_MANAGER_EMPLOYEE_ID", "")
    pm_token = os.getenv("DEMO_PM_TOKEN", "")
    manager_token = os.getenv("DEMO_MANAGER_TOKEN", "")
    if not (
        EMPLOYEE_PATTERN.fullmatch(pm_id)
        and EMPLOYEE_PATTERN.fullmatch(manager_id)
        and pm_id != manager_id
        and TOKEN_PATTERN.fullmatch(pm_token)
        and TOKEN_PATTERN.fullmatch(manager_token)
        and pm_token != manager_token
    ):
        raise HTTPException(503, "시연 인증 계정 설정을 확인해 주세요.")

    pm_match = secrets.compare_digest(token, pm_token)
    manager_match = secrets.compare_digest(token, manager_token)
    if pm_match:
        return Actor(employee_id=pm_id, role="pm")
    if manager_match:
        return Actor(employee_id=manager_id, role="manager")
    raise unauthorized
