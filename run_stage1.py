"""Run the Stage 1 NeighborGrid foundation in any Python environment."""

from __future__ import annotations

from pathlib import Path
import platform

from config.loader import load_all
from graph.state import GridState, HouseholdConstraints, HouseholdState


def main() -> None:
    project_root = Path(__file__).resolve().parent
    configuration = load_all()
    scenario = configuration["scenario"]
    first = scenario["households"][0]

    household = HouseholdState(
        id=first["id"],
        bus=first["bus"],
        monthly_units_kwh=first["monthly_units_kwh"],
        pv_capacity_kw=first["pv_capacity_kw"],
        battery_capacity_kwh=first["battery_capacity_kwh"],
        meter_type=first["meter_type"],
        constraints=HouseholdConstraints(**first["constraints"]),
    )
    state = GridState(t=0, households={household.id: household})

    print("NeighborGrid Stage 1 foundation loaded successfully.")
    print(f"Python: {platform.python_version()}")
    print(f"Project root: {project_root}")
    print(f"Scenario seed: {scenario['seed']}")
    print(f"Households: {len(scenario['households'])}")
    print(f"Intervals per day: {scenario['clock']['intervals_per_day']}")
    print(f"Sample state interval: {state.t}")


if __name__ == "__main__":
    main()
