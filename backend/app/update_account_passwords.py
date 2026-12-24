"""One-off password updates for existing accounts in a deployment job."""

import os

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, User
from app.security import hash_password


def main() -> None:
    updates = (
        (os.environ.get("ADMIN_EMAIL", "").strip().lower(), os.environ.get("ADMIN_PASSWORD")),
        (os.environ.get("BROADCASTER_EMAIL", "").strip().lower(), os.environ.get("BROADCASTER_PASSWORD")),
    )
    if any(not email or password is None for email, password in updates):
        raise SystemExit("account email or password secret is missing")
    if any(not password or len(password) > 128 for _, password in updates):
        raise SystemExit("password must contain 1 to 128 characters")

    with SessionLocal() as db:
        users = []
        for email, _ in updates:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                raise SystemExit("requested account does not exist")
            users.append(user)

        for user, (_, password) in zip(users, updates, strict=True):
            user.password_hash = hash_password(password)
            db.add(
                AuditLog(
                    actor_id=user.id,
                    action="auth.password_updated",
                    target_type="user",
                    target_id=user.id,
                )
            )
        db.commit()

    print("Updated both account passwords.")


if __name__ == "__main__":
    main()
