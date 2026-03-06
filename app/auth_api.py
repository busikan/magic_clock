from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional
import hashlib
import os
import secrets
from datetime import datetime

router = APIRouter()

# =========================
# In-memory stores
# =========================
users = {}
sessions = {}

# users 结构
# {
#   "jing": {
#       "username": "jing",
#       "display_name": "Jing",
#       "password_hash": "...",
#       "salt": "...",
#       "created_at": "..."
#   }
# }

# sessions 结构
# {
#   "token_xxx": {
#       "username": "jing",
#       "created_at": "..."
#   }
# }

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
        raise HTTPException(status_code=401, detail="缺少 Authorization 头")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authorization 格式错误")

    token = authorization.replace("Bearer ", "").strip()
    session = sessions.get(token)

    if not session:
        raise HTTPException(status_code=401, detail="登录状态无效或已过期")

    username = session["username"]
    user = users.get(username)

    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")

    return token, user


@router.post("/auth/register")
def register(req: RegisterRequest):
    username = req.username.strip().lower()
    display_name = req.display_name.strip()
    password = req.password
    confirm_password = req.confirm_password

    if not username:
        raise HTTPException(status_code=400, detail="用户名不能为空")

    if not display_name:
        raise HTTPException(status_code=400, detail="显示名称不能为空")

    if len(username) < 3:
        raise HTTPException(status_code=400, detail="用户名至少需要 3 个字符")

    if len(password) < 6:
        raise HTTPException(status_code=400, detail="密码至少需要 6 位")

    if password != confirm_password:
        raise HTTPException(status_code=400, detail="两次输入的密码不一致")

    if username in users:
        raise HTTPException(status_code=400, detail="用户名已存在")

    salt, password_hash = create_password_record(password)

    users[username] = {
        "username": username,
        "display_name": display_name,
        "salt": salt,
        "password_hash": password_hash,
        "created_at": datetime.utcnow().isoformat()
    }

    token = create_token()
    sessions[token] = {
        "username": username,
        "created_at": datetime.utcnow().isoformat()
    }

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

    user = users.get(username)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    ok = verify_password(password, user["salt"], user["password_hash"])
    if not ok:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_token()
    sessions[token] = {
        "username": username,
        "created_at": datetime.utcnow().isoformat()
    }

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

    if token in sessions:
        del sessions[token]

    return {
        "success": True
    }