"""Focused tests for Stage 5 evaluation metrics, baselines, and scenarios."""

from __future__ import annotations

import pytest

from eval.baselines import evaluate_day
from eval.metrics import gini_coefficient, low_slab_beneficiaries, solar_self_consumption_pct
from eval.scenarios import evaluate_scenarios
from graph.state import GridCheck


def test_gini_coefficient_bounds_and_cases() -> None:
    assert gini_coefficient([]) == 0.0
    assert gini_coefficient([0.0, 0.0, 0.0]) == 0.0
    assert gini_coefficient([10.0, 10.0, 10.0, 10.0]) == 0.0
    unequal = gini_coefficient([0.0, 0.0, 0.0, 100.0])
    assert 0.7 < unequal <= 1.0


def test_self_consumption_and_low_slab_helpers() -> None:
    assert solar_self_consumption_pct(0.0, 10.0, 10.0) == 0.0
    assert solar_self_consumption_pct(20.0, 30.0, 15.0) == pytest.approx(75.0)

    benefiting, total = low_slab_beneficiaries(
        savings_by_household={"H01": 0.0, "H02": 1.25, "H10": 10.0},
        monthly_units_by_household={"H01": 140.0, "H02": 180.0, "H10": 780.0},
    )
    assert (benefiting, total) == (1, 2)


def test_evaluate_day_ordering_and_determinism() -> None:
    safe_checker = lambda *args, **kwargs: GridCheck(
        ok=True, max_voltage_pu=1.003, max_loading_percent=2.8
    )
    run_a = evaluate_day(weather_mode="sunny", guardian_checker=safe_checker)
    run_b = evaluate_day(weather_mode="sunny", guardian_checker=safe_checker)
    assert [r.to_dict() for r in run_a] == [r.to_dict() for r in run_b]

    by_name = {r.name: r for r in run_a}
    assert set(by_name) == {"net_metering", "gross_metering", "p2p_unguarded", "p2p_guarded"}
    # Gross metering bills all consumption at retail and exports at ₹2.57, so bill >= net metering
    assert by_name["gross_metering"].community_bill_inr >= by_name["net_metering"].community_bill_inr
    # Safe day: guarded and unguarded P2P match identically
    assert by_name["p2p_guarded"].traded_kwh == by_name["p2p_unguarded"].traded_kwh
    assert by_name["p2p_guarded"].traded_kwh > 0.0
    assert by_name["p2p_guarded"].violations_observed == 0


def test_evaluate_day_guarded_blocks_unsafe_trades() -> None:
    unsafe_checker = lambda *args, **kwargs: GridCheck(
        ok=False,
        violations=["Forced overvoltage"],
        max_voltage_pu=1.08,
        max_loading_percent=92.0,
    )
    results = evaluate_day(weather_mode="high_solar", guardian_checker=unsafe_checker)
    by_name = {r.name: r for r in results}

    assert by_name["p2p_unguarded"].traded_kwh > 0.0
    assert by_name["p2p_unguarded"].violations_observed == 96
    assert by_name["p2p_guarded"].traded_kwh == 0.0
    assert by_name["p2p_guarded"].violations_prevented == 96


def test_evaluate_scenarios_subset() -> None:
    safe_checker = lambda *args, **kwargs: GridCheck(
        ok=True, max_voltage_pu=1.001, max_loading_percent=1.5
    )
    results = evaluate_scenarios(weather_modes=("sunny", "cloudy"), guardian_checker=safe_checker)
    assert set(results) == {"sunny", "cloudy"}
    sunny_pv = {r.name: r for r in results["sunny"]}["p2p_guarded"].traded_kwh
    cloudy_pv = {r.name: r for r in results["cloudy"]}["p2p_guarded"].traded_kwh
    assert sunny_pv >= cloudy_pv
