import os

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_live_audio.db"
os.environ["JWT_SECRET"] = "test-secret-not-for-production-use-123456789"
os.environ["LIVEKIT_API_KEY"] = "test-local-key"
os.environ["LIVEKIT_API_SECRET"] = "test-local-secret-with-sufficient-length"
os.environ["LIVEKIT_URL"] = "ws://127.0.0.1:7880"
os.environ["LIVEKIT_API_URL"] = "http://127.0.0.1:7880"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.db import Base, SessionLocal, engine, get_db
from app.main import app
from app.models import AdminAssignment, AuditLog, BroadcastSession, ListeningSession, Organization, User


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for model in (AuditLog, ListeningSession, BroadcastSession, AdminAssignment, User, Organization):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client():
    def override_get_db():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def identity_factory():
    from app.security import hash_password

    def create(email: str, role: str, name: str | None = None) -> User:
        with SessionLocal() as db:
            org = db.query(Organization).filter_by(name="Live Audio").one_or_none()
            if org is None:
                org = Organization(name="Live Audio")
                db.add(org)
                db.flush()
            user = User(
                organization_id=org.id,
                email=email,
                display_name=name or email.split("@")[0],
                password_hash=hash_password("safe-test-password-123"),
                role=role,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user

    return create
