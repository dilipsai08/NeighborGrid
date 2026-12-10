from dataclasses import asdict

import pytest

from graph.state import Ask, Bid, GridCheck, GridState, HouseholdConstraints, HouseholdState, Trade


def household() -> HouseholdState:
    return HouseholdState(
        id="H01", bus="BUS_H01", monthly_units_kwh=200, pv_capacity_kw=2,
        battery_capacity_kwh=0, meter_type="net_metering",
        constraints=HouseholdConstraints(6.0, 2.57),
    )


def test_state_accepts_interval_boundaries() -> None:
    homes = {"H01": household()}
    assert GridState(t=0, households=homes).t == 0
    assert GridState(t=95, households=homes, iteration=2).iteration == 2


def test_state_rejects_invalid_interval_or_iteration() -> None:
    homes = {"H01": household()}
    with pytest.raises(ValueError, match="0..95"):
        GridState(t=96, households=homes)
    with pytest.raises(ValueError, match="0..2"):
        GridState(t=0, households=homes, iteration=3)


def test_orders_and_trades_require_positive_values() -> None:
    with pytest.raises(ValueError, match="positive"):
        Bid("H01", 0, 5)
    with pytest.raises(ValueError, match="positive"):
        Ask("H01", 1, 0)
    with pytest.raises(ValueError, match="itself"):
        Trade("H01", "H01", 1, 5)


def test_state_is_serializable() -> None:
    state = GridState(t=4, households={"H01": household()}, grid_check=GridCheck(ok=True))
    assert state.to_dict()["households"]["H01"]["id"] == "H01"
    assert asdict(state)["grid_check"]["ok"] is True
