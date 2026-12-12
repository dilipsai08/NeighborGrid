"""Deterministic, price-band-constrained double auction clearing engine."""

from __future__ import annotations

from dataclasses import dataclass, field

from graph.state import Ask, Bid, PriceBand, Trade


@dataclass(frozen=True)
class RejectedOrder:
    side: str
    household_id: str
    quantity_kwh: float
    price_inr_per_kwh: float
    reason: str


@dataclass(frozen=True)
class AuctionResult:
    trades: list[Trade] = field(default_factory=list)
    unmatched_bids: list[Bid] = field(default_factory=list)
    unmatched_asks: list[Ask] = field(default_factory=list)
    rejected_orders: list[RejectedOrder] = field(default_factory=list)


def clear_double_auction(
    bids: list[Bid],
    asks: list[Ask],
    price_band: PriceBand,
    eps: float = 1e-9,
) -> AuctionResult:
    """Clear buyer bids against seller asks deterministically using midpoint pricing.

    Rules:
    - Asks below `price_band.floor_inr_per_kwh` are rejected.
    - Bids with no entry in `price_band.ceiling_by_household` or priced above that
      ceiling are rejected.
    - Valid bids sort by (-price, household_id); valid asks sort by (price, household_id).
    - Self-trades (`buyer_id == seller_id`) are skipped.
    - Pay-as-matched clearing price is the midpoint `(bid.price + ask.price) / 2`.
    """
    rejected: list[RejectedOrder] = []
    valid_bids: list[list[object]] = []
    valid_asks: list[list[object]] = []

    for bid in bids:
        ceiling = price_band.ceiling_by_household.get(bid.household_id)
        if ceiling is None:
            rejected.append(
                RejectedOrder(
                    side="bid",
                    household_id=bid.household_id,
                    quantity_kwh=bid.quantity_kwh,
                    price_inr_per_kwh=bid.price_inr_per_kwh,
                    reason="missing buyer price ceiling",
                )
            )
            continue
        if bid.price_inr_per_kwh > ceiling + eps:
            rejected.append(
                RejectedOrder(
                    side="bid",
                    household_id=bid.household_id,
                    quantity_kwh=bid.quantity_kwh,
                    price_inr_per_kwh=bid.price_inr_per_kwh,
                    reason=(
                        f"bid price {bid.price_inr_per_kwh:.2f} exceeds ceiling {ceiling:.2f}"
                    ),
                )
            )
            continue
        valid_bids.append([bid.household_id, bid.quantity_kwh, bid.price_inr_per_kwh])

    for ask in asks:
        if ask.price_inr_per_kwh < price_band.floor_inr_per_kwh - eps:
            rejected.append(
                RejectedOrder(
                    side="ask",
                    household_id=ask.household_id,
                    quantity_kwh=ask.quantity_kwh,
                    price_inr_per_kwh=ask.price_inr_per_kwh,
                    reason=(
                        f"ask price {ask.price_inr_per_kwh:.2f} below floor "
                        f"{price_band.floor_inr_per_kwh:.2f}"
                    ),
                )
            )
            continue
        valid_asks.append([ask.household_id, ask.quantity_kwh, ask.price_inr_per_kwh])

    valid_bids.sort(key=lambda item: (-float(item[2]), str(item[0])))
    valid_asks.sort(key=lambda item: (float(item[2]), str(item[0])))

    trades: list[Trade] = []
    for bid_item in valid_bids:
        buyer_id = str(bid_item[0])
        bid_qty = float(bid_item[1])
        bid_price = float(bid_item[2])
        if bid_qty <= eps:
            continue

        for ask_item in valid_asks:
            seller_id = str(ask_item[0])
            ask_qty = float(ask_item[1])
            ask_price = float(ask_item[2])
            if ask_qty <= eps:
                continue
            if buyer_id == seller_id:
                continue
            if bid_price + eps < ask_price:
                break

            matched_qty = min(bid_qty, ask_qty)
            clearing_price = round((bid_price + ask_price) / 2.0, 6)
            trades.append(
                Trade(
                    buyer_id=buyer_id,
                    seller_id=seller_id,
                    quantity_kwh=round(matched_qty, 9),
                    price_inr_per_kwh=clearing_price,
                )
            )
            bid_qty -= matched_qty
            ask_item[1] = ask_qty - matched_qty
            if bid_qty <= eps:
                bid_qty = 0.0
                break

        bid_item[1] = bid_qty

    unmatched_bids = [
        Bid(
            household_id=str(item[0]),
            quantity_kwh=round(float(item[1]), 9),
            price_inr_per_kwh=float(item[2]),
        )
        for item in valid_bids
        if float(item[1]) > eps
    ]
    unmatched_asks = [
        Ask(
            household_id=str(item[0]),
            quantity_kwh=round(float(item[1]), 9),
            price_inr_per_kwh=float(item[2]),
        )
        for item in valid_asks
        if float(item[1]) > eps
    ]

    return AuctionResult(
        trades=trades,
        unmatched_bids=unmatched_bids,
        unmatched_asks=unmatched_asks,
        rejected_orders=rejected,
    )
