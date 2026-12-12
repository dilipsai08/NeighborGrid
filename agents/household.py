"""Unified deterministic Household Agent (buyer or seller mode per interval)."""

from __future__ import annotations

from graph.state import Ask, Bid, HouseholdState, PriceBand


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
