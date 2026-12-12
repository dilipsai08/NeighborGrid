"""Deterministic Grid Guardian verifying physical safety via AC load flow."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from graph.state import GridCheck, Trade
from sim.network import (
    DEFAULT_MAX_LOADING_PERCENT,
    DEFAULT_V_MAX_PU,
    DEFAULT_V_MIN_PU,
    build_cigre_lv_network,
    check_grid,
)


GridChecker = Callable[..., GridCheck]


@dataclass(frozen=True)
class TradeAction:
    trade: Trade
    reason: str
    curtailed_quantity_kwh: float | None = None


@dataclass(frozen=True)
class GuardianDecision:
    grid_check: GridCheck
    approved_trades: list[Trade] = field(default_factory=list)
    curtailed_trades: list[TradeAction] = field(default_factory=list)
    rejected_trades: list[TradeAction] = field(default_factory=list)
    explanation: str = ""


class GridGuardian:
    """Checks physical community net injections and guards market settlement.

    Note: Electricity is not routed from seller to buyer on a shared LV feeder.
    The Guardian verifies the physical net load directly via `sim.network.check_grid()`
    and blocks or curtails unsafe proposed accounting trades before settlement.
    """

    def __init__(
        self,
        households: list[dict[str, Any]],
        v_min_pu: float = DEFAULT_V_MIN_PU,
        v_max_pu: float = DEFAULT_V_MAX_PU,
        max_loading_percent: float = DEFAULT_MAX_LOADING_PERCENT,
        curtail_fraction: float = 0.5,
        checker: GridChecker | None = None,
    ) -> None:
        if not 0.0 < curtail_fraction < 1.0:
            raise ValueError("curtail_fraction must be between 0 and 1")
        self.households = households
        self.v_min_pu = v_min_pu
        self.v_max_pu = v_max_pu
        self.max_loading_percent = max_loading_percent
        self.curtail_fraction = curtail_fraction
        self._checker: GridChecker = checker if checker is not None else check_grid
        self._uses_default_checker = checker is None
        self._network_bundle = build_cigre_lv_network(households) if self._uses_default_checker else None

    def evaluate(
        self,
        net_load_kw: dict[str, float],
        candidate_trades: list[Trade],
        iteration: int = 0,
    ) -> GuardianDecision:
        """Run AC load flow and return approval, curtailment, or rejection decision."""
        if not 0 <= iteration <= 2:
            raise ValueError("iteration must be in 0..2")

        kwargs: dict[str, Any] = {
            "v_min_pu": self.v_min_pu,
            "v_max_pu": self.v_max_pu,
            "max_loading_percent": self.max_loading_percent,
        }
        if self._uses_default_checker and self._network_bundle is not None:
            kwargs["network_bundle"] = self._network_bundle

        grid_check = self._checker(
            net_load_kw,
            self.households,
            **kwargs,
        )

        if grid_check.ok:
            return GuardianDecision(
                grid_check=grid_check,
                approved_trades=list(candidate_trades),
                explanation=(
                    f"Grid safe (max_v={grid_check.max_voltage_pu} pu, "
                    f"max_loading={grid_check.max_loading_percent}%). "
                    f"Approved {len(candidate_trades)} proposed trade(s)."
                ),
            )

        summary = "; ".join(grid_check.violations) or "physical network limit exceeded"
        if iteration < 2:
            curtailed: list[TradeAction] = []
            for trade in candidate_trades:
                new_qty = round(trade.quantity_kwh * self.curtail_fraction, 9)
                curtailed.append(
                    TradeAction(
                        trade=trade,
                        reason=f"curtailed on iteration {iteration} due to grid violation: {summary}",
                        curtailed_quantity_kwh=new_qty if new_qty > 1e-6 else 0.0,
                    )
                )
            explanation = (
                f"Grid violation at iteration {iteration} ({summary}). "
                f"Withholding settlement and requesting re-clear with "
                f"{int(self.curtail_fraction * 100)}% trade curtailment."
            )
            return GuardianDecision(
                grid_check=grid_check,
                approved_trades=[],
                curtailed_trades=curtailed,
                explanation=explanation,
            )

        rejected = [
            TradeAction(
                trade=trade,
                reason=f"rejected at max iteration 2 due to persistent grid violation: {summary}",
            )
            for trade in candidate_trades
        ]
        explanation = (
            f"Grid violation persisted at max iteration 2 ({summary}). "
            f"Rejected {len(rejected)} trade(s); zero unapproved trades settled."
        )
        return GuardianDecision(
            grid_check=grid_check,
            approved_trades=[],
            rejected_trades=rejected,
            explanation=explanation,
        )
