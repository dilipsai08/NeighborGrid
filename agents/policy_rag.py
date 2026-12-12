"""Deterministic YAML-backed Policy & Tariff Agent facade.

RAG/LLM retrieval over regulatory PDFs is intentionally deferred to a later stage.
When added, retrieved text may explain rules but must never override validated YAML data.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from config.loader import CONFIG_DIR, load_all, validate_charges, validate_scenario, validate_tariffs
from graph.state import PriceBand
from market.pricing import build_price_band, daily_trade_cap_kwh, tod_adjustment
from rag.agentic_rag import AgenticRAG, RAGResponse
from rag.llm import LLMClient
from rag.store import DATA_DIR


class PolicyTariffAgent:
    """Provides validated tariff/charge policy and disclaimers from YAML configuration."""

    def __init__(
        self,
        configuration: dict[str, dict[str, Any]] | None = None,
        config_dir: Path = CONFIG_DIR,
    ) -> None:
        loaded = configuration if configuration is not None else load_all(config_dir)
        self.tariffs = loaded["tariffs"]
        self.charges = loaded["charges"]
        self.scenario = loaded["scenario"]
        self._validate()

    def _validate(self) -> None:
        validate_tariffs(self.tariffs)
        validate_charges(self.charges)
        validate_scenario(self.scenario)
        if self.charges["metadata"].get("status") != "simulation_assumption":
            raise ValueError("charges metadata status must remain simulation_assumption")
        for key in ("wheeling_charge", "platform_transaction_fee", "daily_trade_cap"):
            if self.charges[key].get("status") != "simulation_assumption":
                raise ValueError(f"{key} must remain labelled simulation_assumption")

    @property
    def legal_disclaimer(self) -> str:
        return str(self.charges["metadata"]["legal_disclaimer"])

    @property
    def interval_minutes(self) -> int:
        return int(self.scenario["clock"]["interval_minutes"])

    def get_price_band(
        self,
        interval_t: int,
        respect_owner_constraints: bool = True,
    ) -> PriceBand:
        """Build the validated PriceBand for interval `interval_t`."""
        return build_price_band(
            households=self.scenario["households"],
            interval_t=interval_t,
            tariffs=self.tariffs,
            charges=self.charges,
            interval_minutes=self.interval_minutes,
            respect_owner_constraints=respect_owner_constraints,
        )

    def get_daily_cap_kwh(self, pv_capacity_kw: float) -> float:
        """Return the daily P2P export/trade cap (kWh) for a household's installed PV."""
        return daily_trade_cap_kwh(pv_capacity_kw, self.charges)

    def explain_policy(self, interval_t: int) -> str:
        """Return a deterministic explanation of the active pricing policy for `interval_t`."""
        band = self.get_price_band(interval_t)
        slot_name, adj = tod_adjustment(interval_t, self.interval_minutes, self.tariffs)
        slot_text = f"{slot_name} (adj {adj:+.2f} INR/kWh)" if slot_name else "base (adj +0.00 INR/kWh)"
        return (
            f"Interval t={interval_t} ToD={slot_text}; "
            f"floor={band.floor_inr_per_kwh:.2f} INR/kWh; "
            f"wheeling={band.wheeling_inr_per_kwh:.2f} INR/kWh; "
            f"platform_fee={band.platform_fee_inr_per_kwh:.2f} INR/kWh. "
            f"Note: {self.legal_disclaimer}"
        )

    def answer_policy_question(
        self,
        question: str,
        llm: LLMClient | None = None,
        use_llm: bool | None = False,
        data_dir: Path = DATA_DIR,
    ) -> RAGResponse:
        """Run the self-correcting Agentic RAG pipeline validated against YAML configs."""
        rag = AgenticRAG(
            tariffs=self.tariffs,
            charges=self.charges,
            llm=llm,
            use_llm=use_llm,
            data_dir=data_dir,
        )
        return rag.ask(question)
