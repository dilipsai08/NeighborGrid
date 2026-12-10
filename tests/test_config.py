from copy import deepcopy

import pytest

from config.loader import load_all, validate_charges, validate_scenario


def test_all_stage_one_configuration_loads() -> None:
    configuration = load_all()
    assert configuration["scenario"]["clock"]["intervals_per_day"] == 96
    assert len(configuration["scenario"]["households"]) == 10


def test_clock_covers_one_day() -> None:
    scenario = load_all()["scenario"]
    scenario["clock"]["intervals_per_day"] = 95
    with pytest.raises(ValueError, match="one day"):
        validate_scenario(scenario)


def test_duplicate_household_ids_are_rejected() -> None:
    scenario = deepcopy(load_all()["scenario"])
    scenario["households"][1]["id"] = scenario["households"][0]["id"]
    with pytest.raises(ValueError, match="unique"):
        validate_scenario(scenario)


def test_negative_pv_capacity_is_rejected() -> None:
    scenario = deepcopy(load_all()["scenario"])
    scenario["households"][0]["pv_capacity_kw"] = -0.1
    with pytest.raises(ValueError, match="negative"):
        validate_scenario(scenario)


def test_charges_must_be_assumptions() -> None:
    charges = deepcopy(load_all()["charges"])
    charges["wheeling_charge"]["status"] = "regulatory"
    with pytest.raises(ValueError, match="simulation_assumption"):
        validate_charges(charges)
