import hashlib
import secrets
import sqlite3
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel

from app import auth_db
from app.config import settings

router = APIRouter()

class RegisterRequest(BaseModel):
    username: str
    display_name: str
    password: str
    confirm_password: str

class LoginRequest(BaseModel):
    username: str
    password: str

def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000
    ).hex()

def create_password_record(password: str):
    salt = secrets.token_hex(16)
    password_hash = hash_password(password, salt)
    return salt, password_hash

def verify_password(password: str, salt: str, password_hash: str) -> bool:
    return hash_password(password, salt) == password_hash

def create_token() -> str:
    return secrets.token_urlsafe(32)

def get_current_user_from_auth_header(authorization: Optional[str]):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid Authorization format")

    token = authorization.replace("Bearer ", "").strip()
    username = auth_db.get_session(token, settings.auth_db_path)
    if not username:
        raise HTTPException(status_code=401, detail="Session invalid or expired")

    user = auth_db.get_user_by_username(username, settings.auth_db_path)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return token, user


@router.post("/auth/register")
def register(req: RegisterRequest):
    username = req.username.strip().lower()
    display_name = req.display_name.strip()
    password = req.password
    confirm_password = req.confirm_password

    if not username:
        raise HTTPException(status_code=400, detail="Username cannot be empty")

    if not display_name:
        raise HTTPException(status_code=400, detail="Display name cannot be empty")

    if len(username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters")

    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    if password != confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    salt, password_hash = create_password_record(password)
    created_at = datetime.utcnow().isoformat()

    try:
        auth_db.create_user(
            username, display_name, salt, password_hash, created_at, settings.auth_db_path
        )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Username already exists")

    token = create_token()
    auth_db.create_session(token, username, created_at, settings.auth_db_path)

    return {
        "success": True,
        "token": token,
        "user": {
            "username": username,
            "display_name": display_name
        }
    }


@router.post("/auth/login")
def login(req: LoginRequest):
    username = req.username.strip().lower()
    password = req.password

    user = auth_db.get_user_by_username(username, settings.auth_db_path)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    ok = verify_password(password, user["salt"], user["password_hash"])
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_token()
    auth_db.create_session(token, username, datetime.utcnow().isoformat(), settings.auth_db_path)

    return {
        "success": True,
        "token": token,
        "user": {
            "username": user["username"],
            "display_name": user["display_name"]
        }
    }


@router.get("/auth/me")
def me(authorization: Optional[str] = Header(None)):
    _, user = get_current_user_from_auth_header(authorization)

    return {
        "username": user["username"],
        "display_name": user["display_name"],
        "created_at": user["created_at"]
    }


@router.post("/auth/logout")
def logout(authorization: Optional[str] = Header(None)):
    token, _ = get_current_user_from_auth_header(authorization)
    auth_db.delete_session(token, settings.auth_db_path)
    return {
        "success": True
    }