from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import AuditLog, Organization, User
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserSummary
from app.security import create_access_token, hash_password, verify_password


router = APIRouter(prefix="/auth", tags=["authentication"])
_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempts_lock = Lock()
_LIMIT_WINDOW_SECONDS = 60
_LIMIT_MAX_ATTEMPTS = 10


def _enforce_login_limit(ip: str) -> None:
    now = monotonic()
    with _attempts_lock:
        attempts = _attempts[ip]
        while attempts and now - attempts[0] > _LIMIT_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= _LIMIT_MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Too many login attempts. Try again shortly.")
        attempts.append(now)


def _auth_response(user: User) -> AuthResponse:
    return AuthResponse(
        access_token=create_access_token(user),
        expires_in=settings.jwt_ttl_minutes * 60,
        user=UserSummary.model_validate(user),
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.lower().strip()
    org = db.scalar(select(Organization).where(Organization.name == settings.default_organization))
    if org is None:
        org = Organization(name=settings.default_organization)
        db.add(org)
        db.flush()
    existing = db.scalar(select(User).where(User.organization_id == org.id, User.email == email))
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        organization_id=org.id,
        email=email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        role="broadcaster",
    )
    db.add(user)
    db.flush()
    db.add(AuditLog(actor_id=user.id, action="user.registered", target_type="user", target_id=user.id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
    db.refresh(user)
    return _auth_response(user)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    _enforce_login_limit(request.client.host if request.client else "unknown")
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    db.add(AuditLog(actor_id=user.id, action="auth.login", target_type="user", target_id=user.id))
    db.commit()
    return _auth_response(user)
