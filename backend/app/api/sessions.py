from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import AdminAssignment, BroadcastSession, ListeningSession, User
from app.schemas import SessionHistoryResponse, SessionRow
from app.security import get_current_user


router = APIRouter(tags=["sessions"])


@router.get("/sessions", response_model=SessionHistoryResponse)
def session_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SessionHistoryResponse:
    if user.role == "admin":
        broadcasts = db.execute(
            select(BroadcastSession, User)
            .join(User, BroadcastSession.broadcaster_id == User.id)
            .join(AdminAssignment, AdminAssignment.broadcaster_id == User.id)
            .where(AdminAssignment.admin_id == user.id)
            .order_by(BroadcastSession.started_at.desc())
            .limit(100)
        ).all()
    else:
        broadcasts = db.execute(
            select(BroadcastSession, User)
            .join(User, BroadcastSession.broadcaster_id == User.id)
            .where(BroadcastSession.broadcaster_id == user.id)
            .order_by(BroadcastSession.started_at.desc())
            .limit(100)
        ).all()

    listening = db.execute(
        select(ListeningSession, User)
        .join(User, ListeningSession.broadcaster_id == User.id)
        .where(ListeningSession.admin_id == user.id)
        .order_by(ListeningSession.started_at.desc())
        .limit(100)
    ).all() if user.role == "admin" else []

    return SessionHistoryResponse(
        broadcasts=[
            SessionRow(
                id=session.id,
                user_id=person.id,
                user_name=person.display_name,
                state=session.state,
                started_at=session.started_at,
                ended_at=session.ended_at,
            )
            for session, person in broadcasts
        ],
        listening=[
            SessionRow(
                id=session.id,
                user_id=person.id,
                user_name=person.display_name,
                state="listening" if session.ended_at is None else "stopped",
                started_at=session.started_at,
                ended_at=session.ended_at,
            )
            for session, person in listening
        ],
    )
