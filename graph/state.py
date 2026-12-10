"""Typed, dependency-free contracts shared across NeighborGrid modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


def _positive(name: str, value: float) -> None:
    if value <= 0:
        raise ValueError(f"{name} must be positive")


@dataclass(frozen=True)
class HouseholdConstraints:
    max_buy_inr_per_kwh: float
    min_sell_inr_per_kwh: float

    def __post_init__(self) -> None:
        _positive("max_buy_inr_per_kwh", self.max_buy_inr_per_kwh)
        _positive("min_sell_inr_per_kwh", self.min_sell_inr_per_kwh)


@dataclass
class HouseholdState:
    id: str
    bus: str
    monthly_units_kwh: float
    pv_capacity_kw: float
    battery_capacity_kwh: float
    meter_type: str
    constraints: HouseholdConstraints
    load_kw: float = 0.0
    pv_kw: float = 0.0
    soc: float | None = None

    def __post_init__(self) -> None:
        if not self.id or not self.bus:
            raise ValueError("household id and bus are required")
        if self.monthly_units_kwh < 0 or self.pv_capacity_kw < 0 or self.battery_capacity_kwh < 0:
            raise ValueError("household energy and capacity values cannot be negative")
        if self.meter_type not in {"net_metering", "gross_metering"}:
            raise ValueError("meter_type must be net_metering or gross_metering")


@dataclass(frozen=True)
class Bid:
    household_id: str
    quantity_kwh: float
    price_inr_per_kwh: float

    def __post_init__(self) -> None:
        _positive("bid quantity_kwh", self.quantity_kwh)
        _positive("bid price_inr_per_kwh", self.price_inr_per_kwh)


@dataclass(frozen=True)
class Ask:
    household_id: str
    quantity_kwh: float
    price_inr_per_kwh: float

    def __post_init__(self) -> None:
        _positive("ask quantity_kwh", self.quantity_kwh)
        _positive("ask price_inr_per_kwh", self.price_inr_per_kwh)


@dataclass(frozen=True)
class Trade:
    buyer_id: str
    seller_id: str
    quantity_kwh: float
    price_inr_per_kwh: float

    def __post_init__(self) -> None:
        if self.buyer_id == self.seller_id:
            raise ValueError("a household cannot trade with itself")
        _positive("trade quantity_kwh", self.quantity_kwh)
        _positive("trade price_inr_per_kwh", self.price_inr_per_kwh)


@dataclass(frozen=True)
class PriceBand:
    floor_inr_per_kwh: float
    ceiling_by_household: dict[str, float]
    wheeling_inr_per_kwh: float
    platform_fee_inr_per_kwh: float

    def __post_init__(self) -> None:
        _positive("floor_inr_per_kwh", self.floor_inr_per_kwh)
        _positive("wheeling_inr_per_kwh", self.wheeling_inr_per_kwh)
        _positive("platform_fee_inr_per_kwh", self.platform_fee_inr_per_kwh)
        if any(value <= 0 for value in self.ceiling_by_household.values()):
            raise ValueError("all buyer ceilings must be positive")


@dataclass(frozen=True)
class GridCheck:
    ok: bool
    violations: list[str] = field(default_factory=list)
    max_voltage_pu: float | None = None
    max_loading_percent: float | None = None


@dataclass(frozen=True)
class LedgerEntry:
    interval: int
    trade: Trade
    buyer_charge_inr: float
    seller_credit_inr: float


@dataclass
class GridState:
    t: int
    households: dict[str, HouseholdState]
    price_band: PriceBand | None = None
    bids: list[Bid] = field(default_factory=list)
    asks: list[Ask] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    grid_check: GridCheck | None = None
    iteration: int = 0
    ledger: list[LedgerEntry] = field(default_factory=list)
    explanations: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not 0 <= self.t <= 95:
            raise ValueError("t must be in 0..95")
        if not 0 <= self.iteration <= 2:
            raise ValueError("iteration must be in 0..2")
        if set(self.households) != {household.id for household in self.households.values()}:
            raise ValueError("household mapping keys must match household ids")

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-friendly data for notebook display and later persistence."""
        return asdict(self)
