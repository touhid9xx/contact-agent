"""Auth routes: POST /api/v1/auth/{register,login,refresh,logout}, GET /me.

Rate limiting: ONE module-level slowapi limiter (attached to app.state in the
app factory). The login limit string is read from RATE_LIMIT_LOGIN at import
time (declared in core/config.Settings; decoupled here because slowapi binds
limits at decoration time — recorded in agent.md §8). Tests reset the limiter
via `limiter.reset()` in fixtures so counters never leak between cases.
"""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.application.use_cases.login_user import LoginUser
from backend.application.use_cases.logout_user import LogoutUser
from backend.application.use_cases.refresh_token import RefreshToken
from backend.application.use_cases.register_user import RegisterUser
from backend.domain.entities import User
from backend.interfaces.deps import (
    get_current_user,
    get_login_user,
    get_logout_user,
    get_refresh_token_use_case,
    get_register_user,
    require_admin,
)
from backend.interfaces.schemas.auth import (
    AdminCheckResponse,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])

limiter = Limiter(key_func=get_remote_address)
_LOGIN_LIMIT = os.environ.get("RATE_LIMIT_LOGIN", "5/minute")


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    payload: RegisterRequest,
    register_user: Annotated[RegisterUser, Depends(get_register_user)],
) -> User:
    return await register_user.execute(
        tenant_ref=payload.tenant_id, email=payload.email, password=payload.password
    )


@router.post("/login", response_model=TokenPairResponse)
@limiter.limit(_LOGIN_LIMIT)
async def login(
    request: Request,
    payload: LoginRequest,
    login_user: Annotated[LoginUser, Depends(get_login_user)],
) -> TokenPairResponse:
    pair = await login_user.execute(
        tenant_ref=payload.tenant_id, email=payload.email, password=payload.password
    )
    return TokenPairResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
    )


@router.post("/refresh", response_model=TokenPairResponse)
async def refresh(
    payload: RefreshRequest,
    refresh_token: Annotated[RefreshToken, Depends(get_refresh_token_use_case)],
) -> TokenPairResponse:
    pair = await refresh_token.execute(refresh_token=payload.refresh_token)
    return TokenPairResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    payload: LogoutRequest,
    logout_user: Annotated[LogoutUser, Depends(get_logout_user)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> LogoutResponse:
    await logout_user.execute(refresh_token=payload.refresh_token)
    return LogoutResponse()


@router.get("/me", response_model=UserResponse)
async def me(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    return current_user


@router.get("/admin-check", response_model=AdminCheckResponse)
async def admin_check(
    current_user: Annotated[User, Depends(require_admin)],
) -> AdminCheckResponse:
    return AdminCheckResponse(role=current_user.role.value)
