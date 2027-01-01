from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse


def register_user(payload: UserRegisterRequest, db: Session) -> TokenResponse:
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        username=payload.username.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="researcher",
        institution=payload.institution.strip() if payload.institution else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=str(user.user_id), extra_claims={"email": user.email, "role": user.role})
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


def authenticate_user(payload: UserLoginRequest, db: Session) -> TokenResponse:
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(subject=str(user.user_id), extra_claims={"email": user.email, "role": user.role})
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))
