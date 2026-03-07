from datetime import datetime
from app.core.schemas import Signal, StableState, ActionPlan
from app.core.rule_engine import infer_candidate
from app.core.debounce import Debouncer, DebounceConfig
from app.core.memory import Memory
from app.core.publisher import WebSocketHub, TelegramPublisher

from app.agents.coordination_agent import coordinate_with_zai
from app.agents.action_agent import build_action_plan


class StateManager:
    def __init__(self, mode: str, ws_hub: WebSocketHub | None, tg_pub: TelegramPublisher):
        # ===== 原有功能：状态稳定化 =====
        self.debouncer = Debouncer(
            DebounceConfig(require_consecutive=1, min_hold_seconds=0)
        )

        self.memory = Memory()
        self.ws_hub = ws_hub
        self.tg_pub = tg_pub
        self.current: StableState | None = None
        self.mode = mode

        # ===== 原有增强：LLM 调用冷却 =====
        # 3分钟内最多调用一次 Coordination Agent（GLM）
        self.last_plan_at: datetime | None = None
        self.plan_cooldown_seconds = 180

        # ===== 新增：状态持续时间跟踪 =====
        self.current_state_started_at: datetime | None = None

        # ===== 新增：Telegram 只发重要提醒 =====
        # 目前只对白名单状态发 Telegram
        self.telegram_allowed_states = {"梦乡"}

        # “梦乡”至少持续多久才发 Telegram（20分钟）
        self.sleep_notify_min_seconds = 20 * 60

        # Telegram 防重复发送冷却（1小时）
        self.last_telegram_sent_at: datetime | None = None
        self.telegram_cooldown_seconds = 60 * 60

    # =========================
    # Plan cooldown
    # =========================
    def _should_call_agent(self, now: datetime) -> bool:
        if self.last_plan_at is None:
            return True
        delta = (now - self.last_plan_at).total_seconds()
        return delta >= self.plan_cooldown_seconds

    # =========================
    # Reasoning Layer
    # =========================
    def _build_reasoning_context(
        self,
        stable: StableState,
        now: datetime,
        member_name: str | None = None,
        group_code: str | None = None,
    ) -> dict:
        history = self.memory.summarize(now)
        history_text = str(history)

        return {
            "member_name": member_name or "unknown",
            "group_code": group_code,
            "member_state": stable.state,
            "stability": "high",
            "history_summary": history_text,
            "current_suggestion": stable.suggestion or "",
            "environment": "shared_living_space",
        }

    # =========================
    # Fallback plan
    # =========================
    def _basic_policy_for_state(self, state: str) -> str:
        mapping = {
            "梦乡": "quiet_mode",
            "专注中": "quiet_mode",
            "挥汗如雨": "delay_contact",
            "归途中": "delay_contact",
            "在家放松": "ok_to_contact",
            "忙碌中": "delay_contact",
        }
        return mapping.get(state, "normal_mode")

    def _fallback_plan(
        self,
        stable: StableState,
        member_name: str | None = None
    ) -> ActionPlan:
        coordination = {
            "situation": f"{member_name or 'A member'} is currently in state: {stable.state}.",
            "disturbance_level": "medium",
            "coordination_goal": "reduce interruption",
            "policy": self._basic_policy_for_state(stable.state),
        }

        return build_action_plan(
            member_name=member_name or "A member",
            stable_state=stable.state,
            coordination=coordination,
        )

    # =========================
    # Lightweight 3-stage chain
    # =========================
    async def _build_chain_plan(
        self,
        stable: StableState,
        now: datetime,
        member_name: str | None = None,
        group_code: str | None = None,
    ) -> ActionPlan:
        """
        轻量级三段式：
        1. Reasoning Layer（规则 + memory）
        2. Coordination Agent（GLM）
        3. Action Agent（模板）
        """
        if not self._should_call_agent(now):
            return self._fallback_plan(stable, member_name)

        reasoning = self._build_reasoning_context(
            stable=stable,
            now=now,
            member_name=member_name,
            group_code=group_code,
        )

        coordination = await coordinate_with_zai(reasoning)

        plan = build_action_plan(
            member_name=member_name or "A member",
            stable_state=stable.state,
            coordination=coordination,
        )

        self.last_plan_at = now
        return plan

    # =========================
    # Suggestion extraction
    # =========================
    def _pick_suggestion(self, plan: ActionPlan) -> str:
        for a in plan.actions:
            if a.type == "notify" and a.message:
                return a.message
        return plan.explanation[:80] if plan.explanation else ""

    # =========================
    # Telegram重要提醒策略
    # =========================
    def _current_state_duration_seconds(self, now: datetime) -> float:
        if self.current_state_started_at is None:
            return 0.0
        return max(0.0, (now - self.current_state_started_at).total_seconds())

    def _telegram_cooldown_ok(self, now: datetime) -> bool:
        if self.last_telegram_sent_at is None:
            return True
        delta = (now - self.last_telegram_sent_at).total_seconds()
        return delta >= self.telegram_cooldown_seconds

    def _should_send_important_telegram(self, now: datetime) -> bool:
        """
        当前策略：
        - 只对 “梦乡” 发 Telegram
        - 且必须持续足够久
        - 且不能在冷却期内重复发送
        """
        if self.current is None:
            return False

        if self.current.state not in self.telegram_allowed_states:
            return False

        # 当前先只对“梦乡”做持续时间门控
        if self.current.state == "梦乡":
            duration = self._current_state_duration_seconds(now)
            if duration < self.sleep_notify_min_seconds:
                return False

        if not self._telegram_cooldown_ok(now):
            return False

        return True

    def _build_important_telegram_message(self, member_name: str | None = None) -> str:
        """
        重要提醒不直接复用所有 plan message，而是使用更稳、更克制的模板。
        """
        who = member_name or "一位成员"

        if self.current is None:
            return f"{who} 当前状态有更新。"

        if self.current.state == "梦乡":
            return f"{who} 已持续处于睡眠状态，建议在共享空间保持安静。"

        return f"{who} 当前状态为 {self.current.state}。"

    async def _maybe_send_important_telegram(self, now: datetime, member_name: str | None = None):
        if not self._should_send_important_telegram(now):
            return

        msg = self._build_important_telegram_message(member_name)
        await self.tg_pub.maybe_send(msg)
        self.last_telegram_sent_at = now

    # =========================
    # 原有动作执行：保留，但不再对所有 notify 都发 Telegram
    # =========================
    async def _execute(self, plan: ActionPlan, now: datetime, member_name: str | None = None):
        """
        原来的功能保留：
        - plan 仍然生成
        - UI suggestion 仍然保留
        但 Telegram 发送不再“见 notify 就发”，
        而是由 _maybe_send_important_telegram 单独控制。
        """
        await self._maybe_send_important_telegram(now, member_name)

    # =========================
    # 单人模式：保留原功能
    # =========================
    async def handle_signal(self, sig: Signal):
        now = sig.timestamp
        cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        if changed:
            self.current = stable
            self.memory.add(stable)
            self.current_state_started_at = now

            plan = await self._build_chain_plan(
                stable=stable,
                now=now,
                member_name=None,
                group_code=None,
            )

            stable.suggestion = self._pick_suggestion(plan)

            if self.ws_hub is not None:
                await self.ws_hub.broadcast_json({
                    "type": "state_update",
                    "state": stable.state,
                    "suggestion": stable.suggestion,
                    "updated_at": stable.updated_at.isoformat(),
                    "plan": plan.model_dump(),
                })

            await self._execute(plan, now=now, member_name=None)

        else:
            # 原来的功能是 changed 才广播，这里保持不变
            # 但为了支持“睡眠持续20分钟后再发 Telegram”，
            # 未变化时也检查一次重要提醒策略
            if self.current is not None:
                await self._maybe_send_important_telegram(now, member_name=None)

    # =========================
    # Group模式：保留原功能
    # =========================
    async def handle_signal_for_group(self, sig, group_code: str, member_name: str):
        now = sig.timestamp
        cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        if changed:
            self.current = stable
            self.memory.add(stable)
            self.current_state_started_at = now

            plan = await self._build_chain_plan(
                stable=stable,
                now=now,
                member_name=member_name,
                group_code=group_code,
            )

            stable.suggestion = self._pick_suggestion(plan)

            payload = {
                "type": "member_state_update",
                "group_code": group_code,
                "member_name": member_name,
                "state": stable.state,
                "suggestion": stable.suggestion,
                "updated_at": stable.updated_at.isoformat(),
                "plan": plan.model_dump(),
            }

            await self._execute(plan, now=now, member_name=member_name)
            return payload

        else:
            # group模式下也支持“持续睡眠后再发 Telegram”
            if self.current is not None:
                await self._maybe_send_important_telegram(now, member_name=member_name)

        return None