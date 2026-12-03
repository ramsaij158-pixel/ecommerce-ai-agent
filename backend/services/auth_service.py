"""Database operations for the single persistent administrator account."""
from sqlalchemy.orm import Session

from backend.database.models import AdminUser
from backend.utils.security import hash_password, verify_password


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_admin_by_email(db: Session, email: str) -> AdminUser | None:
    return db.query(AdminUser).filter(AdminUser.email == normalize_email(email)).first()


def authenticate_admin(db: Session, email: str, password: str) -> AdminUser | None:
    admin = get_admin_by_email(db, email)
    if not admin or not admin.is_active or not verify_password(password, admin.password_hash):
        return None
    return admin


def set_admin_credentials(db: Session, email: str, password: str) -> AdminUser:
    """Create or replace the single admin's credentials inside a transaction."""
    normalized_email = normalize_email(email)
    admin = db.query(AdminUser).order_by(AdminUser.id).first()
    password_hash = hash_password(password)

    if admin is None:
        admin = AdminUser(
            email=normalized_email,
            password_hash=password_hash,
            is_active=True,
            token_version=1,
        )
        db.add(admin)
    else:
        admin.email = normalized_email
        admin.password_hash = password_hash
        admin.is_active = True
        admin.token_version = (admin.token_version or 0) + 1

    db.flush()
    if not verify_password(password, admin.password_hash):
        raise RuntimeError("New administrator password could not be verified")
    return admin


def change_admin_password(db: Session, admin: AdminUser, current_password: str, new_password: str) -> bool:
    if not verify_password(current_password, admin.password_hash):
        return False
    admin.password_hash = hash_password(new_password)
    admin.token_version = (admin.token_version or 0) + 1
    db.flush()
    return verify_password(new_password, admin.password_hash)
