from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.livekit_service import TOKEN_TTL, create_participant_token, delete_room
from app.models import AdminAssignment, AuditLog, BroadcastSession, ListeningSession, User, utc_now
from app.presence import presence_hub
from app.schemas import BroadcastStartResponse, LiveKitSessionResponse
from app.security import require_role


router = APIRouter(tags=["broadcast and listening"])


@router.post("/broadcast/start", response_model=BroadcastStartResponse)
async def start_broadcast(
    db: Session = Depends(get_db),
    broadcaster: User = Depends(require_role("broadcaster")),
) -> BroadcastStartResponse:
    active = db.scalar(
        select(BroadcastSession).where(
            BroadcastSession.broadcaster_id == broadcaster.id,
            BroadcastSession.state == "active",
        )
    )
    now = utc_now()
    if active:
        seen_at = active.last_seen_at
        if seen_at.tzinfo is None:
            seen_at = seen_at.replace(tzinfo=timezone.utc)
        if now - seen_at < timedelta(seconds=45):
            raise HTTPException(status_code=409, detail="Broadcast is already active")
        active.state = "disconnected"
        active.ended_at = now

    session_id = str(uuid4())
    room_name = f"broadcaster-{broadcaster.id.replace('-', '')[:12]}-{session_id.replace('-', '')[:12]}"
    assignment_rows = db.scalars(
        select(User.id)
        .join(AdminAssignment, AdminAssignment.admin_id == User.id)
        .where(AdminAssignment.broadcaster_id == broadcaster.id, User.is_active.is_(True))
    ).all()
    try:
        token = create_participant_token(
            identity=broadcaster.id,
            name=broadcaster.display_name,
            room_name=room_name,
            role="broadcaster",
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="LiveKit is not configured") from exc

    db.add(
        BroadcastSession(
            id=session_id,
            broadcaster_id=broadcaster.id,
            room_name=room_name,
            state="active",
            started_at=now,
            last_seen_at=now,
        )
    )
    db.add(AuditLog(actor_id=broadcaster.id, action="broadcast.started", target_type="broadcast", target_id=session_id))
    db.commit()
    await presence_hub.publish({"type": "presence_changed", "user_id": broadcaster.id, "status": "broadcasting"})
    return BroadcastStartResponse(
        session_id=session_id,
        room_name=room_name,
        livekit_url=settings.livekit_url,
        token=token,
        expires_in=int(TOKEN_TTL.total_seconds()),
        authorized_listener_identities=assignment_rows,
    )


@router.post("/broadcast/heartbeat", status_code=204)
def broadcast_heartbeat(
    db: Session = Depends(get_db),
    broadcaster: User = Depends(require_role("broadcaster")),
) -> None:
    session = db.scalar(
        select(BroadcastSession)
        .where(BroadcastSession.broadcaster_id == broadcaster.id, BroadcastSession.state == "active")
        .order_by(BroadcastSession.started_at.desc())
    )
    if session is None:
        raise HTTPException(status_code=409, detail="No active broadcast")
    session.last_seen_at = utc_now()
    db.commit()


@router.post("/broadcast/stop", status_code=204)
async def stop_broadcast(
    db: Session = Depends(get_db),
    broadcaster: User = Depends(require_role("broadcaster")),
) -> None:
    session = db.scalar(
        select(BroadcastSession)
        .where(BroadcastSession.broadcaster_id == broadcaster.id, BroadcastSession.state == "active")
        .order_by(BroadcastSession.started_at.desc())
    )
    if session is None:
        return
    session.state = "stopped"
    session.ended_at = utc_now()
    db.query(ListeningSession).filter(
        ListeningSession.broadcast_session_id == session.id,
        ListeningSession.ended_at.is_(None),
    ).update({ListeningSession.ended_at: session.ended_at}, synchronize_session=False)
    db.add(AuditLog(actor_id=broadcaster.id, action="broadcast.stopped", target_type="broadcast", target_id=session.id))
    db.commit()
    try:
        await delete_room(session.room_name)
    except Exception as exc:
        # The DB session is closed even if LiveKit already removed the room.
        raise HTTPException(status_code=502, detail="Broadcast was stopped, but LiveKit room cleanup failed") from exc
    await presence_hub.publish({"type": "presence_changed", "user_id": broadcaster.id, "status": "offline"})


@router.post("/listen/stop", status_code=204)
def stop_listening(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> None:
    now = utc_now()
    db.query(ListeningSession).filter(
        ListeningSession.admin_id == admin.id,
        ListeningSession.ended_at.is_(None),
    ).update({ListeningSession.ended_at: now}, synchronize_session=False)
    db.add(AuditLog(actor_id=admin.id, action="listen.stopped", target_type="user", target_id=admin.id))
    db.commit()


@router.post("/listen/{broadcaster_id}", response_model=LiveKitSessionResponse)
def start_listening(
    broadcaster_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> LiveKitSessionResponse:
    assigned = db.scalar(
        select(AdminAssignment.id).where(
            AdminAssignment.admin_id == admin.id,
            AdminAssignment.broadcaster_id == broadcaster_id,
            AdminAssignment.organization_id == admin.organization_id,
        )
    )
    if not assigned:
        raise HTTPException(status_code=403, detail="You are not authorized to listen to this broadcaster")
    active = db.scalar(
        select(BroadcastSession)
        .where(BroadcastSession.broadcaster_id == broadcaster_id, BroadcastSession.state == "active")
        .order_by(BroadcastSession.started_at.desc())
    )
    if active is None:
        raise HTTPException(status_code=409, detail="This broadcaster is not broadcasting")
    seen_at = active.last_seen_at
    if seen_at.tzinfo is None:
        seen_at = seen_at.replace(tzinfo=timezone.utc)
    if utc_now() - seen_at >= timedelta(seconds=45):
        raise HTTPException(status_code=409, detail="This broadcaster is offline")

    previous = db.scalars(select(ListeningSession).where(ListeningSession.admin_id == admin.id, ListeningSession.ended_at.is_(None))).all()
    for listening in previous:
        listening.ended_at = utc_now()
    token = create_participant_token(
        identity=admin.id,
        name=admin.display_name,
        room_name=active.room_name,
        role="admin",
    )
    db.add(
        ListeningSession(
            admin_id=admin.id,
            broadcaster_id=broadcaster_id,
            broadcast_session_id=active.id,
        )
    )
    db.add(AuditLog(actor_id=admin.id, action="listen.started", target_type="broadcast", target_id=active.id))
    db.commit()
    return LiveKitSessionResponse(
        room_name=active.room_name,
        livekit_url=settings.livekit_url,
        token=token,
        expires_in=int(TOKEN_TTL.total_seconds()),
    )


