"""Quantitative metrics for community value, balancing, fairness, and DISCOM impact."""

from __future__ import annotations

from typing import Sequence


def gini_coefficient(values: Sequence[float]) -> float:
    """Compute the Gini coefficient in [0, 1] over non-negative savings values."""
    if not values:
        return 0.0
    cleaned = sorted(max(0.0, float(v)) for v in values)
    total = sum(cleaned)
    if total <= 0.0:
        return 0.0
    n = len(cleaned)
    weighted = sum((2 * (i + 1) - n - 1) * val for i, val in enumerate(cleaned))
    return round(max(0.0, min(1.0, weighted / (n * total))), 4)


def solar_self_consumption_pct(
    total_pv_kwh: float,
    total_load_kwh: float,
    total_grid_import_kwh: float,
) -> float:
    """Percentage of generated PV consumed locally inside the community."""
    if total_pv_kwh <= 0.0:
        return 0.0
    locally_used = max(0.0, total_load_kwh - total_grid_import_kwh)
    pct = (locally_used / total_pv_kwh) * 100.0
    return round(max(0.0, min(100.0, pct)), 2)


def low_slab_beneficiaries(
    savings_by_household: dict[str, float],
    monthly_units_by_household: dict[str, float],
    slab_threshold_kwh: float = 200.0,
    min_saving_inr: float = 0.01,
) -> tuple[int, int]:
    """Return (benefiting_count, total_count) for households below `slab_threshold_kwh`."""
    low_ids = [
        hid
        for hid, units in monthly_units_by_household.items()
        if float(units) < slab_threshold_kwh
    ]
    benefiting = sum(
        1 for hid in low_ids if savings_by_household.get(hid, 0.0) >= min_saving_inr
    )
    return benefiting, len(low_ids)
