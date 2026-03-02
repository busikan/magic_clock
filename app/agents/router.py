from app.agents.base import Agent
from app.agents.zai_glm import ZAIAdapter
from app.agents.openclaw_flock import OpenClawFLockAdapter

class AgentRouter:
    def __init__(self, mode: str):
        self.mode = mode
        self.zai = ZAIAdapter()
        self.flock = OpenClawFLockAdapter()

    def get(self) -> Agent:
        if self.mode == "flock":
            return self.flock
        return self.zai