from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.db_models import UserRecord
from app.schemas.api import LoginRequest, TokenResponse, UserResponse

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    database: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    user = database.get(UserRecord, body.email)

    if user is None or not verify_password(
        body.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expires_in = request.app.state.token_expiry_seconds

    token = create_access_token(
        subject=user.email,
        secret=request.app.state.token_secret,
        expires_seconds=expires_in,
    )

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
    )


@router.get("/me", response_model=UserResponse)
def current_user(
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> UserResponse:
    return UserResponse(email=user.email)
