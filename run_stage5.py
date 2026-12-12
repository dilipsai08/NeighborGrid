"""Run Stage 5 evaluation baselines and scenarios for NeighborGrid."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform

from eval.scenarios import DEFAULT_SCENARIOS, evaluate_scenarios


def _format_table(results: list) -> str:
    header = (
        f"{'Case':<16} {'Bill (INR)':>11} {'Save vs NM':>11} "
        f"{'Traded kWh':>11} {'Fees':>8} {'SelfCon%':>9} "
        f"{'Gini':>6} {'Viol':>5}"
    )
    sep = "-" * len(header)
    lines = [header, sep]
    for r in results:
        lines.append(
            f"{r.name:<16} {r.community_bill_inr:>11.2f} {r.savings_vs_net_inr:>11.2f} "
            f"{r.traded_kwh:>11.3f} {r.fees_inr:>8.2f} {r.self_consumption_pct:>8.1f}% "
            f"{r.gini_savings:>6.3f} {r.violations_observed:>5}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NeighborGrid Stage 5 evaluation.")
    parser.add_argument(
        "--weather",
        default="all",
        choices=("all", *DEFAULT_SCENARIOS),
        help="Weather scenario to evaluate (default: all).",
    )
    parser.add_argument(
        "--json",
        dest="json_path",
        default=None,
        help="Optional output path to save structured evaluation results as JSON.",
    )
    args = parser.parse_args()

    modes = DEFAULT_SCENARIOS if args.weather == "all" else (args.weather,)
    all_results = evaluate_scenarios(weather_modes=modes)

    print("NeighborGrid Stage 5 evaluation completed.")
    print(f"Python: {platform.python_version()}")
    for mode, results in all_results.items():
        print(f"\n=== Scenario: {mode} ===")
        print(_format_table(results))

    if args.json_path:
        out_path = Path(args.json_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {mode: [r.to_dict() for r in rows] for mode, rows in all_results.items()}
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nSaved JSON report to {out_path}")


if __name__ == "__main__":
    main()
