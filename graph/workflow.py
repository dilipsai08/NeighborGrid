"""Deterministic guarded workflow connecting all four NeighborGrid agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agents.guardian import GridGuardian
from agents.household import HouseholdAgent
from agents.operator import MarketOperator
from agents.policy_rag import PolicyTariffAgent
from config.loader import CONFIG_DIR, load_all
from graph.state import (
    Ask,
    Bid,
    GridCheck,
    GridState,
    HouseholdConstraints,
    HouseholdState,
)
from market.settlement import SQLiteLedger
from sim.load import generate_load_profiles
from sim.solar import generate_solar_profiles


@dataclass(frozen=True)
class IntervalReport:
    t: int
    outcome: str
    iterations_used: int
    recleared: bool
    trade_count: int
    traded_kwh: float
    grid_check: GridCheck
    explanations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "t": self.t,
            "outcome": self.outcome,
            "iterations_used": self.iterations_used,
            "recleared": self.recleared,
            "trade_count": self.trade_count,
            "traded_kwh": self.traded_kwh,
            "grid_check": {
                "ok": self.grid_check.ok,
                "violations": list(self.grid_check.violations),
                "max_voltage_pu": self.grid_check.max_voltage_pu,
                "max_loading_percent": self.grid_check.max_loading_percent,
            },
            "explanations": list(self.explanations),
        }


@dataclass(frozen=True)
class DailyReport:
    weather_mode: str
    seed: int
    intervals_total: int
    intervals_settled: int
    intervals_recleared: int
    intervals_rejected: int
    intervals_no_deal: int
    violation_intervals: int
    max_voltage_pu: float
    max_loading_percent: float
    ledger_summary: dict[str, Any]
    legal_disclaimer: str
    interval_reports: list[IntervalReport] = field(default_factory=list)


def _curtail_orders(
    bids: list[Bid],
    asks: list[Ask],
    factor: float,
    eps: float = 1e-6,
) -> tuple[list[Bid], list[Ask]]:
    new_bids = [
        Bid(
            household_id=bid.household_id,
            quantity_kwh=round(bid.quantity_kwh * factor, 9),
            price_inr_per_kwh=bid.price_inr_per_kwh,
        )
        for bid in bids
        if bid.quantity_kwh * factor > eps
    ]
    new_asks = [
        Ask(
            household_id=ask.household_id,
            quantity_kwh=round(ask.quantity_kwh * factor, 9),
            price_inr_per_kwh=ask.price_inr_per_kwh,
        )
        for ask in asks
        if ask.quantity_kwh * factor > eps
    ]
    return new_bids, new_asks


def build_household_states(
    household_configs: list[dict[str, Any]],
    load_profiles: dict[str, list[float]],
    solar_profiles: dict[str, list[float]],
    interval_t: int,
) -> dict[str, HouseholdState]:
    """Construct interval-scoped HouseholdState records with forecast load/PV."""
    households: dict[str, HouseholdState] = {}
    for cfg in household_configs:
        hid = str(cfg["id"])
        households[hid] = HouseholdState(
            id=hid,
            bus=str(cfg["bus"]),
            monthly_units_kwh=float(cfg["monthly_units_kwh"]),
            pv_capacity_kw=float(cfg["pv_capacity_kw"]),
            battery_capacity_kwh=float(cfg["battery_capacity_kwh"]),
            meter_type=str(cfg["meter_type"]),
            constraints=HouseholdConstraints(**cfg["constraints"]),
            load_kw=float(load_profiles[hid][interval_t]),
            pv_kw=float(solar_profiles[hid][interval_t]),
        )
    return households


def run_interval(
    t: int,
    households: dict[str, HouseholdState],
    policy_agent: PolicyTariffAgent,
    household_agent: HouseholdAgent,
    operator: MarketOperator,
    guardian: GridGuardian,
    remaining_daily_caps: dict[str, float],
    ledger: SQLiteLedger | None = None,
    interval_hours: float = 0.25,
) -> tuple[GridState, IntervalReport]:
    """Run one 15-minute interval through the guarded four-agent state machine."""
    state = GridState(t=t, households=households)
    state.price_band = policy_agent.get_price_band(t)

    bids: list[Bid] = []
    asks: list[Ask] = []
    for hid in sorted(households):
        order = household_agent.submit_order(
            household=households[hid],
            price_band=state.price_band,
            interval_hours=interval_hours,
            remaining_daily_cap_kwh=remaining_daily_caps.get(hid),
        )
        if isinstance(order, Bid):
            bids.append(order)
        elif isinstance(order, Ask):
            asks.append(order)

    state.bids = bids
    state.asks = asks
    working_bids = list(bids)
    working_asks = list(asks)
    net_load_kw = {hid: h.load_kw - h.pv_kw for hid, h in households.items()}

    outcome = "no_deal"
    iterations_used = 0
    recleared = False
    last_check = GridCheck(ok=True)

    for iteration in range(3):
        state.iteration = iteration
        iterations_used = iteration + 1

        auction = operator.clear(
            bids=working_bids,
            asks=working_asks,
            price_band=state.price_band,
            remaining_seller_caps=remaining_daily_caps,
        )
        state.trades = auction.trades

        decision = guardian.evaluate(
            net_load_kw=net_load_kw,
            candidate_trades=state.trades,
            iteration=iteration,
        )
        last_check = decision.grid_check
        state.grid_check = decision.grid_check
        state.explanations.append(decision.explanation)

        if decision.grid_check.ok:
            state.trades = decision.approved_trades
            if decision.approved_trades:
                entries = operator.settle(
                    interval=t,
                    approved_trades=decision.approved_trades,
                    ledger=ledger,
                    iteration=iteration,
                    status="settled",
                )
                state.ledger = entries
                for trade in decision.approved_trades:
                    remaining_daily_caps[trade.seller_id] = max(
                        0.0,
                        remaining_daily_caps.get(trade.seller_id, 0.0) - trade.quantity_kwh,
                    )
                outcome = "settled"
            else:
                outcome = "no_deal"
            break

        if iteration < 2:
            recleared = True
            working_bids, working_asks = _curtail_orders(
                working_bids,
                working_asks,
                guardian.curtail_fraction,
            )
            continue

        # Persistent violation at iteration == 2: settle zero unapproved trades.
        state.trades = []
        state.ledger = []
        outcome = "rejected"

    traded_kwh = round(sum(trade.quantity_kwh for trade in state.trades), 6)
    report = IntervalReport(
        t=t,
        outcome=outcome,
        iterations_used=iterations_used,
        recleared=recleared,
        trade_count=len(state.trades),
        traded_kwh=traded_kwh,
        grid_check=last_check,
        explanations=list(state.explanations),
    )
    return state, report


def run_day(
    weather_mode: str = "sunny",
    db_path: str | Path = ":memory:",
    configuration: dict[str, dict[str, Any]] | None = None,
    config_dir: Path = CONFIG_DIR,
    guardian_checker: Any = None,
) -> DailyReport:
    """Run a seeded 96-interval guarded marketplace simulation for one day."""
    loaded = configuration if configuration is not None else load_all(config_dir)
    scenario = loaded["scenario"]
    charges = loaded["charges"]
    households_cfg = scenario["households"]
    intervals = int(scenario["clock"]["intervals_per_day"])
    interval_hours = float(scenario["clock"]["interval_minutes"]) / 60.0

    solar = generate_solar_profiles(scenario, weather_mode=weather_mode)
    load = generate_load_profiles(scenario)

    policy_agent = PolicyTariffAgent(loaded)
    household_agent = HouseholdAgent()
    operator = MarketOperator(charges)
    guardian = GridGuardian(households_cfg, checker=guardian_checker)

    remaining_caps = {
        str(cfg["id"]): policy_agent.get_daily_cap_kwh(float(cfg["pv_capacity_kw"]))
        for cfg in households_cfg
    }

    interval_reports: list[IntervalReport] = []
    max_v = 0.0
    max_loading = 0.0

    with SQLiteLedger(db_path) as ledger:
        ledger.record_metadata(
            seed=int(scenario["seed"]),
            replay_date=str(scenario["clock"]["replay_date"]),
            charges=charges,
        )
        for t in range(intervals):
            household_states = build_household_states(households_cfg, load, solar, t)
            _, report = run_interval(
                t=t,
                households=household_states,
                policy_agent=policy_agent,
                household_agent=household_agent,
                operator=operator,
                guardian=guardian,
                remaining_daily_caps=remaining_caps,
                ledger=ledger,
                interval_hours=interval_hours,
            )
            interval_reports.append(report)
            if report.grid_check.max_voltage_pu is not None:
                max_v = max(max_v, report.grid_check.max_voltage_pu)
            if report.grid_check.max_loading_percent is not None:
                max_loading = max(max_loading, report.grid_check.max_loading_percent)
        ledger_summary = ledger.summary()

    return DailyReport(
        weather_mode=weather_mode,
        seed=int(scenario["seed"]),
        intervals_total=intervals,
        intervals_settled=sum(1 for r in interval_reports if r.outcome == "settled"),
        intervals_recleared=sum(1 for r in interval_reports if r.recleared),
        intervals_rejected=sum(1 for r in interval_reports if r.outcome == "rejected"),
        intervals_no_deal=sum(1 for r in interval_reports if r.outcome == "no_deal"),
        violation_intervals=sum(1 for r in interval_reports if not r.grid_check.ok),
        max_voltage_pu=round(max_v, 5),
        max_loading_percent=round(max_loading, 2),
        ledger_summary=ledger_summary,
        legal_disclaimer=policy_agent.legal_disclaimer,
        interval_reports=interval_reports,
    )
