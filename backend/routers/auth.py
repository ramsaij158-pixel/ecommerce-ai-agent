"""Authentication routes and dependency"""
import logging

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.database.models import AdminUser
from backend.services.auth_service import authenticate_admin, change_admin_password, get_admin_by_email
from backend.utils.security import create_access_token, decode_access_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])
security = HTTPBearer()


class LoginRequest(BaseModel):
    email: str
    password: SecretStr


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CurrentUserResponse(BaseModel):
    email: str


class ChangePasswordRequest(BaseModel):
    current_password: SecretStr
    new_password: SecretStr = Field(min_length=12, max_length=256)


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: Session = Depends(get_db)):
    admin = authenticate_admin(db, payload.email, payload.password.get_secret_value())
    if admin is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(subject=admin.email, token_version=admin.token_version)
    return LoginResponse(access_token=token)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> AdminUser:
    """Dependency that protects a route -- raises 401 on missing/invalid/expired token."""
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    email = payload.get("sub")
    token_version = payload.get("ver")
    if not email or not isinstance(token_version, int):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    admin = get_admin_by_email(db, email)
    if admin is None or not admin.is_active or admin.token_version != token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return admin


@router.get("/me", response_model=CurrentUserResponse)
async def current_user(user: AdminUser = Depends(get_current_user)):
    """Validate the current token and return the signed-in administrator."""
    return CurrentUserResponse(email=user.email)


@router.post("/change-password", response_model=LoginResponse)
async def change_password(
    payload: ChangePasswordRequest,
    admin: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    changed = change_admin_password(
        db,
        admin,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
    )
    if not changed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    db.commit()
    db.refresh(admin)
    token = create_access_token(subject=admin.email, token_version=admin.token_version)
    return LoginResponse(access_token=token)
