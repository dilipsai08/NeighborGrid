"""Seeded 15-minute residential load profiles calibrated to monthly slabs."""

from __future__ import annotations

from typing import Any

import numpy as np


def _base_diurnal_shape(intervals: int) -> np.ndarray:
    """Return an unscaled 24-hour residential curve with morning, AC, and evening peaks."""
    hours = np.linspace(0.0, 24.0, intervals, endpoint=False)
    base = np.full(intervals, 0.35, dtype=float)
    morning = 0.50 * np.exp(-0.5 * ((hours - 8.0) / 1.3) ** 2)
    afternoon_ac = 0.60 * np.exp(-0.5 * ((hours - 15.0) / 2.0) ** 2)
    evening = 0.80 * np.exp(-0.5 * ((hours - 20.5) / 1.6) ** 2)
    return base + morning + afternoon_ac + evening


def generate_load_profiles(scenario: dict[str, Any]) -> dict[str, list[float]]:
    """Generate deterministic 96-interval load (kW) per household calibrated to monthly_units_kwh."""
    clock_cfg = scenario["clock"]
    intervals = int(clock_cfg["intervals_per_day"])
    interval_hours = float(clock_cfg["interval_minutes"]) / 60.0
    seed = int(scenario["seed"])

    rng = np.random.default_rng(seed + 1)
    base_curve = _base_diurnal_shape(intervals)

    profiles: dict[str, list[float]] = {}
    for household in scenario["households"]:
        hid = household["id"]
        monthly_kwh = float(household["monthly_units_kwh"])
        target_daily_kwh = monthly_kwh / 30.0

        noise = np.clip(rng.normal(1.0, 0.08, size=intervals), 0.75, 1.25)
        raw_kw = base_curve * noise
        raw_daily_kwh = float(np.sum(raw_kw) * interval_hours)

        scale = target_daily_kwh / raw_daily_kwh if raw_daily_kwh > 0 else 0.0
        scaled_kw = np.round(raw_kw * scale, 4)
        profiles[hid] = [float(x) for x in scaled_kw]
    return profiles
