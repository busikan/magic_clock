import asyncio
from collections import defaultdict
from datetime import datetime

from app.core.state_manager import StateManager
from app.core.mock_data import generate_mock_signal


class GroupWebSocketHub:
    def __init__(self):
        # group_code -> set(ws)
        self.group_clients = defaultdict(set)

    async def connect(self, group_code: str, ws):
        await ws.accept()
        self.group_clients[group_code].add(ws)

    def disconnect(self, group_code: str, ws):
        if group_code in self.group_clients:
            self.group_clients[group_code].discard(ws)

    async def broadcast_to_group(self, group_code: str, payload: dict):
        dead = []

        for ws in self.group_clients[group_code]:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.group_clients[group_code].discard(ws)


class GroupStateRuntime:
    def __init__(self, mode: str, group_hub: GroupWebSocketHub, tg_pub, whatsapp_pub=None):
        self.mode = mode
        self.group_hub = group_hub
        self.tg_pub = tg_pub
        self.whatsapp_pub = whatsapp_pub

        # group_code -> { member_name: StateManager(...) }
        self.group_managers = defaultdict(dict)

        # group_code -> asyncio task
        self.group_tasks = {}

        # Low-frequency config: interval in seconds for each group's member state updates
        self.group_loop_interval_seconds = 30

    def ensure_group_member(self, group_code: str, member_name: str):
        if member_name not in self.group_managers[group_code]:
            self.group_managers[group_code][member_name] = StateManager(
                self.mode,
                ws_hub=None,
                tg_pub=self.tg_pub,
                whatsapp_pub=self.whatsapp_pub,
            )

    def remove_group_member(self, group_code: str, member_name: str):
        if group_code in self.group_managers:
            self.group_managers[group_code].pop(member_name, None)

    async def handle_member_signal(self, group_code: str, member_name: str, sig):
        self.ensure_group_member(group_code, member_name)

        manager = self.group_managers[group_code][member_name]

        result = await manager.handle_signal_for_group(sig, group_code, member_name)

        if result:
            await self.group_hub.broadcast_to_group(group_code, result)

    def start_group_mock_loop(self, group_code: str, members: list[str]):
        """
        Start a dedicated low-frequency mock signal loop for a group.
        If the group already has a running task, do not start another.
        """
        if group_code in self.group_tasks:
            return

        async def loop():
            print(f"group_loop started [{group_code}] members={members}")

            while True:
                try:
                    # One signal per member per round
                    current_members = list(self.group_managers[group_code].keys())

                    # Stop if runtime has no members
                    if len(current_members) == 0:
                        print(f"group_loop empty [{group_code}], stopping")
                        break

                    for member_name in current_members:
                        self.ensure_group_member(group_code, member_name)

                        sig = generate_mock_signal(datetime.now().astimezone())
                        await self.handle_member_signal(group_code, member_name, sig)

                    await asyncio.sleep(self.group_loop_interval_seconds)

                except asyncio.CancelledError:
                    print(f"group_loop cancelled [{group_code}]")
                    break

                except Exception as e:
                    print(f"group_loop error [{group_code}]:", repr(e))
                    await asyncio.sleep(self.group_loop_interval_seconds)

            # Clean up task on loop exit
            if group_code in self.group_tasks:
                del self.group_tasks[group_code]

        # Ensure members exist first
        for member_name in members:
            self.ensure_group_member(group_code, member_name)

        self.group_tasks[group_code] = asyncio.create_task(loop())

    def refresh_group_members(self, group_code: str, members: list[str]):
        """
        When group membership changes, sync the runtime member list.
        """
        current_members = set(self.group_managers[group_code].keys())
        new_members = set(members)

        # Add managers for new members
        for member_name in new_members:
            self.ensure_group_member(group_code, member_name)

        # Remove managers for members who left
        for member_name in current_members - new_members:
            self.remove_group_member(group_code, member_name)

        # Start loop if not already running
        if group_code not in self.group_tasks:
            self.start_group_mock_loop(group_code, members)

    def stop_group_if_empty(self, group_code: str):
        """
        When a group has no members, stop its background loop.
        """
        if group_code in self.group_managers and len(self.group_managers[group_code]) == 0:
            task = self.group_tasks.get(group_code)
            if task:
                task.cancel()

            if group_code in self.group_managers:
                del self.group_managers[group_code]

            print(f"group_loop stopped [{group_code}]")