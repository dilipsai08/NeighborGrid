"""Tests for Stage 6 Agentic RAG, YAML validator, preference parser, and LangGraph wrapper."""

from __future__ import annotations

import pytest

from agents import GridGuardian, HouseholdAgent, MarketOperator, PolicyTariffAgent
from agents.household import parse_owner_preferences
from config.loader import load_all
from graph.langgraph_workflow import run_interval_langgraph
from graph.state import GridCheck, HouseholdConstraints
from graph.workflow import build_household_states, run_interval
from market.settlement import SQLiteLedger
from rag import AgenticRAG, PolicyRetriever, validate_answer_against_config
from sim.load import generate_load_profiles
from sim.solar import generate_solar_profiles


class _StubLLM:
    def __init__(self, output: str) -> None:
        self.provider_name = "stub-llm"
        self._output = output

    def generate(self, prompt: str, system_instruction: str = "") -> str:
        del prompt, system_instruction
        return self._output


def test_policy_retriever_finds_regulatory_and_assumption_chunks() -> None:
    retriever = PolicyRetriever.from_data_dir()
    export_hits = retriever.retrieve("surplus solar export rate Telangana", top_k=2)
    assert export_hits
    assert "2.57" in export_hits[0].chunk.text

    wheeling_hits = retriever.retrieve("wheeling charge platform fee", top_k=2)
    assert wheeling_hits
    assert "1.01" in wheeling_hits[0].chunk.text


def test_yaml_validator_accepts_real_and_rejects_hallucinated_figures() -> None:
    cfg = load_all()
    good = validate_answer_against_config(
        "Surplus export is INR 2.57/kWh, wheeling is INR 1.01/kWh, daily cap is 20%.",
        cfg["tariffs"],
        cfg["charges"],
    )
    assert good.ok is True
    assert good.unverified_figures == []

    bad = validate_answer_against_config(
        "Surplus export is INR 99.99/kWh and daily cap is 77%.",
        cfg["tariffs"],
        cfg["charges"],
    )
    assert bad.ok is False
    assert 99.99 in bad.unverified_figures
    assert 77.0 in bad.unverified_figures


def test_agentic_rag_rewrite_loop_and_policy_facade() -> None:
    policy = PolicyTariffAgent()
    resp = policy.answer_policy_question(
        "What is the surplus export rate and wheeling fee?",
        use_llm=False,
    )
    assert resp.attempts >= 1
    assert resp.citations
    assert resp.validation.ok is True
    assert "Telangana" in resp.legal_disclaimer

    # Force rewrite loop with a high relevance threshold and verify cap at max_rewrites=2
    rag = AgenticRAG(relevance_threshold=0.99, max_rewrites=2, use_llm=False)
    vague = rag.ask("tell me about fee cap")
    assert vague.attempts == 3  # initial + 2 rewrites
    assert len(vague.used_rewrites) == 2


def test_parse_owner_preferences_offline_and_mock_llm() -> None:
    defaults = HouseholdConstraints(max_buy_inr_per_kwh=7.50, min_sell_inr_per_kwh=2.57)
    parsed_offline = parse_owner_preferences(
        "Only buy below INR 6.10 and never sell below ₹3.50",
        default_constraints=defaults,
        use_llm=False,
    )
    assert parsed_offline.max_buy_inr_per_kwh == pytest.approx(6.10)
    assert parsed_offline.min_sell_inr_per_kwh == pytest.approx(3.50)

    stub = _StubLLM('{"max_buy_inr_per_kwh": 5.8, "min_sell_inr_per_kwh": 3.2}')
    parsed_llm = parse_owner_preferences(
        "Keep my prices reasonable",
        default_constraints=defaults,
        llm=stub,
    )
    assert parsed_llm.max_buy_inr_per_kwh == pytest.approx(5.8)
    assert parsed_llm.min_sell_inr_per_kwh == pytest.approx(3.2)


def test_langgraph_workflow_matches_pure_python_and_reclears() -> None:
    cfg = load_all()
    scenario = cfg["scenario"]
    policy = PolicyTariffAgent(cfg)
    household_agent = HouseholdAgent()
    operator = MarketOperator(cfg["charges"])

    solar = generate_solar_profiles(scenario, weather_mode="sunny")
    load = generate_load_profiles(scenario)
    households = build_household_states(scenario["households"], load, solar, interval_t=48)

    safe_checker = lambda *args, **kwargs: GridCheck(
        ok=True, max_voltage_pu=1.002, max_loading_percent=2.0
    )
    caps_a = {h["id"]: policy.get_daily_cap_kwh(h["pv_capacity_kw"]) for h in scenario["households"]}
    caps_b = dict(caps_a)

    with SQLiteLedger(":memory:") as l1, SQLiteLedger(":memory:") as l2:
        _, py_rep = run_interval(
            t=48,
            households=households,
            policy_agent=policy,
            household_agent=household_agent,
            operator=operator,
            guardian=GridGuardian(scenario["households"], checker=safe_checker),
            remaining_daily_caps=caps_a,
            ledger=l1,
        )
        lg_rep = run_interval_langgraph(
            t=48,
            households=households,
            policy_agent=policy,
            household_agent=household_agent,
            operator=operator,
            guardian=GridGuardian(scenario["households"], checker=safe_checker),
            remaining_daily_caps=caps_b,
            ledger=l2,
        )
        assert lg_rep.outcome == py_rep.outcome
        assert lg_rep.trade_count == py_rep.trade_count
        assert lg_rep.traded_kwh == pytest.approx(py_rep.traded_kwh)
        assert l1.count() == l2.count()

    # Verify re-clear loop triggers once on flaky grid check
    calls = {"n": 0}

    def flaky(*args, **kwargs) -> GridCheck:
        calls["n"] += 1
        if calls["n"] == 1:
            return GridCheck(ok=False, violations=["Overvoltage"], max_voltage_pu=1.06, max_loading_percent=70.0)
        return GridCheck(ok=True, max_voltage_pu=1.01, max_loading_percent=30.0)

    caps_c = {h["id"]: policy.get_daily_cap_kwh(h["pv_capacity_kw"]) for h in scenario["households"]}
    flaky_rep = run_interval_langgraph(
        t=48,
        households=households,
        policy_agent=policy,
        household_agent=household_agent,
        operator=operator,
        guardian=GridGuardian(scenario["households"], checker=flaky),
        remaining_daily_caps=caps_c,
    )
    assert flaky_rep.recleared is True
    assert flaky_rep.iterations_used == 2
    assert flaky_rep.outcome == "settled"
