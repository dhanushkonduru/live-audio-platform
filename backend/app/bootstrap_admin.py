import argparse
from getpass import getpass
import os

from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import Organization, User
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the first administrator account")
    parser.add_argument("email", help="Administrator email address")
    parser.add_argument("--name", default="Administrator", help="Display name")
    parser.add_argument(
        "--password-env",
        metavar="ENV_VAR",
        help="Read the password from this environment variable instead of prompting",
    )
    args = parser.parse_args()
    if args.password_env:
        password = os.environ.get(args.password_env)
    else:
        password = getpass("Admin password (10+ characters): ")
    if password is None:
        parser.error(f"environment variable {args.password_env} is not set")
    if len(password) < 10:
        parser.error("password must be at least 10 characters")

    email = args.email.strip().lower()
    with SessionLocal() as db:
        organization = db.scalar(select(Organization).where(Organization.name == settings.default_organization))
        if organization is None:
            organization = Organization(name=settings.default_organization)
            db.add(organization)
            db.flush()
        existing = db.scalar(select(User).where(User.email == email, User.organization_id == organization.id))
        if existing:
            if existing.role != "admin":
                parser.error("that email already belongs to a broadcaster")
            print("administrator already exists")
            return
        db.add(
            User(
                organization_id=organization.id,
                email=email,
                display_name=args.name.strip(),
                password_hash=hash_password(password),
                role="admin",
            )
        )
        db.commit()
    print("administrator created")


if __name__ == "__main__":
    main()
