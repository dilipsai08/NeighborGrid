"""Deterministic validator cross-checking RAG claims against YAML configs."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any


_CURRENCY_PATTERN = re.compile(
    r"(?:INR|Rs\.?|₹)\s*([0-9]+(?:\.[0-9]+)?)",
    flags=re.IGNORECASE,
)
_PERCENT_PATTERN = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*%")


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    matched_figures: list[float] = field(default_factory=list)
    unverified_figures: list[float] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def collect_allowed_currency_figures(
    tariffs: dict[str, Any],
    charges: dict[str, Any],
) -> set[float]:
    """Gather all verified INR figures from validated tariffs and charges YAML."""
    allowed: set[float] = set()

    def _add(val: Any) -> None:
        if val is None:
            return
        try:
            allowed.add(round(float(val), 2))
        except (TypeError, ValueError):
            pass

    _add(tariffs["surplus_export"]["rate_inr_per_kwh"])
    for slab in tariffs.get("domestic_slabs", []):
        for band in slab.get("bands", []):
            _add(band.get("rate_inr_per_kwh"))
    for slot in tariffs.get("time_of_day", []):
        _add(abs(float(slot.get("adjustment_inr_per_kwh", 0.0))))
        _add(slot.get("adjustment_inr_per_kwh"))

    # Optional documented tariff metadata fields
    for key in ("fixed_charge", "electricity_duty"):
        section = tariffs.get(key)
        if isinstance(section, dict):
            for field_name, field_val in section.items():
                if "inr" in field_name:
                    _add(field_val)

    wheeling = float(charges["wheeling_charge"]["rate_inr_per_kwh"])
    platform = float(charges["platform_transaction_fee"]["rate_inr_per_kwh"])
    alloc = charges["platform_transaction_fee"]["allocation"]
    _add(wheeling)
    _add(platform)
    _add(platform * float(alloc["buyer_fraction"]))
    _add(platform * float(alloc["seller_fraction"]))
    _add(wheeling + platform * float(alloc["buyer_fraction"]))
    _add(wheeling + platform)
    return allowed


def collect_allowed_percentages(charges: dict[str, Any]) -> set[float]:
    allowed: set[float] = set()
    cuf = float(charges["daily_trade_cap"]["fraction_of_installed_capacity_cuf"])
    allowed.add(round(cuf * 100.0, 2))
    alloc = charges["platform_transaction_fee"]["allocation"]
    allowed.add(round(float(alloc["buyer_fraction"]) * 100.0, 2))
    allowed.add(round(float(alloc["seller_fraction"]) * 100.0, 2))
    return allowed


def validate_answer_against_config(
    answer: str,
    tariffs: dict[str, Any],
    charges: dict[str, Any],
    tol: float = 0.011,
) -> ValidationResult:
    """Verify every INR and % figure in `answer` matches `config/*.yaml`."""
    allowed_inr = collect_allowed_currency_figures(tariffs, charges)
    allowed_pct = collect_allowed_percentages(charges)

    matched: list[float] = []
    unverified: list[float] = []
    warnings: list[str] = []

    for match in _CURRENCY_PATTERN.finditer(answer):
        val = round(float(match.group(1)), 2)
        if any(abs(val - ref) <= tol for ref in allowed_inr):
            matched.append(val)
        else:
            unverified.append(val)
            warnings.append(f"Unverified currency figure INR {val:.2f} not found in config/*.yaml")

    for match in _PERCENT_PATTERN.finditer(answer):
        val = round(float(match.group(1)), 2)
        if any(abs(val - ref) <= tol for ref in allowed_pct):
            matched.append(val)
        else:
            unverified.append(val)
            warnings.append(f"Unverified percentage {val:.2f}% not found in config/*.yaml")

    return ValidationResult(
        ok=len(unverified) == 0,
        matched_figures=matched,
        unverified_figures=unverified,
        warnings=warnings,
    )
