"""Small Stage 1 configuration loader and structural validator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


CONFIG_DIR = Path(__file__).parent


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        data = yaml.safe_load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must contain a mapping")
    return data


def _require(mapping: dict[str, Any], *keys: str) -> None:
    missing = [key for key in keys if key not in mapping]
    if missing:
        raise ValueError(f"missing required keys: {', '.join(missing)}")


def _validate_metadata(config: dict[str, Any]) -> None:
    metadata = config.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be a mapping")
    _require(metadata, "status", "source" if metadata.get("status") == "regulatory" else "legal_disclaimer")


def validate_tariffs(config: dict[str, Any]) -> None:
    _validate_metadata(config)
    _require(config, "surplus_export", "domestic_slabs", "time_of_day")
    export = config["surplus_export"]
    _require(export, "rate_inr_per_kwh", "status", "source", "effective_period")
    if export["rate_inr_per_kwh"] <= 0:
        raise ValueError("surplus export rate must be positive")
    if not config["domestic_slabs"]:
        raise ValueError("at least one domestic slab is required")


def validate_charges(config: dict[str, Any]) -> None:
    _validate_metadata(config)
    _require(config, "wheeling_charge", "platform_transaction_fee", "daily_trade_cap")
    for key in ("wheeling_charge", "platform_transaction_fee", "daily_trade_cap"):
        _require(config[key], "status", "source", "effective_period")
        if config[key]["status"] != "simulation_assumption":
            raise ValueError(f"{key} must be labelled simulation_assumption")
    allocation = config["platform_transaction_fee"].get("allocation", {})
    if allocation.get("buyer_fraction", 0) + allocation.get("seller_fraction", 0) != 1:
        raise ValueError("platform-fee allocation must sum to 1")


def validate_scenario(config: dict[str, Any]) -> None:
    _validate_metadata(config)
    _require(config, "location", "clock", "seed", "households")
    clock = config["clock"]
    _require(clock, "interval_minutes", "intervals_per_day")
    if clock["interval_minutes"] * clock["intervals_per_day"] != 1440:
        raise ValueError("scenario clock must cover one day")
    households = config["households"]
    if not 8 <= len(households) <= 20:
        raise ValueError("scenario must contain 8-20 households")
    ids = [household.get("id") for household in households]
    if len(ids) != len(set(ids)) or None in ids:
        raise ValueError("household ids must be present and unique")
    if any(household.get("pv_capacity_kw", -1) < 0 for household in households):
        raise ValueError("PV capacities cannot be negative")


def load_all(config_dir: Path = CONFIG_DIR) -> dict[str, dict[str, Any]]:
    tariffs = load_yaml(config_dir / "tariffs.yaml")
    charges = load_yaml(config_dir / "charges.yaml")
    scenario = load_yaml(config_dir / "scenario.yaml")
    validate_tariffs(tariffs)
    validate_charges(charges)
    validate_scenario(scenario)
    return {"tariffs": tariffs, "charges": charges, "scenario": scenario}
