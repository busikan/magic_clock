from datetime import datetime
from typing import Optional

from app.core.schemas import Signal, StableState, ActionPlan
from app.core.rule_engine import infer_candidate
from app.core.debounce import Debouncer, DebounceConfig
from app.core.memory import Memory
from app.core.publisher import WebSocketHub, TelegramPublisher, WhatsAppPublisher

from app.agents.coordination_agent import coordinate
from app.agents.action_agent import build_action_plan


class StateManager:
    def __init__(
        self,
        mode: str,
        ws_hub: WebSocketHub | None,
        tg_pub: TelegramPublisher,
        whatsapp_pub: Optional[WhatsAppPublisher] = None,
    ):
        # State stabilization
        self.debouncer = Debouncer(
            DebounceConfig(require_consecutive=1, min_hold_seconds=0)
        )

        self.memory = Memory()
        self.ws_hub = ws_hub
        self.tg_pub = tg_pub
        self.whatsapp_pub = whatsapp_pub
        self.current: StableState | None = None
        self.mode = mode

        # LLM call cooldown: at most one Coordination Agent call per 3 minutes
        self.last_plan_at: datetime | None = None
        self.plan_cooldown_seconds = 180

        # State duration tracking
        self.current_state_started_at: datetime | None = None

        # Multi-channel: only send for whitelisted states (Telegram + WhatsApp)
        self.telegram_allowed_states = {"Sleeping"}

        # How long "Sleeping" must last before sending (20 min)
        self.sleep_notify_min_seconds = 5

        # Anti-repeat cooldown (1 hour)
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
            "Sleeping": "quiet_mode",
            "Focused": "quiet_mode",
            "Exercising": "delay_contact",
            "Commuting": "delay_contact",
            "Relaxing": "ok_to_contact",
            "Busy": "delay_contact",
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
        Lightweight 3-stage chain:
        1. Reasoning Layer (rules + memory)
        2. Coordination Agent (GLM)
        3. Action Agent (templates)
        """
        if not self._should_call_agent(now):
            return self._fallback_plan(stable, member_name)

        reasoning = self._build_reasoning_context(
            stable=stable,
            now=now,
            member_name=member_name,
            group_code=group_code,
        )

        coordination = await coordinate(reasoning)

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
    # Telegram important-notification policy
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
        Current policy:
        - Only send Telegram for "Sleeping"
        - Must last long enough
        - No repeat send within cooldown
        """
        if self.current is None:
            return False

        if self.current.state not in self.telegram_allowed_states:
            return False

        # Duration gate for "Sleeping" only
        if self.current.state == "Sleeping":
            duration = self._current_state_duration_seconds(now)
            if duration < self.sleep_notify_min_seconds:
                return False

        if not self._telegram_cooldown_ok(now):
            return False

        return True

    def _build_important_telegram_message(self, member_name: str | None = None) -> str:
        """
        Important notifications use a stable, minimal template instead of full plan messages.
        """
        who = member_name or "A member"

        if self.current is None:
            return f"{who}'s status has been updated."

        if self.current.state == "Sleeping":
            return f"{who} has been in sleep state for a while; please keep quiet in shared space."

        return f"{who}'s current state: {self.current.state}."

    async def _maybe_send_important_telegram(self, now: datetime, member_name: str | None = None):
        if not self._should_send_important_telegram(now):
            return

        msg = self._build_important_telegram_message(member_name)
        await self.tg_pub.maybe_send(msg)
        if self.whatsapp_pub:
            await self.whatsapp_pub.maybe_send(msg)
        self.last_telegram_sent_at = now

    # =========================
    # Execute: plan still generated; multi-channel (Telegram + WhatsApp) via important-notification policy
    # =========================
    async def _execute(self, plan: ActionPlan, now: datetime, member_name: str | None = None):
        """
        Plan and UI suggestion still generated; Telegram and WhatsApp are sent only by
        _maybe_send_important_telegram, not for every notify.
        """
        await self._maybe_send_important_telegram(now, member_name)

    # =========================
    # Single-user mode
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
            # Broadcast only on change; still check important Telegram when unchanged
            # (e.g. sleep lasting 20+ min)
            if self.current is not None:
                await self._maybe_send_important_telegram(now, member_name=None)

    # =========================
    # Group mode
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
            # In group mode also support "send Telegram after sustained sleep"
            if self.current is not None:
                await self._maybe_send_important_telegram(now, member_name=member_name)

        return None