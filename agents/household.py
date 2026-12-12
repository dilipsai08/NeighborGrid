"""Unified deterministic Household Agent (buyer or seller mode per interval)."""

from __future__ import annotations

import json
import re

from graph.state import Ask, Bid, HouseholdConstraints, HouseholdState, PriceBand
from rag.llm import LLMClient, get_llm_client


def parse_owner_preferences(
    text: str,
    default_constraints: HouseholdConstraints,
    llm: LLMClient | None = None,
    use_llm: bool | None = False,
) -> HouseholdConstraints:
    """Convert natural-language owner preferences into structured HouseholdConstraints.

    Uses Gemini JSON output when `llm`/GEMINI_API_KEY is enabled; falls back to
    deterministic regex extraction for offline/test execution.
    """
    client = llm or get_llm_client(use_llm=use_llm)
    if client.provider_name != "offline-deterministic":
        raw = client.generate(
            prompt=(
                "Extract numeric P2P trading price limits from this owner instruction. "
                "Return ONLY valid JSON with keys `max_buy_inr_per_kwh` and `min_sell_inr_per_kwh`.\n"
                f"Defaults: max_buy={default_constraints.max_buy_inr_per_kwh}, "
                f"min_sell={default_constraints.min_sell_inr_per_kwh}\n"
                f"Instruction: {text}"
            ),
            system_instruction="Output raw JSON only with positive floats.",
        )
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
        data = json.loads(cleaned)
        return HouseholdConstraints(
            max_buy_inr_per_kwh=float(data.get("max_buy_inr_per_kwh", default_constraints.max_buy_inr_per_kwh)),
            min_sell_inr_per_kwh=float(data.get("min_sell_inr_per_kwh", default_constraints.min_sell_inr_per_kwh)),
        )

    max_buy = default_constraints.max_buy_inr_per_kwh
    min_sell = default_constraints.min_sell_inr_per_kwh

    buy_match = re.search(
        r"(?:buy|pay)[^0-9]{0,25}(?:under|below|max(?:imum)?|at\s+most|<=?)?\s*(?:INR|Rs\.?|₹)?\s*([0-9]+(?:\.[0-9]+)?)",
        text,
        flags=re.IGNORECASE,
    )
    sell_match = re.search(
        r"(?:sell)[^0-9]{0,25}(?:above|over|min(?:imum)?|at\s+least|below|>=?)?\s*(?:INR|Rs\.?|₹)?\s*([0-9]+(?:\.[0-9]+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if buy_match:
        max_buy = float(buy_match.group(1))
    if sell_match:
        min_sell = float(sell_match.group(1))
    return HouseholdConstraints(
        max_buy_inr_per_kwh=max_buy,
        min_sell_inr_per_kwh=min_sell,
    )


class HouseholdAgent:
    """Produces a Bid, Ask, or no order from one household's forecast net energy."""

    def submit_order(
        self,
        household: HouseholdState,
        price_band: PriceBand,
        interval_hours: float = 0.25,
        remaining_daily_cap_kwh: float | None = None,
        eps: float = 1e-6,
    ) -> Bid | Ask | None:
        """Derive role dynamically from `load_kw - pv_kw` and return an order or None."""
        if interval_hours <= 0:
            raise ValueError("interval_hours must be positive")

        net_kwh = (household.load_kw - household.pv_kw) * interval_hours
        if abs(net_kwh) <= eps:
            return None

        if net_kwh > 0:
            ceiling = price_band.ceiling_by_household.get(household.id)
            if ceiling is None:
                return None
            bid_price = round(min(ceiling, household.constraints.max_buy_inr_per_kwh), 6)
            if bid_price <= 0:
                return None
            return Bid(
                household_id=household.id,
                quantity_kwh=round(net_kwh, 9),
                price_inr_per_kwh=bid_price,
            )

        available_kwh = abs(net_kwh)
        if remaining_daily_cap_kwh is not None:
            available_kwh = min(available_kwh, max(0.0, float(remaining_daily_cap_kwh)))
        if available_kwh <= eps:
            return None
        ask_price = round(
            max(price_band.floor_inr_per_kwh, household.constraints.min_sell_inr_per_kwh),
            6,
        )
        return Ask(
            household_id=household.id,
            quantity_kwh=round(available_kwh, 9),
            price_inr_per_kwh=ask_price,
        )
