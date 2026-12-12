"""FastAPI endpoint tests for Stage 7 (offline, zero API keys)."""

from __future__ import annotations

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402


client = TestClient(app)


def test_health_and_config_endpoints() -> None:
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert "Telangana" in body["legal_disclaimer"]

    cfg = client.get("/config")
    assert cfg.status_code == 200
    data = cfg.json()
    assert data["household_count"] == 10
    assert data["intervals_per_day"] == 96
    assert data["surplus_export_rate_inr_per_kwh"] == pytest.approx(2.57)


def test_policy_ask_and_preferences_endpoints() -> None:
    ask = client.post(
        "/policy/ask",
        json={"question": "What is the surplus export rate and wheeling fee?", "use_llm": False},
    )
    assert ask.status_code == 200
    payload = ask.json()
    assert payload["validation"]["ok"] is True
    assert payload["citations"]
    assert payload["attempts"] >= 1

    pref = client.post(
        "/household/preferences",
        json={
            "text": "Buy only below INR 6.30 and never sell below INR 3.30",
            "use_llm": False,
        },
    )
    assert pref.status_code == 200
    p = pref.json()
    assert p["max_buy_inr_per_kwh"] == pytest.approx(6.30)
    assert p["min_sell_inr_per_kwh"] == pytest.approx(3.30)


def test_simulate_endpoint_runs_full_day() -> None:
    resp = client.post("/simulate", json={"weather_mode": "sunny"})
    assert resp.status_code == 200
    sim = resp.json()
    assert sim["intervals_total"] == 96
    assert sim["ledger_summary"]["trade_count"] > 0
    assert sim["violation_intervals"] == 0
    assert len(sim["intervals"]) == 96
