from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional
import random

from app.auth_api import get_current_user_from_auth_header

router = APIRouter()

# =========================
# 内存小组数据库
# =========================

groups = {}

# groups结构
#
# {
#   "483921": {
#       "invite_code": "483921",
#       "scenario": "合租",
#       "member_count": 4,
#       "leader_name": "jing",
#       "members": [
#           {"name": "jing", "role": "leader"},
#           {"name": "tom", "role": "member"}
#       ]
#   }
# }

# =========================
# Request Models
# =========================

class CreateGroupRequest(BaseModel):
    scenario: str
    member_count: int


class JoinGroupRequest(BaseModel):
    invite_code: str


class LeaveGroupRequest(BaseModel):
    invite_code: str


# =========================
# 工具函数
# =========================

def generate_invite_code():
    while True:
        code = str(random.randint(100000, 999999))
        if code not in groups:
            return code


# =========================
# 创建小组
# =========================

@router.post("/groups/create")
def create_group(
    req: CreateGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)

    username = user["username"]

    if req.member_count < 2:
        raise HTTPException(status_code=400, detail="小组人数至少为2")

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

    return group


# =========================
# 加入小组
# =========================

@router.post("/groups/join")
def join_group(
    req: JoinGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)

    username = user["username"]
    invite_code = req.invite_code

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

    return group


# =========================
# 获取小组信息
# =========================

@router.get("/groups/{invite_code}")
def get_group(
    invite_code: str,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)

    group = groups.get(invite_code)

    if not group:
        raise HTTPException(status_code=404, detail="小组不存在")

    return group


# =========================
# 离开小组
# =========================

@router.post("/groups/leave")
def leave_group(
    req: LeaveGroupRequest,
    authorization: Optional[str] = Header(None)
):
    _, user = get_current_user_from_auth_header(authorization)

    username = user["username"]
    invite_code = req.invite_code

    group = groups.get(invite_code)

    if not group:
        raise HTTPException(status_code=404, detail="小组不存在")

    members = group["members"]

    target = None
    for m in members:
        if m["name"] == username:
            target = m

    if not target:
        raise HTTPException(status_code=400, detail="你不在这个小组")

    # 如果是组长
    if target["role"] == "leader":

        members.remove(target)

        if len(members) == 0:
            del groups[invite_code]
            return {"deleted": True}

        new_leader = members[0]
        new_leader["role"] = "leader"
        group["leader_name"] = new_leader["name"]

    else:
        members.remove(target)

    return {"success": True}