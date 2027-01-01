from __future__ import annotations

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse
from app.services.auth_service import authenticate_user, register_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return register_user(payload, db)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return authenticate_user(payload, db)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.get("/github")
def github_oauth_start():
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "configured": False,
                "execution_mode": "NOT_CONFIGURED",
                "message": (
                    "GitHub OAuth is not configured in this local environment. "
                    "Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in .env to enable live GitHub SSO, "
                    "or use email/password sign-in."
                ),
            },
        )
    state = secrets.token_urlsafe(24)
    params = urlencode(
        {
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": settings.GITHUB_REDIRECT_URI,
            "scope": "read:user user:email",
            "state": state,
        }
    )
    return RedirectResponse(url=f"https://github.com/login/oauth/authorize?{params}")


@router.get("/github/callback")
async def github_oauth_callback(
    code: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "configured": False,
                "message": "GitHub OAuth credentials are not configured. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in .env.",
            },
        )
    if not code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing GitHub authorization code.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.GITHUB_REDIRECT_URI,
            },
        )
        token_data = token_resp.json()
        gh_token = token_data.get("access_token")
        if not gh_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="GitHub token exchange failed.")

        headers = {"Authorization": f"Bearer {gh_token}", "Accept": "application/json"}
        user_resp = await client.get("https://api.github.com/user", headers=headers)
        gh_user = user_resp.json()
        email = gh_user.get("email")
        if not email:
            emails_resp = await client.get("https://api.github.com/user/emails", headers=headers)
            emails = emails_resp.json() if emails_resp.status_code == 200 else []
            primary = next((e["email"] for e in emails if e.get("primary") and e.get("verified")), None)
            email = primary or f"{gh_user.get('login', 'github-user')}@users.noreply.github.com"

    email = email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            username=gh_user.get("name") or gh_user.get("login") or "GitHub User",
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="researcher",
            institution=gh_user.get("company"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    token = create_access_token(subject=str(user.user_id), extra_claims={"email": user.email, "role": user.role})
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/auth/login?token={token}")


@router.get("/institutional")
def institutional_sso_info():
    return {
        "configured": False,
        "status": "NOT_CONFIGURED",
        "supported_protocols": ["SAML 2.0", "OIDC (eduGAIN / Shibboleth)"],
        "message": (
            "Institutional SSO is a clean integration stub in this local build. "
            "Configure your institution's SAML/OIDC identity provider or use standard email/password authentication."
        ),
    }
