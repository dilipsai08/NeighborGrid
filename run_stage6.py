"""Run Stage 6 Agentic RAG demo, owner preference parser, and LangGraph workflow."""

from __future__ import annotations

import argparse

from agents import GridGuardian, HouseholdAgent, MarketOperator, PolicyTariffAgent
from agents.household import parse_owner_preferences
from config.loader import load_all
from graph.langgraph_workflow import langgraph_available, run_interval_langgraph
from graph.state import HouseholdConstraints
from graph.workflow import build_household_states
from market.settlement import SQLiteLedger
from sim.load import generate_load_profiles
from sim.solar import generate_solar_profiles


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NeighborGrid Stage 6 Agentic RAG & LangGraph demo.")
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Enable live Gemini calls (requires GEMINI_API_KEY in env or .env).",
    )
    parser.add_argument(
        "--question",
        default="What is the surplus export rate and wheeling fee under NeighborGrid?",
        help="Policy question to run through Agentic RAG.",
    )
    args = parser.parse_args()

    cfg = load_all()
    policy = PolicyTariffAgent(cfg)

    print(f"LangGraph installed: {langgraph_available()}")
    resp = policy.answer_policy_question(args.question, use_llm=args.use_llm)
    print(f"\n=== Agentic RAG ({resp.provider}) ===")
    print(f"Question: {resp.question}")
    print(f"Attempts: {resp.attempts} | Rewrites: {len(resp.used_rewrites)}")
    print(f"Citations: {', '.join(resp.citations)}")
    print(f"YAML Validation: ok={resp.validation.ok} | matched={resp.validation.matched_figures} | unverified={resp.validation.unverified_figures}")
    print("\nTrace:")
    for step in resp.trace:
        print(f"  - {step}")
    print(f"\nAnswer:\n{resp.answer}")

    print("\n=== Owner Preference Parser ===")
    defaults = HouseholdConstraints(max_buy_inr_per_kwh=7.50, min_sell_inr_per_kwh=2.57)
    parsed = parse_owner_preferences(
        "Buy only below INR 6.20 and never sell below INR 3.40",
        default_constraints=defaults,
        use_llm=args.use_llm,
    )
    print(f"Parsed constraints: max_buy={parsed.max_buy_inr_per_kwh}, min_sell={parsed.min_sell_inr_per_kwh}")

    print("\n=== LangGraph Interval Demo (t=48, noon) ===")
    scenario = cfg["scenario"]
    solar = generate_solar_profiles(scenario, weather_mode="sunny")
    load = generate_load_profiles(scenario)
    households = build_household_states(scenario["households"], load, solar, interval_t=48)
    caps = {h["id"]: policy.get_daily_cap_kwh(h["pv_capacity_kw"]) for h in scenario["households"]}
    with SQLiteLedger(":memory:") as ledger:
        report = run_interval_langgraph(
            t=48,
            households=households,
            policy_agent=policy,
            household_agent=HouseholdAgent(),
            operator=MarketOperator(cfg["charges"]),
            guardian=GridGuardian(scenario["households"]),
            remaining_daily_caps=caps,
            ledger=ledger,
        )
    print(
        f"Outcome={report.outcome} | trades={report.trade_count} | "
        f"traded={report.traded_kwh:.3f} kWh | iterations={report.iterations_used} | "
        f"grid_ok={report.grid_check.ok}"
    )


if __name__ == "__main__":
    main()
