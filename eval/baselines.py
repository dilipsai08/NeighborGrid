"""Comparable daily baselines: net metering, gross metering, unguarded P2P, and guarded P2P."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from config.loader import CONFIG_DIR, load_all
from eval.metrics import gini_coefficient, low_slab_beneficiaries, solar_self_consumption_pct
from graph.state import GridCheck
from graph.workflow import DailyReport, run_day
from market.pricing import marginal_slab_rate, tod_adjustment
from sim.load import generate_load_profiles
from sim.solar import generate_solar_profiles


@dataclass(frozen=True)
class BaselineResult:
    name: str
    weather_mode: str
    community_bill_inr: float
    savings_vs_net_inr: float
    discom_revenue_inr: float
    traded_kwh: float
    trade_count: int
    fees_inr: float
    self_consumption_pct: float
    grid_import_kwh: float
    grid_export_kwh: float
    violations_observed: int
    violations_prevented: int
    max_voltage_pu: float | None
    max_loading_percent: float | None
    gini_savings: float
    low_slab_beneficiaries: tuple[int, int]
    bills_by_household: dict[str, float] = field(default_factory=dict)
    savings_by_household: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "weather_mode": self.weather_mode,
            "community_bill_inr": self.community_bill_inr,
            "savings_vs_net_inr": self.savings_vs_net_inr,
            "discom_revenue_inr": self.discom_revenue_inr,
            "traded_kwh": self.traded_kwh,
            "trade_count": self.trade_count,
            "fees_inr": self.fees_inr,
            "self_consumption_pct": self.self_consumption_pct,
            "grid_import_kwh": self.grid_import_kwh,
            "grid_export_kwh": self.grid_export_kwh,
            "violations_observed": self.violations_observed,
            "violations_prevented": self.violations_prevented,
            "max_voltage_pu": self.max_voltage_pu,
            "max_loading_percent": self.max_loading_percent,
            "gini_savings": self.gini_savings,
            "low_slab_beneficiaries": list(self.low_slab_beneficiaries),
        }


def _collect_ledger_entries_for_report(
    weather_mode: str,
    configuration: dict[str, dict[str, Any]],
    guardian_checker: Any = None,
) -> tuple[DailyReport, list[Any]]:
    """Run workflow and collect settled LedgerEntry records using an in-memory DB."""
    from agents import GridGuardian, HouseholdAgent, MarketOperator, PolicyTariffAgent
    from graph.workflow import build_household_states, run_interval
    from market.settlement import SQLiteLedger

    scenario = configuration["scenario"]
    charges = configuration["charges"]
    households_cfg = scenario["households"]
    intervals = int(scenario["clock"]["intervals_per_day"])
    interval_hours = float(scenario["clock"]["interval_minutes"]) / 60.0

    solar = generate_solar_profiles(scenario, weather_mode=weather_mode)
    load = generate_load_profiles(scenario)

    policy_agent = PolicyTariffAgent(configuration)
    household_agent = HouseholdAgent()
    operator = MarketOperator(charges)
    guardian = GridGuardian(households_cfg, checker=guardian_checker)

    remaining_caps = {
        str(cfg["id"]): policy_agent.get_daily_cap_kwh(float(cfg["pv_capacity_kw"]))
        for cfg in households_cfg
    }

    interval_reports = []
    max_v = 0.0
    max_loading = 0.0
    with SQLiteLedger(":memory:") as ledger:
        ledger.record_metadata(
            seed=int(scenario["seed"]),
            replay_date=str(scenario["clock"]["replay_date"]),
            charges=charges,
        )
        for t in range(intervals):
            h_states = build_household_states(households_cfg, load, solar, t)
            _, rep = run_interval(
                t=t,
                households=h_states,
                policy_agent=policy_agent,
                household_agent=household_agent,
                operator=operator,
                guardian=guardian,
                remaining_daily_caps=remaining_caps,
                ledger=ledger,
                interval_hours=interval_hours,
            )
            interval_reports.append(rep)
            if rep.grid_check.max_voltage_pu is not None:
                max_v = max(max_v, rep.grid_check.max_voltage_pu)
            if rep.grid_check.max_loading_percent is not None:
                max_loading = max(max_loading, rep.grid_check.max_loading_percent)
        entries = ledger.read_all()
        summary = ledger.summary()

    report = DailyReport(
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
        ledger_summary=summary,
        legal_disclaimer=policy_agent.legal_disclaimer,
        interval_reports=interval_reports,
    )
    return report, entries


def _build_p2p_result(
    name: str,
    weather_mode: str,
    report: DailyReport,
    entries: list[Any],
    net_bills: dict[str, float],
    net_grid_import_kwh: float,
    net_grid_export_kwh: float,
    total_pv_kwh: float,
    total_load_kwh: float,
    monthly_units: dict[str, float],
    tariffs: dict[str, Any],
    interval_minutes: int,
    export_rate: float,
    violations_observed: int,
    violations_prevented: int,
    max_voltage_pu: float | None,
    max_loading_percent: float | None,
) -> BaselineResult:
    bills = dict(net_bills)
    total_fees = 0.0
    total_traded = 0.0

    for entry in entries:
        q = float(entry.trade.quantity_kwh)
        total_traded += q
        _, adj = tod_adjustment(entry.interval, interval_minutes, tariffs)
        buyer_id = entry.trade.buyer_id
        seller_id = entry.trade.seller_id
        buyer_retail = max(export_rate, marginal_slab_rate(monthly_units[buyer_id], tariffs) + adj)

        # Buyer replaces retail grid import with P2P charge
        bills[buyer_id] += entry.buyer_charge_inr - (q * buyer_retail)
        # Seller replaces surplus export credit with P2P credit
        bills[seller_id] -= entry.seller_credit_inr - (q * export_rate)
        total_fees += entry.buyer_charge_inr - entry.seller_credit_inr

    bills = {hid: round(val, 2) for hid, val in bills.items()}
    savings = {hid: round(net_bills[hid] - bills[hid], 2) for hid in net_bills}
    community_bill = round(sum(bills.values()), 2)
    net_total_bill = sum(net_bills.values())
    total_savings = round(net_total_bill - community_bill, 2)

    grid_import = round(max(0.0, net_grid_import_kwh - total_traded), 3)
    grid_export = round(max(0.0, net_grid_export_kwh - total_traded), 3)
    # DISCOM collects remaining bills (net of export credits) plus P2P wheeling/platform fees
    discom_revenue = round(community_bill, 2)

    return BaselineResult(
        name=name,
        weather_mode=weather_mode,
        community_bill_inr=community_bill,
        savings_vs_net_inr=total_savings,
        discom_revenue_inr=discom_revenue,
        traded_kwh=round(total_traded, 3),
        trade_count=len(entries),
        fees_inr=round(total_fees, 2),
        self_consumption_pct=solar_self_consumption_pct(total_pv_kwh, total_load_kwh, grid_import),
        grid_import_kwh=grid_import,
        grid_export_kwh=grid_export,
        violations_observed=violations_observed,
        violations_prevented=violations_prevented,
        max_voltage_pu=max_voltage_pu,
        max_loading_percent=max_loading_percent,
        gini_savings=gini_coefficient(list(savings.values())),
        low_slab_beneficiaries=low_slab_beneficiaries(savings, monthly_units),
        bills_by_household=bills,
        savings_by_household=savings,
    )


def evaluate_day(
    weather_mode: str = "sunny",
    configuration: dict[str, dict[str, Any]] | None = None,
    config_dir: Path = CONFIG_DIR,
    guardian_checker: Any = None,
) -> list[BaselineResult]:
    """Evaluate all four cases over the exact same seeded day and weather mode."""
    loaded = configuration if configuration is not None else load_all(config_dir)
    scenario = loaded["scenario"]
    tariffs = loaded["tariffs"]
    households_cfg = scenario["households"]
    intervals = int(scenario["clock"]["intervals_per_day"])
    interval_minutes = int(scenario["clock"]["interval_minutes"])
    interval_hours = float(interval_minutes) / 60.0
    export_rate = float(tariffs["surplus_export"]["rate_inr_per_kwh"])

    solar = generate_solar_profiles(scenario, weather_mode=weather_mode)
    load = generate_load_profiles(scenario)
    monthly_units = {str(h["id"]): float(h["monthly_units_kwh"]) for h in households_cfg}

    total_pv_kwh = 0.0
    total_load_kwh = 0.0
    net_bills: dict[str, float] = {}
    gross_bills: dict[str, float] = {}
    net_import_total = 0.0
    net_export_total = 0.0
    gross_import_total = 0.0
    gross_export_total = 0.0

    for h in households_cfg:
        hid = str(h["id"])
        retail_rate = marginal_slab_rate(monthly_units[hid], tariffs)
        h_pv_kwh = sum(solar[hid][t] * interval_hours for t in range(intervals))
        h_load_kwh = sum(load[hid][t] * interval_hours for t in range(intervals))
        total_pv_kwh += h_pv_kwh
        total_load_kwh += h_load_kwh

        # Net metering: 1:1 daily offset, leftover import at retail, leftover export at export_rate
        h_net_import = max(0.0, h_load_kwh - h_pv_kwh)
        h_net_export = max(0.0, h_pv_kwh - h_load_kwh)
        net_import_total += h_net_import
        net_export_total += h_net_export
        net_bills[hid] = round(h_net_import * retail_rate - h_net_export * export_rate, 2)

        # Gross metering: all load at retail, all PV at export_rate
        gross_import_total += h_load_kwh
        gross_export_total += h_pv_kwh
        gross_bills[hid] = round(h_load_kwh * retail_rate - h_pv_kwh * export_rate, 2)

    net_total_bill = round(sum(net_bills.values()), 2)
    gross_total_bill = round(sum(gross_bills.values()), 2)

    net_result = BaselineResult(
        name="net_metering",
        weather_mode=weather_mode,
        community_bill_inr=net_total_bill,
        savings_vs_net_inr=0.0,
        discom_revenue_inr=net_total_bill,
        traded_kwh=0.0,
        trade_count=0,
        fees_inr=0.0,
        self_consumption_pct=solar_self_consumption_pct(total_pv_kwh, total_load_kwh, net_import_total),
        grid_import_kwh=round(net_import_total, 3),
        grid_export_kwh=round(net_export_total, 3),
        violations_observed=0,
        violations_prevented=0,
        max_voltage_pu=None,
        max_loading_percent=None,
        gini_savings=0.0,
        low_slab_beneficiaries=(0, sum(1 for u in monthly_units.values() if u < 200.0)),
        bills_by_household=net_bills,
        savings_by_household={hid: 0.0 for hid in net_bills},
    )

    gross_savings = {hid: round(net_bills[hid] - gross_bills[hid], 2) for hid in net_bills}
    gross_result = BaselineResult(
        name="gross_metering",
        weather_mode=weather_mode,
        community_bill_inr=gross_total_bill,
        savings_vs_net_inr=round(net_total_bill - gross_total_bill, 2),
        discom_revenue_inr=gross_total_bill,
        traded_kwh=0.0,
        trade_count=0,
        fees_inr=0.0,
        self_consumption_pct=0.0,
        grid_import_kwh=round(gross_import_total, 3),
        grid_export_kwh=round(gross_export_total, 3),
        violations_observed=0,
        violations_prevented=0,
        max_voltage_pu=None,
        max_loading_percent=None,
        gini_savings=gini_coefficient(list(gross_savings.values())),
        low_slab_beneficiaries=low_slab_beneficiaries(gross_savings, monthly_units),
        bills_by_household=gross_bills,
        savings_by_household=gross_savings,
    )

    # Guarded P2P runs real AC load flow (or injected checker in tests)
    guarded_report, guarded_entries = _collect_ledger_entries_for_report(
        weather_mode=weather_mode,
        configuration=loaded,
        guardian_checker=guardian_checker,
    )

    # Unguarded P2P skips blocking on violations, but reports the physical violations observed
    unguarded_report, unguarded_entries = _collect_ledger_entries_for_report(
        weather_mode=weather_mode,
        configuration=loaded,
        guardian_checker=lambda *args, **kwargs: GridCheck(ok=True),
    )

    unguarded_result = _build_p2p_result(
        name="p2p_unguarded",
        weather_mode=weather_mode,
        report=unguarded_report,
        entries=unguarded_entries,
        net_bills=net_bills,
        net_grid_import_kwh=net_import_total,
        net_grid_export_kwh=net_export_total,
        total_pv_kwh=total_pv_kwh,
        total_load_kwh=total_load_kwh,
        monthly_units=monthly_units,
        tariffs=tariffs,
        interval_minutes=interval_minutes,
        export_rate=export_rate,
        violations_observed=guarded_report.violation_intervals,
        violations_prevented=0,
        max_voltage_pu=guarded_report.max_voltage_pu,
        max_loading_percent=guarded_report.max_loading_percent,
    )

    guarded_result = _build_p2p_result(
        name="p2p_guarded",
        weather_mode=weather_mode,
        report=guarded_report,
        entries=guarded_entries,
        net_bills=net_bills,
        net_grid_import_kwh=net_import_total,
        net_grid_export_kwh=net_export_total,
        total_pv_kwh=total_pv_kwh,
        total_load_kwh=total_load_kwh,
        monthly_units=monthly_units,
        tariffs=tariffs,
        interval_minutes=interval_minutes,
        export_rate=export_rate,
        violations_observed=guarded_report.violation_intervals,
        violations_prevented=guarded_report.intervals_rejected,
        max_voltage_pu=guarded_report.max_voltage_pu,
        max_loading_percent=guarded_report.max_loading_percent,
    )

    return [net_result, gross_result, unguarded_result, guarded_result]
