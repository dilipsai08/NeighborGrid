"""Integration tests for Stage 4 guarded workflow and Guardian re-clear loop."""

from __future__ import annotations

import pytest

from agents import GridGuardian, HouseholdAgent, MarketOperator, PolicyTariffAgent
from config.loader import load_all
from graph.state import GridCheck, HouseholdConstraints, HouseholdState
from graph.workflow import run_day, run_interval
from market.settlement import SQLiteLedger


def _pair_households() -> dict[str, HouseholdState]:
    return {
        "H09": HouseholdState(
            id="H09",
            bus="BUS_H09",
            monthly_units_kwh=620.0,
            pv_capacity_kw=6.0,
            battery_capacity_kwh=10.0,
            meter_type="net_metering",
            constraints=HouseholdConstraints(max_buy_inr_per_kwh=8.5, min_sell_inr_per_kwh=2.57),
            load_kw=1.0,
            pv_kw=5.0,
        ),
        "H10": HouseholdState(
            id="H10",
            bus="BUS_H10",
            monthly_units_kwh=780.0,
            pv_capacity_kw=0.0,
            battery_capacity_kwh=0.0,
            meter_type="net_metering",
            constraints=HouseholdConstraints(max_buy_inr_per_kwh=8.7, min_sell_inr_per_kwh=2.57),
            load_kw=5.0,
            pv_kw=0.0,
        ),
    }


def test_workflow_reclear_then_approve() -> None:
    cfg = load_all()
    policy = PolicyTariffAgent(cfg)
    household_agent = HouseholdAgent()
    operator = MarketOperator(cfg["charges"])

    calls = {"count": 0}

    def flaky_checker(*args, **kwargs) -> GridCheck:
        calls["count"] += 1
        if calls["count"] == 1:
            return GridCheck(ok=False, violations=["Overvoltage at H09"], max_voltage_pu=1.06, max_loading_percent=65.0)
        return GridCheck(ok=True, max_voltage_pu=1.02, max_loading_percent=40.0)

    guardian = GridGuardian(cfg["scenario"]["households"], checker=flaky_checker)
    caps = {"H09": 10.0, "H10": 0.0}

    with SQLiteLedger(":memory:") as ledger:
        state, report = run_interval(
            t=48,
            households=_pair_households(),
            policy_agent=policy,
            household_agent=household_agent,
            operator=operator,
            guardian=guardian,
            remaining_daily_caps=caps,
            ledger=ledger,
        )
        assert calls["count"] == 2
        assert report.outcome == "settled"
        assert report.recleared is True
        assert report.iterations_used == 2
        # Original surplus was (5.0 - 1.0) * 0.25 = 1.0 kWh; curtailed once by 0.5 => 0.5 kWh
        assert report.traded_kwh == pytest.approx(0.5)
        assert ledger.count() == 1
        assert state.ledger[0].trade.quantity_kwh == pytest.approx(0.5)


def test_workflow_respects_max_iteration_cap_and_settles_nothing() -> None:
    cfg = load_all()
    policy = PolicyTariffAgent(cfg)
    household_agent = HouseholdAgent()
    operator = MarketOperator(cfg["charges"])

    calls = {"count": 0}

    def always_unsafe(*args, **kwargs) -> GridCheck:
        calls["count"] += 1
        return GridCheck(
            ok=False,
            violations=["Persistent overvoltage at H09"],
            max_voltage_pu=1.08,
            max_loading_percent=95.0,
        )

    guardian = GridGuardian(cfg["scenario"]["households"], checker=always_unsafe)
    caps = {"H09": 10.0, "H10": 0.0}

    with SQLiteLedger(":memory:") as ledger:
        state, report = run_interval(
            t=48,
            households=_pair_households(),
            policy_agent=policy,
            household_agent=household_agent,
            operator=operator,
            guardian=guardian,
            remaining_daily_caps=caps,
            ledger=ledger,
        )
        assert calls["count"] == 3  # iterations 0, 1, 2
        assert report.outcome == "rejected"
        assert report.recleared is True
        assert report.iterations_used == 3
        assert report.traded_kwh == 0.0
        assert state.trades == []
        assert ledger.count() == 0


def test_run_day_is_deterministic_and_uses_only_approved_trades() -> None:
    safe_checker = lambda *args, **kwargs: GridCheck(
        ok=True, max_voltage_pu=1.003, max_loading_percent=2.5
    )
    run_a = run_day(weather_mode="sunny", guardian_checker=safe_checker)
    run_b = run_day(weather_mode="sunny", guardian_checker=safe_checker)
    assert run_a.ledger_summary == run_b.ledger_summary
    assert run_a.intervals_settled == run_b.intervals_settled
    assert run_a.intervals_rejected == 0
    assert run_a.ledger_summary["trade_count"] > 0

    # Force unsafe day: ledger must remain completely empty.
    unsafe_checker = lambda *args, **kwargs: GridCheck(
        ok=False, violations=["Forced stress violation"], max_voltage_pu=1.09, max_loading_percent=99.0
    )
    unsafe_run = run_day(weather_mode="sunny", guardian_checker=unsafe_checker)
    assert unsafe_run.ledger_summary["trade_count"] == 0
    assert unsafe_run.intervals_settled == 0
    assert unsafe_run.intervals_rejected == 96
