"""Run the Stage 2 NeighborGrid simulation and physical network checks."""

from __future__ import annotations

from pathlib import Path
import platform

from config.loader import load_all
from sim.load import generate_load_profiles
from sim.network import check_grid
from sim.solar import generate_solar_profiles


def main() -> None:
    project_root = Path(__file__).resolve().parent
    scenario = load_all()["scenario"]
    households = scenario["households"]
    intervals = int(scenario["clock"]["intervals_per_day"])

    solar = generate_solar_profiles(scenario, weather_mode="sunny")
    load = generate_load_profiles(scenario)

    peak_pv = max(sum(solar[h["id"]][t] for h in households) for t in range(intervals))
    peak_load = max(sum(load[h["id"]][t] for h in households) for t in range(intervals))

    max_v = 0.0
    max_loading = 0.0
    violation_intervals = 0
    for t in range(intervals):
        net_load_kw = {h["id"]: load[h["id"]][t] - solar[h["id"]][t] for h in households}
        check = check_grid(net_load_kw, households)
        if check.max_voltage_pu is not None:
            max_v = max(max_v, check.max_voltage_pu)
        if check.max_loading_percent is not None:
            max_loading = max(max_loading, check.max_loading_percent)
        if not check.ok:
            violation_intervals += 1

    stress_net_load = {h["id"]: -50.0 for h in households}
    stress_check = check_grid(stress_net_load, households)

    print("NeighborGrid Stage 2 simulation completed.")
    print(f"Python: {platform.python_version()}")
    print(f"Project root: {project_root}")
    print(f"Seed: {scenario['seed']} | Intervals: {intervals} | Households: {len(households)}")
    print(f"Community peak PV: {peak_pv:.2f} kW | Peak load: {peak_load:.2f} kW")
    print(
        f"Baseline 96-step sweep -> max voltage: {max_v:.4f} pu, "
        f"max loading: {max_loading:.2f}%, violation intervals: {violation_intervals}"
    )
    print(
        f"Stress test (-50 kW/home) -> ok={stress_check.ok}, "
        f"max_v={stress_check.max_voltage_pu}, "
        f"max_loading={stress_check.max_loading_percent}%, "
        f"violations={len(stress_check.violations)}"
    )


if __name__ == "__main__":
    main()
