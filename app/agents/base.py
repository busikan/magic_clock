from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional
from app.core.schemas import StableState, HistorySummary, ActionPlan

class Agent(ABC):
    @abstractmethod
    async def plan(self, stable: StableState, history: HistorySummary) -> ActionPlan:
        ...