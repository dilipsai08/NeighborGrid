"""Focused tests for Stage 2 solar, load, and pandapower network modules."""

from __future__ import annotations

import pytest

from config.loader import load_all
from sim.load import generate_load_profiles
from sim.network import check_grid
from sim.solar import generate_solar_profiles


def test_solar_profiles_are_deterministic_and_bounded() -> None:
    scenario = load_all()["scenario"]
    run_a = generate_solar_profiles(scenario, weather_mode="sunny")
    run_b = generate_solar_profiles(scenario, weather_mode="sunny")
    assert run_a == run_b

    for household in scenario["households"]:
        series = run_a[household["id"]]
        assert len(series) == 96
        assert all(val >= 0.0 for val in series)
        # Midnight interval (00:00) must have zero solar output
        assert series[0] == 0.0
        if household["pv_capacity_kw"] == 0.0:
            assert all(val == 0.0 for val in series)


def test_solar_weather_modes_and_validation() -> None:
    scenario = load_all()["scenario"]
    sunny = generate_solar_profiles(scenario, weather_mode="sunny")
    cloudy = generate_solar_profiles(scenario, weather_mode="cloudy")
    assert sum(cloudy["H09"]) < sum(sunny["H09"])

    with pytest.raises(ValueError):
        generate_solar_profiles(scenario, weather_mode="hailstorm")


def test_load_profiles_match_monthly_slabs_and_are_deterministic() -> None:
    scenario = load_all()["scenario"]
    run_a = generate_load_profiles(scenario)
    run_b = generate_load_profiles(scenario)
    assert run_a == run_b

    interval_hours = scenario["clock"]["interval_minutes"] / 60.0
    for household in scenario["households"]:
        series = run_a[household["id"]]
        assert len(series) == 96
        assert all(val > 0.0 for val in series)
        est_monthly_kwh = sum(series) * interval_hours * 30.0
        assert est_monthly_kwh == pytest.approx(household["monthly_units_kwh"], abs=0.5)


def test_network_baseline_passes_and_stress_triggers_violations() -> None:
    scenario = load_all()["scenario"]
    households = scenario["households"]
    solar = generate_solar_profiles(scenario, weather_mode="sunny")
    load = generate_load_profiles(scenario)

    # Interval 48 = 12:00 noon
    noon_net_load = {h["id"]: load[h["id"]][48] - solar[h["id"]][48] for h in households}
    baseline = check_grid(noon_net_load, households)
    assert baseline.ok is True
    assert baseline.violations == []
    assert baseline.max_voltage_pu is not None
    assert baseline.max_loading_percent is not None

    # Extreme simultaneous solar export should violate voltage or thermal limits
    stress_net_load = {h["id"]: -50.0 for h in households}
    stress = check_grid(stress_net_load, households)
    assert stress.ok is False
    assert len(stress.violations) > 0
