"""Config-driven pricing, slab rate, ToD, and daily trade cap helpers."""

from __future__ import annotations

from typing import Any

from graph.state import PriceBand


def marginal_slab_rate(monthly_units_kwh: float, tariffs: dict[str, Any]) -> float:
    """Return the household's marginal TGERC domestic energy rate (INR/kWh)."""
    if monthly_units_kwh < 0:
        raise ValueError("monthly_units_kwh cannot be negative")

    slabs = tariffs["domestic_slabs"]
    selected_slab: dict[str, Any] | None = None
    for slab in slabs:
        upper = slab.get("upper_units")
        if upper is None or monthly_units_kwh <= float(upper):
            selected_slab = slab
            break

    if selected_slab is None:
        raise ValueError("no matching domestic slab found in tariffs configuration")

    remaining = float(monthly_units_kwh)
    last_rate: float | None = None
    for band in selected_slab["bands"]:
        rate = float(band["rate_inr_per_kwh"])
        last_rate = rate
        band_units = band.get("units")
        if band_units is None or remaining <= float(band_units):
            return rate
        remaining -= float(band_units)

    if last_rate is None:
        raise ValueError("selected domestic slab contains no rate bands")
    return last_rate


def _parse_hhmm(value: str) -> int:
    hours_str, minutes_str = value.strip().split(":", maxsplit=1)
    hours = int(hours_str)
    minutes = int(minutes_str)
    if not (0 <= hours <= 24 and 0 <= minutes < 60) or (hours == 24 and minutes != 0):
        raise ValueError(f"invalid HH:MM time value: {value!r}")
    return hours * 60 + minutes


def tod_adjustment(
    interval_t: int,
    interval_minutes: int,
    tariffs: dict[str, Any],
) -> tuple[str | None, float]:
    """Return (slot_name, adjustment_inr_per_kwh) for interval index `interval_t`."""
    if interval_minutes <= 0 or 1440 % interval_minutes != 0:
        raise ValueError("interval_minutes must evenly divide 1440")
    intervals_per_day = 1440 // interval_minutes
    if not 0 <= interval_t < intervals_per_day:
        raise ValueError(f"interval_t must be in 0..{intervals_per_day - 1}")

    current_minute = interval_t * interval_minutes
    for slot in tariffs.get("time_of_day", []):
        name = str(slot["name"])
        adjustment = float(slot["adjustment_inr_per_kwh"])
        for window in slot.get("local_time_ranges", []):
            start_str, end_str = str(window).split("-", maxsplit=1)
            start_min = _parse_hhmm(start_str)
            end_min = _parse_hhmm(end_str)
            if start_min <= current_minute < end_min:
                return name, adjustment

    return None, 0.0


def build_price_band(
    households: list[dict[str, Any]],
    interval_t: int,
    tariffs: dict[str, Any],
    charges: dict[str, Any],
    interval_minutes: int = 15,
    respect_owner_constraints: bool = True,
) -> PriceBand:
    """Build the legal/assumed PriceBand for a single 15-minute interval."""
    floor = float(tariffs["surplus_export"]["rate_inr_per_kwh"])
    wheeling = float(charges["wheeling_charge"]["rate_inr_per_kwh"])
    platform_fee = float(charges["platform_transaction_fee"]["rate_inr_per_kwh"])
    _, adj = tod_adjustment(interval_t, interval_minutes, tariffs)

    ceilings: dict[str, float] = {}
    for household in households:
        household_id = str(household["id"])
        monthly_units = float(household["monthly_units_kwh"])
        ceiling = marginal_slab_rate(monthly_units, tariffs) + adj
        if respect_owner_constraints:
            constraints = household.get("constraints") or {}
            if "max_buy_inr_per_kwh" in constraints:
                ceiling = min(ceiling, float(constraints["max_buy_inr_per_kwh"]))
        ceilings[household_id] = round(max(ceiling, floor), 6)

    return PriceBand(
        floor_inr_per_kwh=floor,
        ceiling_by_household=ceilings,
        wheeling_inr_per_kwh=wheeling,
        platform_fee_inr_per_kwh=platform_fee,
    )


def daily_trade_cap_kwh(pv_capacity_kw: float, charges: dict[str, Any]) -> float:
    """Compute the daily P2P export/trade cap (kWh) from installed PV capacity and CUF."""
    if pv_capacity_kw < 0:
        raise ValueError("pv_capacity_kw cannot be negative")
    cuf_fraction = float(charges["daily_trade_cap"]["fraction_of_installed_capacity_cuf"])
    return round(float(pv_capacity_kw) * 24.0 * cuf_fraction, 6)
