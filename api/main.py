"""FastAPI backend exposing NeighborGrid simulation, evaluation, and Agentic RAG."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agents import PolicyTariffAgent
from agents.household import parse_owner_preferences
from config.loader import load_all
from eval.baselines import evaluate_day
from graph.langgraph_workflow import langgraph_available
from graph.state import HouseholdConstraints
from graph.workflow import run_day


WeatherMode = Literal["sunny", "cloudy", "high_solar"]


class SimulateRequest(BaseModel):
    weather_mode: WeatherMode = "sunny"


class PolicyAskRequest(BaseModel):
    question: str = Field(..., min_length=3, description="Regulatory or tariff question.")
    use_llm: bool = Field(
        default=False,
        description="Enable live Gemini generation when GEMINI_API_KEY is configured.",
    )


class PreferenceParseRequest(BaseModel):
    text: str = Field(..., min_length=3, description="Natural-language owner price instruction.")
    default_max_buy_inr_per_kwh: float = Field(default=7.50, gt=0)
    default_min_sell_inr_per_kwh: float = Field(default=2.57, gt=0)
    use_llm: bool = False


app = FastAPI(
    title="NeighborGrid API",
    description=(
        "Regulation-aware, multi-agent P2P solar marketplace API with AC load-flow "
        "verification and YAML-validated Agentic RAG. Telangana P2P fees are explicit "
        "simulation assumptions modelled on DERC/UPERC/KERC pilot frameworks."
    ),
    version="0.7.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, Any]:
    policy = PolicyTariffAgent()
    return {
        "status": "ok",
        "langgraph_installed": langgraph_available(),
        "legal_disclaimer": policy.legal_disclaimer,
    }


@app.get("/config")
def get_config() -> dict[str, Any]:
    cfg = load_all()
    scenario = cfg["scenario"]
    charges = cfg["charges"]
    tariffs = cfg["tariffs"]
    return {
        "seed": scenario["seed"],
        "replay_date": scenario["clock"]["replay_date"],
        "intervals_per_day": scenario["clock"]["intervals_per_day"],
        "location": scenario["location"],
        "household_count": len(scenario["households"]),
        "households": scenario["households"],
        "surplus_export_rate_inr_per_kwh": tariffs["surplus_export"]["rate_inr_per_kwh"],
        "wheeling_charge_inr_per_kwh": charges["wheeling_charge"]["rate_inr_per_kwh"],
        "platform_fee_inr_per_kwh": charges["platform_transaction_fee"]["rate_inr_per_kwh"],
        "daily_cap_cuf_fraction": charges["daily_trade_cap"]["fraction_of_installed_capacity_cuf"],
        "legal_disclaimer": charges["metadata"]["legal_disclaimer"],
    }


@app.post("/simulate")
def simulate(req: SimulateRequest) -> dict[str, Any]:
    report = run_day(weather_mode=req.weather_mode)
    return {
        "weather_mode": report.weather_mode,
        "seed": report.seed,
        "intervals_total": report.intervals_total,
        "intervals_settled": report.intervals_settled,
        "intervals_recleared": report.intervals_recleared,
        "intervals_rejected": report.intervals_rejected,
        "intervals_no_deal": report.intervals_no_deal,
        "violation_intervals": report.violation_intervals,
        "max_voltage_pu": report.max_voltage_pu,
        "max_loading_percent": report.max_loading_percent,
        "ledger_summary": report.ledger_summary,
        "legal_disclaimer": report.legal_disclaimer,
        "intervals": [rep.to_dict() for rep in report.interval_reports],
    }


@app.post("/evaluate")
def evaluate(req: SimulateRequest) -> dict[str, Any]:
    results = evaluate_day(weather_mode=req.weather_mode)
    return {
        "weather_mode": req.weather_mode,
        "baselines": [row.to_dict() for row in results],
    }


@app.post("/policy/ask")
def policy_ask(req: PolicyAskRequest) -> dict[str, Any]:
    policy = PolicyTariffAgent()
    resp = policy.answer_policy_question(req.question, use_llm=req.use_llm)
    return {
        "question": resp.question,
        "answer": resp.answer,
        "citations": resp.citations,
        "provider": resp.provider,
        "attempts": resp.attempts,
        "used_rewrites": resp.used_rewrites,
        "validation": {
            "ok": resp.validation.ok,
            "matched_figures": resp.validation.matched_figures,
            "unverified_figures": resp.validation.unverified_figures,
            "warnings": resp.validation.warnings,
        },
        "trace": resp.trace,
        "legal_disclaimer": resp.legal_disclaimer,
    }


@app.post("/household/preferences")
def parse_preferences(req: PreferenceParseRequest) -> dict[str, Any]:
    defaults = HouseholdConstraints(
        max_buy_inr_per_kwh=req.default_max_buy_inr_per_kwh,
        min_sell_inr_per_kwh=req.default_min_sell_inr_per_kwh,
    )
    parsed = parse_owner_preferences(req.text, default_constraints=defaults, use_llm=req.use_llm)
    return {
        "text": req.text,
        "max_buy_inr_per_kwh": parsed.max_buy_inr_per_kwh,
        "min_sell_inr_per_kwh": parsed.min_sell_inr_per_kwh,
    }
