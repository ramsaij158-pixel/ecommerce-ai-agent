"""Password hashing and JWT helpers for the database-backed admin account."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta
from typing import Optional

import jwt

from backend.config import settings

_PBKDF2_ITERATIONS = 600_000
_LEGACY_PBKDF2_ITERATIONS = 260_000


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """Return a self-describing PBKDF2-HMAC-SHA256 password hash."""
    salt = salt or os.urandom(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify current hashes and the previous two-part PBKDF2 hash format."""
    try:
        parts = stored_hash.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected = parts[3]
        elif len(parts) == 2:
            iterations = _LEGACY_PBKDF2_ITERATIONS
            salt = bytes.fromhex(parts[0])
            expected = parts[1]
        else:
            return False
        derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations).hex()
        return hmac.compare_digest(derived, expected)
    except (TypeError, ValueError):
        return False


def create_access_token(subject: str, token_version: int) -> str:
    expire = datetime.utcnow() + timedelta(hours=settings.ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {"sub": subject, "ver": token_version, "exp": expire}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError on invalid/expired tokens."""
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
