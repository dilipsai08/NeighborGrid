"""NeighborGrid Market Layer (accounting, clearing, and append-only settlement)."""

from market.double_auction import AuctionResult, RejectedOrder, clear_double_auction
from market.pricing import (
    build_price_band,
    daily_trade_cap_kwh,
    marginal_slab_rate,
    tod_adjustment,
)
from market.settlement import (
    FeeSchedule,
    SQLiteLedger,
    extract_fee_schedule,
    settle_trades,
    summarize_settlement,
)

__all__ = [
    "AuctionResult",
    "FeeSchedule",
    "RejectedOrder",
    "SQLiteLedger",
    "build_price_band",
    "clear_double_auction",
    "daily_trade_cap_kwh",
    "extract_fee_schedule",
    "marginal_slab_rate",
    "settle_trades",
    "summarize_settlement",
    "tod_adjustment",
]
