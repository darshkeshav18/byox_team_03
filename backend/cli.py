"""Admin management CLI and startup existing-user bootstrap helper."""

import argparse
import sys

from sqlalchemy.orm import Session

from backend.database import SessionLocal, get_settings, init_db
from backend.models import User


def sync_admin_usernames(db: Session, admin_usernames: list[str] | None = None) -> list[str]:
    """Promote ONLY already-existing users listed in ADMIN_USERNAMES. Never creates users."""
    targets = admin_usernames if admin_usernames is not None else get_settings().admin_username_list
    if not targets:
        return []

    promoted: list[str] = []
    existing_users = db.query(User).filter(User.username_lower.in_(targets)).all()
    for user in existing_users:
        if not user.is_admin:
            user.is_admin = True
            promoted.append(user.username)
    if promoted:
        db.commit()
    return promoted


def set_admin_status(db: Session, username: str, is_admin: bool) -> User | None:
    """Set `is_admin` for an existing user in the database."""
    user = db.query(User).filter(User.username_lower == username.lower().strip()).first()
    if user is None:
        return None
    user.is_admin = is_admin
    db.commit()
    db.refresh(user)
    return user


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint: python -m backend.cli promote-admin|demote-admin <username>."""
    parser = argparse.ArgumentParser(prog="python -m backend.cli", description="MoneyWise admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_promote = sub.add_parser("promote-admin", help="Grant admin access to an existing user")
    p_promote.add_argument("username", help="Username to promote")

    p_demote = sub.add_parser("demote-admin", help="Revoke admin access from an existing user")
    p_demote.add_argument("username", help="Username to demote")

    args = parser.parse_args(argv)
    init_db()

    with SessionLocal() as db:
        is_admin = args.command == "promote-admin"
        user = set_admin_status(db, args.username, is_admin=is_admin)
        if user is None:
            print(f"Error: User '{args.username}' not found. Register the user first.", file=sys.stderr)
            return 1
        verb = "promoted to admin" if is_admin else "demoted from admin"
        print(f"Success: User '{user.username}' {verb}.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
