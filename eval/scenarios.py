"""Multi-scenario evaluation runner across sunny, cloudy, and high-solar days."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from config.loader import CONFIG_DIR
from eval.baselines import BaselineResult, evaluate_day


DEFAULT_SCENARIOS: tuple[str, ...] = ("sunny", "cloudy", "high_solar")


def evaluate_scenarios(
    weather_modes: tuple[str, ...] = DEFAULT_SCENARIOS,
    configuration: dict[str, dict[str, Any]] | None = None,
    config_dir: Path = CONFIG_DIR,
    guardian_checker: Any = None,
) -> dict[str, list[BaselineResult]]:
    """Run all four baselines for each requested weather scenario."""
    return {
        mode: evaluate_day(
            weather_mode=mode,
            configuration=configuration,
            config_dir=config_dir,
            guardian_checker=guardian_checker,
        )
        for mode in weather_modes
    }
