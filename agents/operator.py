"""Deterministic Market Operator wrapping double auction and approved settlement."""

from __future__ import annotations

from typing import Any

from graph.state import Ask, Bid, LedgerEntry, PriceBand, Trade
from market.double_auction import AuctionResult, RejectedOrder, clear_double_auction
from market.settlement import SQLiteLedger, settle_trades


class MarketOperator:
    """Clears eligible orders inside the policy price band and settles approved trades."""

    def __init__(self, charges: dict[str, Any]) -> None:
        self.charges = charges

    def clear(
        self,
        bids: list[Bid],
        asks: list[Ask],
        price_band: PriceBand,
        remaining_seller_caps: dict[str, float] | None = None,
        eps: float = 1e-9,
    ) -> AuctionResult:
        """Apply remaining daily seller caps deterministically and run double auction."""
        capped_asks: list[Ask] = []
        cap_rejected: list[RejectedOrder] = []

        for ask in asks:
            if remaining_seller_caps is None:
                capped_asks.append(ask)
                continue
            cap = max(0.0, float(remaining_seller_caps.get(ask.household_id, 0.0)))
            if cap <= eps:
                cap_rejected.append(
                    RejectedOrder(
                        side="ask",
                        household_id=ask.household_id,
                        quantity_kwh=ask.quantity_kwh,
                        price_inr_per_kwh=ask.price_inr_per_kwh,
                        reason="daily seller cap exhausted",
                    )
                )
                continue
            qty = min(ask.quantity_kwh, cap)
            capped_asks.append(
                Ask(
                    household_id=ask.household_id,
                    quantity_kwh=round(qty, 9),
                    price_inr_per_kwh=ask.price_inr_per_kwh,
                )
            )

        result = clear_double_auction(bids, capped_asks, price_band, eps=eps)
        if not cap_rejected:
            return result
        return AuctionResult(
            trades=result.trades,
            unmatched_bids=result.unmatched_bids,
            unmatched_asks=result.unmatched_asks,
            rejected_orders=cap_rejected + result.rejected_orders,
        )

    def settle(
        self,
        interval: int,
        approved_trades: list[Trade],
        ledger: SQLiteLedger | None = None,
        iteration: int = 0,
        status: str = "settled",
    ) -> list[LedgerEntry]:
        """Settle only Guardian-approved trades and optionally append to SQLiteLedger."""
        entries = settle_trades(interval, approved_trades, self.charges)
        if ledger is not None and entries:
            ledger.append(entries, iteration=iteration, status=status)
        return entries
