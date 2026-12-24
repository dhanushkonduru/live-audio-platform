from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import AdminAssignment, AuditLog, BroadcastSession, User
from app.schemas import AssignmentRequest, BroadcasterStatus, UserSummary
from app.security import require_role


router = APIRouter(tags=["users"])


@router.get("/users/directory", response_model=list[UserSummary])
def broadcaster_directory(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> list[UserSummary]:
    users = db.scalars(
        select(User)
        .where(
            User.organization_id == admin.organization_id,
            User.role == "broadcaster",
            User.is_active.is_(True),
        )
        .order_by(User.display_name)
    ).all()
    return [UserSummary.model_validate(user) for user in users]


@router.get("/users", response_model=list[UserSummary])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))) -> list[UserSummary]:
    users = db.scalars(
        select(User)
        .join(AdminAssignment, AdminAssignment.broadcaster_id == User.id)
        .where(AdminAssignment.admin_id == admin.id, User.role == "broadcaster", User.is_active.is_(True))
        .order_by(User.display_name)
    ).all()
    return [UserSummary.model_validate(user) for user in users]


@router.get("/users/online", response_model=list[BroadcasterStatus])
def list_online_users(db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))) -> list[BroadcasterStatus]:
    broadcasters = db.execute(
        select(User, BroadcastSession)
        .join(AdminAssignment, AdminAssignment.broadcaster_id == User.id)
        .outerjoin(
            BroadcastSession,
            (BroadcastSession.broadcaster_id == User.id) & (BroadcastSession.state == "active"),
        )
        .where(AdminAssignment.admin_id == admin.id, User.role == "broadcaster", User.is_active.is_(True))
        .order_by(User.display_name)
    ).all()
    now = datetime.now(timezone.utc)
    result: list[BroadcasterStatus] = []
    for user, session in broadcasters:
        seen_at = session.last_seen_at if session else None
        if seen_at and seen_at.tzinfo is None:
            seen_at = seen_at.replace(tzinfo=timezone.utc)
        online = bool(session and seen_at and now - seen_at < timedelta(seconds=45))
        result.append(
            BroadcasterStatus(
                id=user.id,
                display_name=user.display_name,
                email=user.email,
                status="broadcasting" if online else "offline",
                broadcast_session_id=session.id if online else None,
            )
        )
    return result


@router.post("/users/assign", status_code=201)
def assign_broadcaster(
    payload: AssignmentRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict[str, str]:
    broadcaster = db.get(User, payload.broadcaster_id)
    if broadcaster is None or broadcaster.role != "broadcaster" or broadcaster.organization_id != admin.organization_id:
        raise HTTPException(status_code=404, detail="Broadcaster not found in your organization")
    assignment = db.scalar(
        select(AdminAssignment).where(
            AdminAssignment.admin_id == admin.id,
            AdminAssignment.broadcaster_id == broadcaster.id,
        )
    )
    if assignment:
        return {"status": "already_assigned"}
    db.add(
        AdminAssignment(
            organization_id=admin.organization_id,
            admin_id=admin.id,
            broadcaster_id=broadcaster.id,
        )
    )
    db.add(
        AuditLog(
            actor_id=admin.id,
            action="broadcaster.assigned",
            target_type="user",
            target_id=broadcaster.id,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Assignment already exists") from exc
    return {"status": "assigned"}
