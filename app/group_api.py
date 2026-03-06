from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional
import random

from app.auth_api import get_current_user_from_auth_header
from app import runtime_store

router = APIRouter()

groups = {}


class CreateGroupRequest(BaseModel):
    scenario: str
    member_count: int


class JoinGroupRequest(BaseModel):
    invite_code: str


class LeaveGroupRequest(BaseModel):
    invite_code: str


def generate_invite_code():
    while True:
        code = str(random.randint(100000, 999999))
        if code not in groups:
            return code


def ensure_runtime_ready():
    if runtime_store.group_runtime is None:
        raise HTTPException(status_code=500, detail="group runtime 未初始化")


@router.post("/groups/create")
async def create_group(
    req: CreateGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)
    ensure_runtime_ready()

    username = user["username"]

    if req.scenario not in ["合租", "家庭", "学生宿舍"]:
        raise HTTPException(status_code=400, detail="不支持的场景")

    if req.member_count < 2:
        raise HTTPException(status_code=400, detail="小组人数至少为 2")

    invite_code = generate_invite_code()

    group = {
        "invite_code": invite_code,
        "scenario": req.scenario,
        "member_count": req.member_count,
        "leader_name": username,
        "members": [
            {"name": username, "role": "leader"}
        ]
    }

    groups[invite_code] = group

    runtime_store.group_runtime.start_group_mock_loop(
        invite_code,
        [username]
    )

    return group


@router.post("/groups/join")
async def join_group(
    req: JoinGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)
    ensure_runtime_ready()

    username = user["username"]
    invite_code = req.invite_code.strip()

    group = groups.get(invite_code)
    if not group:
        raise HTTPException(status_code=404, detail="小组不存在")

    if any(m["name"] == username for m in group["members"]):
        raise HTTPException(status_code=400, detail="你已经在该小组中")

    if len(group["members"]) >= group["member_count"]:
        raise HTTPException(status_code=400, detail="小组人数已满")

    group["members"].append({
        "name": username,
        "role": "member"
    })

    member_names = [m["name"] for m in group["members"]]
    runtime_store.group_runtime.refresh_group_members(invite_code, member_names)

    return group


@router.get("/groups/{invite_code}")
def get_group(
    invite_code: str,
    authorization: Optional[str] = Header(None)
):
    _, _ = get_current_user_from_auth_header(authorization)

    group = groups.get(invite_code)
    if not group:
        raise HTTPException(status_code=404, detail="小组不存在")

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

    group = groups.get(invite_code)
    if not group:
        raise HTTPException(status_code=404, detail="小组不存在")

    members = group["members"]

    target = None
    for m in members:
        if m["name"] == username:
            target = m
            break

    if not target:
        raise HTTPException(status_code=400, detail="你不在该小组中")

    if target["role"] == "leader":
        members.remove(target)

        if len(members) == 0:
            del groups[invite_code]
            runtime_store.group_runtime.stop_group_if_empty(invite_code)
            return {"success": True, "deleted": True}

        new_leader = members[0]
        new_leader["role"] = "leader"
        group["leader_name"] = new_leader["name"]

    else:
        members.remove(target)

    if invite_code in groups:
        member_names = [m["name"] for m in group["members"]]
        runtime_store.group_runtime.refresh_group_members(invite_code, member_names)

    return {"success": True, "deleted": False}