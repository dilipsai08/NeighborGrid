"""Run the Stage 4 deterministic four-agent guarded NeighborGrid workflow."""

from __future__ import annotations

import argparse
from pathlib import Path
import platform

from graph.workflow import run_day


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NeighborGrid Stage 4 daily workflow.")
    parser.add_argument(
        "--weather",
        default="sunny",
        choices=("sunny", "cloudy", "high_solar"),
        help="Weather mode for pvlib solar generation.",
    )
    parser.add_argument(
        "--db",
        default=":memory:",
        help="SQLite ledger path (defaults to in-memory database).",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent
    report = run_day(weather_mode=args.weather, db_path=args.db)
    summary = report.ledger_summary

    print("NeighborGrid Stage 4 guarded workflow completed.")
    print(f"Python: {platform.python_version()}")
    print(f"Project root: {project_root}")
    print(f"Weather: {report.weather_mode} | Seed: {report.seed} | Intervals: {report.intervals_total}")
    print(
        f"Intervals -> settled: {report.intervals_settled}, "
        f"re-cleared: {report.intervals_recleared}, "
        f"rejected: {report.intervals_rejected}, "
        f"no-deal: {report.intervals_no_deal}"
    )
    print(
        f"Ledger -> trades: {summary['trade_count']}, "
        f"traded: {summary['total_quantity_kwh']:.3f} kWh, "
        f"weighted avg: INR {summary['weighted_avg_price_inr_per_kwh']:.2f}/kWh, "
        f"fees: INR {summary['total_fees_inr']:.2f}"
    )
    print(
        f"Grid -> max voltage: {report.max_voltage_pu:.4f} pu, "
        f"max loading: {report.max_loading_percent:.2f}%, "
        f"violation intervals: {report.violation_intervals}"
    )
    print(f"Disclaimer: {report.legal_disclaimer}")


if __name__ == "__main__":
    main()
