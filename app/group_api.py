from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional

from app.auth_api import get_current_user_from_auth_header
from app import runtime_store
from app.config import settings
from app import group_db

router = APIRouter()


class CreateGroupRequest(BaseModel):
    scenario: str
    member_count: int


class JoinGroupRequest(BaseModel):
    invite_code: str


class LeaveGroupRequest(BaseModel):
    invite_code: str




def ensure_runtime_ready():
    if runtime_store.group_runtime is None:
        raise HTTPException(status_code=500, detail="Group runtime not initialized")


@router.post("/groups/create")
async def create_group(
    req: CreateGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)
    ensure_runtime_ready()

    username = user["username"]

    if req.scenario not in ["Roommates", "Family", "Dorm"]:
        raise HTTPException(status_code=400, detail="Unsupported scenario")

    if req.member_count < 2:
        raise HTTPException(status_code=400, detail="Group must have at least 2 members")

    invite_code = group_db.generate_invite_code(settings.auth_db_path)
    group_db.create_group(
        settings.auth_db_path,
        invite_code,
        req.scenario,
        req.member_count,
        username,
    )

    runtime_store.group_runtime.start_group_mock_loop(
        invite_code,
        [username],
    )

    return group_db.get_group(settings.auth_db_path, invite_code)


@router.post("/groups/join")
async def join_group(
    req: JoinGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)
    ensure_runtime_ready()

    username = user["username"]
    invite_code = req.invite_code.strip()

    group = group_db.get_group(settings.auth_db_path, invite_code)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    if any(m["name"] == username for m in group["members"]):
        raise HTTPException(status_code=400, detail="You are already in this group")

    if len(group["members"]) >= group["member_count"]:
        raise HTTPException(status_code=400, detail="Group is full")

    group_db.add_member(settings.auth_db_path, invite_code, username, "member")
    member_names = group_db.get_member_names(settings.auth_db_path, invite_code)
    runtime_store.group_runtime.refresh_group_members(invite_code, member_names)

    return group_db.get_group(settings.auth_db_path, invite_code)


@router.get("/groups/{invite_code}")
def get_group(
    invite_code: str,
    authorization: Optional[str] = Header(None)
):
    _, _ = get_current_user_from_auth_header(authorization)

    group = group_db.get_group(settings.auth_db_path, invite_code)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    return group


@router.post("/groups/leave")
async def leave_group(
    req: LeaveGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)
    ensure_runtime_ready()

    username = user["username"]
    invite_code = req.invite_code.strip()

    group = group_db.get_group(settings.auth_db_path, invite_code)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    target = None
    for m in group["members"]:
        if m["name"] == username:
            target = m
            break

    if not target:
        raise HTTPException(status_code=400, detail="You are not in this group")

    if target["role"] == "leader":
        group_db.remove_member(settings.auth_db_path, invite_code, username)
        member_names = group_db.get_member_names(settings.auth_db_path, invite_code)

        if len(member_names) == 0:
            group_db.delete_group(settings.auth_db_path, invite_code)
            runtime_store.group_runtime.stop_group_if_empty(invite_code)
            return {"success": True, "deleted": True}

        new_leader = member_names[0]
        group_db.update_leader(settings.auth_db_path, invite_code, new_leader)
        runtime_store.group_runtime.refresh_group_members(invite_code, member_names)
    else:
        group_db.remove_member(settings.auth_db_path, invite_code, username)
        member_names = group_db.get_member_names(settings.auth_db_path, invite_code)
        runtime_store.group_runtime.refresh_group_members(invite_code, member_names)

    return {"success": True, "deleted": False}