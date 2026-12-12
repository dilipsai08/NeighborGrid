"""Run the Stage 3 NeighborGrid market clearing and append-only settlement sweep."""

from __future__ import annotations

import argparse
from pathlib import Path
import platform
import tempfile

from config.loader import load_all
from graph.state import Ask, Bid
from market.double_auction import clear_double_auction
from market.pricing import build_price_band, daily_trade_cap_kwh
from market.settlement import SQLiteLedger, settle_trades
from sim.load import generate_load_profiles
from sim.solar import generate_solar_profiles


def run_market_day(
    ledger_path: Path | str,
    weather_mode: str = "sunny",
) -> dict[str, object]:
    """Run a deterministic 96-interval market sweep and write to an append-only ledger."""
    configs = load_all()
    tariffs = configs["tariffs"]
    charges = configs["charges"]
    scenario = configs["scenario"]

    households = scenario["households"]
    interval_minutes = int(scenario["clock"]["interval_minutes"])
    intervals = int(scenario["clock"]["intervals_per_day"])
    interval_hours = interval_minutes / 60.0

    solar = generate_solar_profiles(scenario, weather_mode=weather_mode)
    load = generate_load_profiles(scenario)

    remaining_cap = {
        h["id"]: daily_trade_cap_kwh(float(h["pv_capacity_kw"]), charges)
        for h in households
    }

    traded_intervals = 0
    no_deal_intervals = 0
    rejected_count = 0

    with SQLiteLedger(ledger_path) as ledger:
        ledger.record_metadata(
            seed=int(scenario["seed"]),
            replay_date=str(scenario["clock"]["replay_date"]),
            charges=charges,
        )

        for t in range(intervals):
            price_band = build_price_band(
                households=households,
                interval_t=t,
                tariffs=tariffs,
                charges=charges,
                interval_minutes=interval_minutes,
            )

            bids: list[Bid] = []
            asks: list[Ask] = []
            for h in households:
                hid = str(h["id"])
                net_kwh = (load[hid][t] - solar[hid][t]) * interval_hours
                if net_kwh > 1e-6:
                    # Simple deterministic buyer bid at household ceiling (placeholder before Stage 4).
                    bid_price = price_band.ceiling_by_household[hid]
                    bids.append(
                        Bid(
                            household_id=hid,
                            quantity_kwh=round(net_kwh, 6),
                            price_inr_per_kwh=bid_price,
                        )
                    )
                elif net_kwh < -1e-6:
                    surplus_kwh = min(-net_kwh, remaining_cap[hid])
                    if surplus_kwh > 1e-6:
                        # Simple deterministic seller ask anchored to owner min_sell / floor.
                        owner_min = float(h.get("constraints", {}).get("min_sell_inr_per_kwh", 0.0))
                        ask_price = max(price_band.floor_inr_per_kwh, owner_min)
                        asks.append(
                            Ask(
                                household_id=hid,
                                quantity_kwh=round(surplus_kwh, 6),
                                price_inr_per_kwh=ask_price,
                            )
                        )

            result = clear_double_auction(bids, asks, price_band)
            rejected_count += len(result.rejected_orders)

            if result.trades:
                traded_intervals += 1
                for trade in result.trades:
                    remaining_cap[trade.seller_id] = max(
                        0.0, remaining_cap[trade.seller_id] - trade.quantity_kwh
                    )
                entries = settle_trades(interval=t, trades=result.trades, charges=charges)
                ledger.append(entries, iteration=0, status="settled")
            else:
                no_deal_intervals += 1

        summary = ledger.summary()
        row_count = ledger.count()

    return {
        "seed": scenario["seed"],
        "replay_date": scenario["clock"]["replay_date"],
        "weather_mode": weather_mode,
        "charges_status": charges["metadata"]["status"],
        "legal_disclaimer": charges["metadata"]["legal_disclaimer"],
        "intervals": intervals,
        "traded_intervals": traded_intervals,
        "no_deal_intervals": no_deal_intervals,
        "rejected_orders": rejected_count,
        "ledger_rows": row_count,
        "ledger_path": str(ledger_path),
        "summary": summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Stage 3 NeighborGrid market simulation.")
    parser.add_argument(
        "--ledger-path",
        type=Path,
        default=None,
        help="Optional output SQLite path (defaults to a temporary file).",
    )
    parser.add_argument(
        "--weather-mode",
        choices=("sunny", "cloudy", "high_solar"),
        default="sunny",
        help="Weather mode passed to Stage 2 solar generator.",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent
    if args.ledger_path is not None:
        report = run_market_day(args.ledger_path, weather_mode=args.weather_mode)
    else:
        with tempfile.TemporaryDirectory() as tmpdir:
            report = run_market_day(
                Path(tmpdir) / "neighborgrid_stage3.sqlite",
                weather_mode=args.weather_mode,
            )

    summary = report["summary"]
    assert isinstance(summary, dict)
    print("NeighborGrid Stage 3 market simulation completed.")
    print(f"Python: {platform.python_version()}")
    print(f"Project root: {project_root}")
    print(
        f"Seed: {report['seed']} | Date: {report['replay_date']} | "
        f"Weather: {report['weather_mode']}"
    )
    print(f"Charges status: {report['charges_status']} (NOT active Telangana P2P law)")
    print(
        f"Intervals: {report['intervals']} | Traded: {report['traded_intervals']} | "
        f"No-deal: {report['no_deal_intervals']} | Rejected orders: {report['rejected_orders']}"
    )
    print(
        f"Trades: {summary['trade_count']} | Volume: {summary['total_quantity_kwh']:.3f} kWh | "
        f"Weighted avg price: INR {summary['weighted_avg_price_inr_per_kwh']:.2f}/kWh"
    )
    print(
        f"Buyer charges: INR {summary['total_buyer_charge_inr']:.2f} | "
        f"Seller credits: INR {summary['total_seller_credit_inr']:.2f} | "
        f"Total fees: INR {summary['total_fees_inr']:.2f}"
    )
    print(f"Ledger rows verified: {report['ledger_rows']}")


if __name__ == "__main__":
    main()
