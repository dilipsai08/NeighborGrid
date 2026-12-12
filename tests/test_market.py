from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from config.loader import load_all
from graph.state import Ask, Bid, PriceBand, Trade
from market.double_auction import clear_double_auction
from market.pricing import (
    build_price_band,
    daily_trade_cap_kwh,
    marginal_slab_rate,
    tod_adjustment,
)
from market.settlement import (
    SQLiteLedger,
    extract_fee_schedule,
    settle_trades,
    summarize_settlement,
)
from run_stage3 import run_market_day


def test_marginal_slab_rate_matches_tgerc_config() -> None:
    tariffs = load_all()["tariffs"]
    assert marginal_slab_rate(40, tariffs) == pytest.approx(1.95)
    assert marginal_slab_rate(80, tariffs) == pytest.approx(3.10)
    assert marginal_slab_rate(140, tariffs) == pytest.approx(4.80)
    assert marginal_slab_rate(250, tariffs) == pytest.approx(7.70)
    assert marginal_slab_rate(500, tariffs) == pytest.approx(9.00)
    assert marginal_slab_rate(800, tariffs) == pytest.approx(10.00)
    with pytest.raises(ValueError):
        marginal_slab_rate(-1, tariffs)


def test_tod_adjustment_windows() -> None:
    tariffs = load_all()["tariffs"]
    # 00:00 -> neutral
    assert tod_adjustment(0, 15, tariffs) == (None, 0.0)
    # 07:00 -> peak (+1.50)
    assert tod_adjustment(28, 15, tariffs) == ("peak", pytest.approx(1.50))
    # 12:00 -> solar_hours (-0.50)
    assert tod_adjustment(48, 15, tariffs) == ("solar_hours", pytest.approx(-0.50))
    # 19:00 -> peak (+1.50)
    assert tod_adjustment(76, 15, tariffs) == ("peak", pytest.approx(1.50))


def test_build_price_band_and_daily_cap_are_config_driven() -> None:
    configs = load_all()
    tariffs, charges, scenario = configs["tariffs"], configs["charges"], configs["scenario"]
    band = build_price_band(scenario["households"], interval_t=48, tariffs=tariffs, charges=charges)

    assert band.floor_inr_per_kwh == pytest.approx(tariffs["surplus_export"]["rate_inr_per_kwh"])
    assert band.wheeling_inr_per_kwh == pytest.approx(charges["wheeling_charge"]["rate_inr_per_kwh"])
    assert band.platform_fee_inr_per_kwh == pytest.approx(
        charges["platform_transaction_fee"]["rate_inr_per_kwh"]
    )
    assert all(ceiling >= band.floor_inr_per_kwh for ceiling in band.ceiling_by_household.values())

    cap = daily_trade_cap_kwh(5.0, charges)
    expected = 5.0 * 24.0 * charges["daily_trade_cap"]["fraction_of_installed_capacity_cuf"]
    assert cap == pytest.approx(expected)


def _sample_band() -> PriceBand:
    return PriceBand(
        floor_inr_per_kwh=2.57,
        ceiling_by_household={"H01": 4.20, "H02": 5.00, "H03": 7.00, "H04": 8.00},
        wheeling_inr_per_kwh=1.01,
        platform_fee_inr_per_kwh=0.42,
    )


def test_double_auction_exact_partial_and_tie_breaking() -> None:
    band = _sample_band()
    bids = [
        Bid("H03", 1.0, 6.00),
        Bid("H04", 2.0, 6.00),  # same price as H03 -> H03 wins tie deterministically
    ]
    asks = [
        Ask("H02", 1.5, 4.00),
        Ask("H01", 1.5, 4.00),  # same price as H02 -> H01 wins tie deterministically
    ]
    result = clear_double_auction(bids, asks, band)
    assert not result.rejected_orders
    assert len(result.trades) == 3
    assert result.trades[0] == Trade("H03", "H01", 1.0, 5.00)
    assert result.trades[1] == Trade("H04", "H01", 0.5, 5.00)
    assert result.trades[2] == Trade("H04", "H02", 1.5, 5.00)
    assert not result.unmatched_bids
    assert not result.unmatched_asks


def test_double_auction_prevents_self_trade() -> None:
    band = _sample_band()
    bids = [Bid("H03", 1.0, 6.00)]
    asks = [Ask("H03", 1.0, 3.00)]
    result = clear_double_auction(bids, asks, band)
    assert not result.trades
    assert len(result.unmatched_bids) == 1
    assert len(result.unmatched_asks) == 1


def test_double_auction_no_deal_and_band_rejections() -> None:
    band = _sample_band()

    # Empty sides
    assert clear_double_auction([], [Ask("H01", 1.0, 3.00)], band).trades == []
    assert clear_double_auction([Bid("H03", 1.0, 5.00)], [], band).trades == []

    # Spread mismatch (highest bid < lowest ask)
    mismatch = clear_double_auction(
        [Bid("H03", 1.0, 4.00)],
        [Ask("H01", 1.0, 5.00)],
        band,
    )
    assert not mismatch.trades
    assert len(mismatch.unmatched_bids) == 1
    assert len(mismatch.unmatched_asks) == 1

    # Out-of-band orders rejected
    rejected = clear_double_auction(
        [Bid("H01", 1.0, 5.00), Bid("H99", 1.0, 4.00)],
        [Ask("H02", 1.0, 2.00)],
        band,
    )
    assert not rejected.trades
    assert len(rejected.rejected_orders) == 3


def test_settlement_accounting_identity_and_fee_split() -> None:
    charges = load_all()["charges"]
    fees = extract_fee_schedule(charges)
    trades = [
        Trade("H08", "H09", 2.0, 5.50),
        Trade("H10", "H07", 1.5, 6.00),
    ]
    entries = settle_trades(interval=48, trades=trades, charges=charges)
    summary = summarize_settlement(entries)

    assert summary["trade_count"] == 2
    assert summary["total_quantity_kwh"] == pytest.approx(3.5)
    expected_fees = 3.5 * fees.total_fee_inr_per_kwh
    assert summary["total_fees_inr"] == pytest.approx(expected_fees)
    assert (
        summary["total_buyer_charge_inr"] - summary["total_seller_credit_inr"]
        == pytest.approx(expected_fees)
    )


def test_sqlite_ledger_is_append_only_and_stores_disclaimer(tmp_path: Path) -> None:
    configs = load_all()
    charges = configs["charges"]
    scenario = configs["scenario"]
    db_path = tmp_path / "ledger.sqlite"

    entries = settle_trades(
        interval=48,
        trades=[Trade("H08", "H09", 1.0, 5.00)],
        charges=charges,
    )

    with SQLiteLedger(db_path) as ledger:
        ledger.record_metadata(scenario["seed"], scenario["clock"]["replay_date"], charges)
        ledger.append(entries, iteration=0, status="settled")

        assert ledger.count() == 1
        assert ledger.read_interval(48) == entries
        meta = ledger.get_metadata()
        assert meta[0]["charges_status"] == "simulation_assumption"
        assert "Telangana" in meta[0]["legal_disclaimer"]

        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            ledger._conn.execute("UPDATE ledger_entries SET status = 'tampered'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            ledger._conn.execute("DELETE FROM ledger_entries")


def test_run_market_day_is_deterministic(tmp_path: Path) -> None:
    run1 = run_market_day(tmp_path / "run1.sqlite", weather_mode="sunny")
    run2 = run_market_day(tmp_path / "run2.sqlite", weather_mode="sunny")
    assert run1["traded_intervals"] > 0
    assert run1["no_deal_intervals"] > 0
    assert run1["summary"] == run2["summary"]
    assert run1["ledger_rows"] == run2["ledger_rows"]
