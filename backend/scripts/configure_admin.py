"""Interactively create or update the persistent administrator account."""
from __future__ import annotations

import argparse
import getpass
import os
import re
from pathlib import Path

from backend.database.connection import SessionLocal, init_db
from backend.services.auth_service import set_admin_credentials


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = REPOSITORY_ROOT / "backend" / ".env"
LEGACY_CREDENTIALS_PATH = REPOSITORY_ROOT / ".admin-login"
MIN_PASSWORD_LENGTH = 12


def validate_email(email: str) -> str:
    normalized = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
        raise ValueError("Enter a valid email address")
    return normalized


def validate_password(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must contain at least {MIN_PASSWORD_LENGTH} characters")
    if password.casefold() == email.casefold():
        raise ValueError("Password must not match the email address")


def remove_legacy_credentials() -> None:
    """Remove obsolete environment credentials after the DB write succeeds."""
    if ENV_PATH.exists():
        retained = [
            line for line in ENV_PATH.read_text().splitlines()
            if not line.startswith("ADMIN_EMAIL=") and not line.startswith("ADMIN_PASSWORD=")
        ]
        temporary_path = ENV_PATH.with_suffix(".env.tmp")
        temporary_path.write_text("\n".join(retained) + "\n")
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, ENV_PATH)
    LEGACY_CREDENTIALS_PATH.unlink(missing_ok=True)


def configure_admin(email: str, password: str, *, cleanup_legacy: bool = True) -> str:
    normalized_email = validate_email(email)
    validate_password(password, normalized_email)
    init_db()
    db = SessionLocal()
    try:
        admin = set_admin_credentials(db, normalized_email, password)
        db.commit()
        db.refresh(admin)
        configured_email = admin.email
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    if cleanup_legacy:
        remove_legacy_credentials()
    return configured_email


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", help="Administrator email; prompted when omitted")
    parser.add_argument(
        "--keep-legacy-files",
        action="store_true",
        help="Keep obsolete ADMIN_* settings and .admin-login after successful configuration",
    )
    args = parser.parse_args()

    email = args.email or input("New admin email: ").strip()
    password = getpass.getpass("New admin password (12+ characters): ")
    confirmation = getpass.getpass("Confirm new admin password: ")
    if password != confirmation:
        parser.error("Passwords do not match")

    try:
        configured_email = configure_admin(email, password, cleanup_legacy=not args.keep_legacy_files)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Administrator configured successfully: {configured_email}")
    print("The password hash is stored in the database; the plaintext password was not saved.")


if __name__ == "__main__":
    main()
