"""Admin management CLI and serverless-safe startup existing-user bootstrap helper."""

import argparse
import sys

from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from backend.database import create_db_engine, get_direct_database_url, get_settings, init_db
from backend.models import User


def sync_admin_usernames(db: Session, admin_usernames: list[str] | None = None) -> list[str]:
    """Promote ONLY already-existing users listed in ADMIN_USERNAMES via one atomic UPDATE.

    Executes zero queries when `ADMIN_USERNAMES` is empty, never creates users, and is safe
    when run concurrently across serverless cold starts.
    """
    raw_targets = admin_usernames if admin_usernames is not None else get_settings().admin_username_list
    targets = [u.strip().lower() for u in raw_targets if u and u.strip()]
    if not targets:
        return []

    stmt = (
        update(User)
        .where(User.username_lower.in_(targets), User.is_admin.is_(False))
        .values(is_admin=True)
        .returning(User.username)
    )
    promoted = list(db.execute(stmt).scalars().all())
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
    """CLI entrypoint using the direct/unpooled DB URL: python -m backend.cli promote-admin|demote-admin <username>."""
    parser = argparse.ArgumentParser(prog="python -m backend.cli", description="MoneyWise admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_promote = sub.add_parser("promote-admin", help="Grant admin access to an existing user")
    p_promote.add_argument("username", help="Username to promote")

    p_demote = sub.add_parser("demote-admin", help="Revoke admin access from an existing user")
    p_demote.add_argument("username", help="Username to demote")

    args = parser.parse_args(argv)
    direct_url = get_direct_database_url()
    direct_engine = create_db_engine(direct_url, direct=True)
    if direct_url.startswith("sqlite"):
        init_db(target_engine=direct_engine)

    direct_session_factory = sessionmaker(autocommit=False, autoflush=False, bind=direct_engine)
    try:
        with direct_session_factory() as db:
            is_admin = args.command == "promote-admin"
            user = set_admin_status(db, args.username, is_admin=is_admin)
            if user is None:
                print(f"Error: User '{args.username}' not found. Register the user first.", file=sys.stderr)
                return 1
            verb = "promoted to admin" if is_admin else "demoted from admin"
            print(f"Success: User '{user.username}' {verb}.")
            return 0
    finally:
        direct_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
