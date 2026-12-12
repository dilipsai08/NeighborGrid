"""Unit tests for Stage 4 deterministic agents."""

from __future__ import annotations

from copy import deepcopy

import pytest

from agents import GridGuardian, HouseholdAgent, MarketOperator, PolicyTariffAgent
from config.loader import load_all
from graph.state import Ask, Bid, GridCheck, HouseholdConstraints, HouseholdState, Trade
from market.settlement import SQLiteLedger


def _make_household(
    hid: str,
    load_kw: float,
    pv_kw: float,
    max_buy: float = 7.5,
    min_sell: float = 2.57,
) -> HouseholdState:
    return HouseholdState(
        id=hid,
        bus=f"BUS_{hid}",
        monthly_units_kwh=400.0,
        pv_capacity_kw=4.0,
        battery_capacity_kwh=0.0,
        meter_type="net_metering",
        constraints=HouseholdConstraints(max_buy_inr_per_kwh=max_buy, min_sell_inr_per_kwh=min_sell),
        load_kw=load_kw,
        pv_kw=pv_kw,
    )


def test_policy_agent_validates_config_and_assumptions() -> None:
    policy = PolicyTariffAgent()
    band = policy.get_price_band(48)
    assert band.floor_inr_per_kwh > 0
    assert "H01" in band.ceiling_by_household
    assert "Telangana" in policy.explain_policy(48)

    bad_cfg = deepcopy(load_all())
    bad_cfg["charges"]["wheeling_charge"]["status"] = "regulatory"
    with pytest.raises(ValueError, match="simulation_assumption"):
        PolicyTariffAgent(configuration=bad_cfg)


def test_household_agent_buyer_seller_and_no_order() -> None:
    policy = PolicyTariffAgent()
    band = policy.get_price_band(48)
    agent = HouseholdAgent()

    buyer = _make_household("H10", load_kw=4.0, pv_kw=1.0, max_buy=7.0)
    order_buy = agent.submit_order(buyer, band, interval_hours=0.25)
    assert isinstance(order_buy, Bid)
    assert order_buy.quantity_kwh == pytest.approx(0.75)
    assert order_buy.price_inr_per_kwh <= band.ceiling_by_household["H10"]

    seller = _make_household("H09", load_kw=1.0, pv_kw=5.0, min_sell=2.8)
    order_sell = agent.submit_order(seller, band, interval_hours=0.25, remaining_daily_cap_kwh=0.5)
    assert isinstance(order_sell, Ask)
    assert order_sell.quantity_kwh == pytest.approx(0.5)
    assert order_sell.price_inr_per_kwh == pytest.approx(2.8)

    balanced = _make_household("H01", load_kw=2.0, pv_kw=2.0)
    assert agent.submit_order(balanced, band, interval_hours=0.25) is None


def test_operator_enforces_daily_cap_and_defers_settlement() -> None:
    cfg = load_all()
    policy = PolicyTariffAgent(cfg)
    band = policy.get_price_band(48)
    operator = MarketOperator(cfg["charges"])

    bids = [Bid("H10", quantity_kwh=1.0, price_inr_per_kwh=6.5)]
    asks = [
        Ask("H09", quantity_kwh=1.0, price_inr_per_kwh=3.0),
        Ask("H07", quantity_kwh=1.0, price_inr_per_kwh=3.0),
    ]
    with SQLiteLedger(":memory:") as ledger:
        result = operator.clear(
            bids,
            asks,
            band,
            remaining_seller_caps={"H09": 0.4, "H07": 0.0},
        )
        assert ledger.count() == 0
        assert len(result.trades) == 1
        assert result.trades[0].quantity_kwh == pytest.approx(0.4)
        assert any(r.reason == "daily seller cap exhausted" for r in result.rejected_orders)

        operator.settle(48, result.trades, ledger=ledger, iteration=0)
        assert ledger.count() == 1


def test_guardian_approves_curtails_and_rejects() -> None:
    households = load_all()["scenario"]["households"]
    trade = Trade("H10", "H09", quantity_kwh=1.0, price_inr_per_kwh=5.0)

    safe_guardian = GridGuardian(
        households,
        checker=lambda *args, **kwargs: GridCheck(ok=True, max_voltage_pu=1.01, max_loading_percent=12.0),
    )
    ok_dec = safe_guardian.evaluate({"H10": 1.0, "H09": -1.0}, [trade], iteration=0)
    assert ok_dec.grid_check.ok is True
    assert len(ok_dec.approved_trades) == 1

    unsafe_guardian = GridGuardian(
        households,
        checker=lambda *args, **kwargs: GridCheck(
            ok=False,
            violations=["Overvoltage at H09: 1.0700 pu > 1.05 pu"],
            max_voltage_pu=1.07,
            max_loading_percent=80.0,
        ),
    )
    curtail_dec = unsafe_guardian.evaluate({"H10": 1.0, "H09": -50.0}, [trade], iteration=0)
    assert curtail_dec.approved_trades == []
    assert len(curtail_dec.curtailed_trades) == 1
    assert curtail_dec.curtailed_trades[0].curtailed_quantity_kwh == pytest.approx(0.5)

    reject_dec = unsafe_guardian.evaluate({"H10": 1.0, "H09": -50.0}, [trade], iteration=2)
    assert reject_dec.approved_trades == []
    assert len(reject_dec.rejected_trades) == 1
