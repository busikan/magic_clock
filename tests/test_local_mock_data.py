"""
Tests for Local Mock Data + LLM State Inference implementation.
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

# Add magic_clock root for lib imports (lib lives inside magic_clock)
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


# --- Generator tests ---
class TestGenerator:
    def test_generate_track_produces_valid_structure(self):
        from lib.generate_random_track import generate_track
        data = generate_track(duration_minutes=1, seed=42)
        assert "metadata" in data
        assert "trackpoints" in data
        assert data["metadata"]["duration_minutes"] == 1
        assert data["metadata"]["trackpoint_count"] == 60

    def test_trackpoint_has_required_fields(self):
        from lib.generate_random_track import generate_track
        data = generate_track(duration_minutes=1, seed=42)
        pt = data["trackpoints"][0]
        for key in ["lon", "lat", "ele", "time", "speed", "course", "hAcc", "vAcc"]:
            assert key in pt, f"Missing field: {key}"

    def test_trackpoint_has_wearable_health_fields(self):
        from lib.generate_random_track import generate_track
        data = generate_track(duration_minutes=1, seed=42)
        pt = data["trackpoints"][0]
        for key in ["heart_rate", "heart_rate_zone", "steps_delta_10min", "activity_type", "location_tag", "speed_m_s"]:
            assert key in pt, f"Missing health field: {key}"
        assert pt["activity_type"] in ("standing", "walking", "running", "cycling", "sleep")

    def test_generate_trackpoints_stream_yields_trackpoints(self):
        from lib.generate_random_track import generate_trackpoints_stream
        stream = generate_trackpoints_stream(duration_minutes=1, seed=42)
        pts = list(stream)
        assert len(pts) == 60
        assert "speed" in pts[0] and "time" in pts[0]

    def test_generator_outputs_valid_json_to_file(self, tmp_path):
        from lib.generate_random_track import generate_track
        data = generate_track(duration_minutes=1, seed=42)
        out_file = tmp_path / "test_track.json"
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        with open(out_file, encoding="utf-8") as f:
            loaded = json.load(f)
        assert loaded["metadata"]["trackpoint_count"] == 60
        assert len(loaded["trackpoints"]) == 60


# --- Fitness adapter tests ---
class TestFitnessAdapter:
    def test_trackpoint_to_signal_single_point(self):
        from app.core.fitness_adapter import trackpoint_to_signal
        pt = {"speed": 1.2, "time": "2025-03-06T12:00:00Z", "course": 90}
        sig = trackpoint_to_signal(pt)
        assert sig.bpm is not None
        assert sig.steps_delta_10min is not None
        assert sig.location_tag in ("Home", "Commuting", "Unknown")

    def test_trackpoint_to_signal_standing(self):
        from app.core.fitness_adapter import trackpoint_to_signal
        pt = {"speed": 0.1, "time": "2025-03-06T12:00:00Z"}
        sig = trackpoint_to_signal(pt)
        assert sig.location_tag == "Home"
        assert 50 <= (sig.bpm or 0) <= 80

    def test_trackpoint_to_signal_commuting(self):
        from app.core.fitness_adapter import trackpoint_to_signal
        pt = {"speed": 4.0, "time": "2025-03-06T12:00:00Z"}
        sig = trackpoint_to_signal(pt)
        assert sig.location_tag == "Commuting"

    def test_trackpoints_window_to_signal(self):
        from app.core.fitness_adapter import trackpoints_window_to_signal
        pts = [
            {"speed": 1.0, "time": "2025-03-06T12:00:00Z", "course": 0},
            {"speed": 1.2, "time": "2025-03-06T12:00:01Z", "course": 5},
        ]
        sig = trackpoints_window_to_signal(pts)
        assert sig.bpm is not None
        assert sig.timestamp is not None

    def test_health_record_to_signal_and_context(self):
        from app.core.fitness_adapter import health_record_to_signal_and_context
        record = {
            "time": "2025-03-06T12:00:00Z",
            "heart_rate": 72,
            "steps_delta_10min": 800,
            "activity_type": "walking",
            "location_tag": "Home",
            "sleep_phase": None,
            "stress_level": 4,
        }
        sig, raw_context = health_record_to_signal_and_context(record)
        assert sig.bpm == 72
        assert sig.steps_delta_10min == 800
        assert sig.location_tag == "Home"
        assert "heart_rate" in raw_context
        assert "activity_type" in raw_context
        assert raw_context["activity_type"] == "walking"


# --- Coordination agent (FLock) ---
class TestCoordinationFlock:
    @pytest.mark.asyncio
    async def test_coordinate_with_flock_returns_valid_structure_when_no_key(self):
        from app.agents.coordination_agent import coordinate_with_flock
        with patch("app.agents.coordination_agent.settings") as mock_settings:
            mock_settings.flock_api_key = ""
            reasoning = {"member_state": "Sleeping", "member_name": "alice"}
            result = await coordinate_with_flock(reasoning)
        assert "situation" in result
        assert "policy" in result
        assert result["policy"] in ("quiet_mode", "normal_mode", "delay_contact", "ok_to_contact")
        assert result["disturbance_level"] in ("low", "medium", "high")


# --- State inference tests (uses rule fallback when no API key) ---
class TestStateInference:
    @pytest.mark.asyncio
    async def test_infer_state_falls_back_to_rules_without_api_key(self):
        from app.agents.state_inference import infer_state_with_llm
        from app.core.schemas import Signal
        with patch("app.agents.state_inference.settings") as mock_settings:
            mock_settings.mode = "zai"
            mock_settings.zai_api_key = ""
            mock_settings.flock_api_key = ""
            sig = Signal(timestamp=datetime.now(), bpm=50, steps_delta_10min=0, location_tag="Home")
            cand = await infer_state_with_llm(sig)
        assert cand.candidate_state in ("Sleeping", "Focused", "Exercising", "Commuting", "Relaxing")
        assert len(cand.reason_codes) > 0

    @pytest.mark.asyncio
    async def test_infer_state_falls_back_on_api_error(self):
        from app.agents.state_inference import infer_state_with_llm
        from app.core.schemas import Signal
        with patch("app.agents.state_inference.settings") as mock_settings:
            mock_settings.mode = "zai"
            mock_settings.zai_api_key = "fake_key"
            mock_settings.zai_base_url = "https://api.z.ai/v1"
            mock_settings.zai_model = "glm-4.5-air"
            mock_settings.flock_api_key = ""
            sig = Signal(timestamp=datetime.now(), bpm=70, steps_delta_10min=50, location_tag="Home")
            with patch("httpx.AsyncClient") as mock_client:
                mock_instance = mock_client.return_value
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=None)
                mock_instance.post = AsyncMock(side_effect=Exception("Network error"))
                cand = await infer_state_with_llm(sig)
        assert cand.candidate_state in ("Sleeping", "Focused", "Exercising", "Commuting", "Relaxing")


# --- State manager tests ---
class TestStateManager:
    @pytest.mark.asyncio
    async def test_handle_signal_with_rule_engine(self):
        from app.config import settings as real_settings
        from app.core.publisher import TelegramPublisher, WebSocketHub
        from app.core.state_manager import StateManager
        from app.core.schemas import Signal
        orig = real_settings.use_llm_state_inference
        try:
            real_settings.use_llm_state_inference = False
            ws_hub = WebSocketHub()
            tg_pub = TelegramPublisher("")
            manager = StateManager("zai", ws_hub, tg_pub)
            sig = Signal(timestamp=datetime.now(), bpm=70, steps_delta_10min=20, location_tag="Home")
            await manager.handle_signal(sig)
            assert manager.current is not None
            assert manager.current.state in ("Sleeping", "Focused", "Exercising", "Commuting", "Relaxing")
        finally:
            real_settings.use_llm_state_inference = orig

    @pytest.mark.asyncio
    async def test_handle_signal_with_llm_inference_fallback(self):
        from app.config import settings as real_settings
        from app.core.publisher import TelegramPublisher, WebSocketHub
        from app.core.state_manager import StateManager
        from app.core.schemas import Signal
        orig_key = real_settings.zai_api_key
        try:
            real_settings.zai_api_key = ""
            ws_hub = WebSocketHub()
            tg_pub = TelegramPublisher("")
            manager = StateManager("zai", ws_hub, tg_pub)
            sig = Signal(timestamp=datetime.now(), bpm=70, steps_delta_10min=20, location_tag="Home")
            await manager.handle_signal(sig)
            assert manager.current is not None
        finally:
            real_settings.zai_api_key = orig_key


# --- Integration: generator -> adapter -> state manager ---
class TestIntegration:
    @pytest.mark.asyncio
    async def test_full_flow_generator_to_trackpoint_to_signal_to_manager(self):
        from app.config import settings as real_settings
        from lib.generate_random_track import generate_trackpoints_stream
        from app.core.fitness_adapter import health_record_to_signal_and_context
        from app.core.publisher import TelegramPublisher, WebSocketHub
        from app.core.state_manager import StateManager
        orig_llm = real_settings.use_llm_state_inference
        orig_key = real_settings.zai_api_key
        try:
            real_settings.use_llm_state_inference = False
            real_settings.zai_api_key = ""
            stream = generate_trackpoints_stream(duration_minutes=1, seed=42)
            pts = [next(stream) for _ in range(5)]
            ws_hub = WebSocketHub()
            tg_pub = TelegramPublisher("")
            manager = StateManager("zai", ws_hub, tg_pub)
            for pt in pts:
                sig, _ = health_record_to_signal_and_context(pt)
                await manager.handle_signal(sig)
            assert manager.current is not None
            assert len(manager.memory.events) > 0
        finally:
            real_settings.use_llm_state_inference = orig_llm
            real_settings.zai_api_key = orig_key
