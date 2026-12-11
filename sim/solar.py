"""Seeded 15-minute PV generation profiles for Hyderabad using pvlib."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pvlib


VALID_WEATHER_MODES = {"sunny", "cloudy", "high_solar"}


def _weather_multiplier(
    rng: np.random.Generator,
    intervals: int,
    weather_mode: str,
) -> np.ndarray:
    if weather_mode == "sunny":
        return 0.85 * rng.uniform(0.95, 1.00, size=intervals)
    if weather_mode == "high_solar":
        return 0.95 * rng.uniform(0.98, 1.02, size=intervals)
    # Cloudy: smoothed random attenuation between 0.25 and 0.85
    raw = rng.uniform(0.25, 0.85, size=intervals)
    kernel = np.array([0.2, 0.6, 0.2])
    smoothed = np.convolve(raw, kernel, mode="same")
    return 0.85 * np.clip(smoothed, 0.25, 0.85)


def generate_solar_profiles(
    scenario: dict[str, Any],
    weather_mode: str = "sunny",
) -> dict[str, list[float]]:
    """Generate deterministic 96-interval PV output (kW) per household."""
    if weather_mode not in VALID_WEATHER_MODES:
        raise ValueError(f"weather_mode must be one of {sorted(VALID_WEATHER_MODES)}")

    location_cfg = scenario["location"]
    clock_cfg = scenario["clock"]
    intervals = int(clock_cfg["intervals_per_day"])
    interval_min = int(clock_cfg["interval_minutes"])
    seed = int(scenario["seed"])

    times = pd.date_range(
        start=clock_cfg["replay_date"],
        periods=intervals,
        freq=f"{interval_min}min",
        tz=location_cfg["timezone"],
    )
    site = pvlib.location.Location(
        latitude=float(location_cfg["latitude_deg"]),
        longitude=float(location_cfg["longitude_deg"]),
        tz=location_cfg["timezone"],
    )
    clearsky = site.get_clearsky(times, model="ineichen")
    ghi_norm = np.clip(clearsky["ghi"].to_numpy(dtype=float) / 1000.0, 0.0, 1.2)

    rng = np.random.default_rng(seed)
    cloud_factor = _weather_multiplier(rng, intervals, weather_mode)
    base_pu = np.where(ghi_norm > 0.0, ghi_norm * cloud_factor, 0.0)

    profiles: dict[str, list[float]] = {}
    for household in scenario["households"]:
        hid = household["id"]
        capacity_kw = float(household["pv_capacity_kw"])
        if capacity_kw <= 0.0:
            profiles[hid] = [0.0] * intervals
        else:
            kw = np.round(base_pu * capacity_kw, 4)
            profiles[hid] = [float(x) for x in kw]
    return profiles
