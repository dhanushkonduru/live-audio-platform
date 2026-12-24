import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import timedelta

import jwt
from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api import auth, broadcast, sessions, users
from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.models import AuditLog, BroadcastSession, ListeningSession, User, utc_now
from app.presence import presence_hub
from app.schemas import HealthResponse
from app.security import get_current_user


logger = logging.getLogger("live_audio")


def _expire_stale_broadcasts() -> list[str]:
    now = utc_now()
    stale_before = now - timedelta(seconds=45)
    with SessionLocal() as db:
        rows = db.scalars(
            select(BroadcastSession).where(
                BroadcastSession.state == "active",
                BroadcastSession.last_seen_at < stale_before,
            )
        ).all()
        expired_ids: list[str] = []
        for session in rows:
            session.state = "disconnected"
            session.ended_at = now
            expired_ids.append(session.broadcaster_id)
            db.query(ListeningSession).filter(
                ListeningSession.broadcast_session_id == session.id,
                ListeningSession.ended_at.is_(None),
            ).update({ListeningSession.ended_at: now}, synchronize_session=False)
            db.add(
                AuditLog(
                    actor_id=session.broadcaster_id,
                    action="broadcast.disconnected",
                    target_type="broadcast",
                    target_id=session.id,
                )
            )
        if rows:
            db.commit()
        return expired_ids


async def _presence_sweeper() -> None:
    while True:
        try:
            expired = await asyncio.to_thread(_expire_stale_broadcasts)
            for user_id in expired:
                await presence_hub.publish({"type": "presence_changed", "user_id": user_id, "status": "offline"})
        except Exception:
            logger.exception("Presence cleanup failed")
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    sweeper = None
    if settings.app_env != "test":
        sweeper = asyncio.create_task(_presence_sweeper())
    yield
    if sweeper:
        sweeper.cancel()
        try:
            await sweeper
        except asyncio.CancelledError:
            pass
    engine.dispose()


app = FastAPI(
    title="Live Audio Platform API",
    version="0.1.0",
    description="Role-based authorization and LiveKit tokens for selective live audio.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(broadcast.router)
app.include_router(sessions.router)


@app.get("/healthz", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/readyz", response_model=HealthResponse)
def readiness() -> HealthResponse:
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")
    return HealthResponse(status="ok")


@app.websocket("/ws/presence")
async def presence_socket(websocket: WebSocket):
    authorization = websocket.headers.get("authorization", "")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        await websocket.close(code=1008, reason="Authentication required")
        return
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], issuer="live-audio-platform")
        user_id = claims.get("sub")
    except jwt.PyJWTError:
        await websocket.close(code=1008, reason="Invalid token")
        return
    with SessionLocal() as db:
        user = db.get(User, user_id) if user_id else None
        is_admin = bool(user and user.is_active and user.role == "admin")
    if not is_admin:
        await websocket.close(code=1008, reason="Administrator access required")
        return

    await presence_hub.connect(websocket)
    try:
        await websocket.send_json({"type": "ready"})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        presence_hub.disconnect(websocket)
