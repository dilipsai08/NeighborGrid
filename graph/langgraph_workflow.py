"""LangGraph StateGraph wrapper over NeighborGrid's four deterministic agents.

Uses `langgraph.graph.StateGraph` when installed; falls back to executing the
exact same node functions in pure Python so tests work in minimal environments.
"""

from __future__ import annotations

from typing import Any, TypedDict

from agents.guardian import GridGuardian, GuardianDecision
from agents.household import HouseholdAgent
from agents.operator import MarketOperator
from agents.policy_rag import PolicyTariffAgent
from graph.state import Ask, Bid, GridCheck, HouseholdState, LedgerEntry, PriceBand, Trade
from graph.workflow import IntervalReport, _curtail_orders
from market.settlement import SQLiteLedger


class _LGState(TypedDict):
    t: int
    households: dict[str, HouseholdState]
    price_band: PriceBand | None
    bids: list[Bid]
    asks: list[Ask]
    working_bids: list[Bid]
    working_asks: list[Ask]
    trades: list[Trade]
    grid_check: GridCheck | None
    decision: GuardianDecision | None
    iteration: int
    recleared: bool
    outcome: str
    ledger: list[LedgerEntry]
    explanations: list[str]
    remaining_caps: dict[str, float]


def run_interval_langgraph(
    t: int,
    households: dict[str, HouseholdState],
    policy_agent: PolicyTariffAgent,
    household_agent: HouseholdAgent,
    operator: MarketOperator,
    guardian: GridGuardian,
    remaining_daily_caps: dict[str, float],
    ledger: SQLiteLedger | None = None,
    interval_hours: float = 0.25,
) -> IntervalReport:
    """Execute one 15-minute interval through the LangGraph-compatible StateGraph."""

    def policy_node(state: _LGState) -> _LGState:
        state["price_band"] = policy_agent.get_price_band(state["t"])
        return state

    def household_node(state: _LGState) -> _LGState:
        band = state["price_band"]
        assert band is not None
        bids: list[Bid] = []
        asks: list[Ask] = []
        for hid in sorted(state["households"]):
            order = household_agent.submit_order(
                household=state["households"][hid],
                price_band=band,
                interval_hours=interval_hours,
                remaining_daily_cap_kwh=state["remaining_caps"].get(hid),
            )
            if isinstance(order, Bid):
                bids.append(order)
            elif isinstance(order, Ask):
                asks.append(order)
        state["bids"] = bids
        state["asks"] = asks
        state["working_bids"] = list(bids)
        state["working_asks"] = list(asks)
        return state

    def operator_node(state: _LGState) -> _LGState:
        band = state["price_band"]
        assert band is not None
        result = operator.clear(
            bids=state["working_bids"],
            asks=state["working_asks"],
            price_band=band,
            remaining_seller_caps=state["remaining_caps"],
        )
        state["trades"] = result.trades
        return state

    def guardian_node(state: _LGState) -> _LGState:
        net_load = {hid: h.load_kw - h.pv_kw for hid, h in state["households"].items()}
        decision = guardian.evaluate(
            net_load_kw=net_load,
            candidate_trades=state["trades"],
            iteration=state["iteration"],
        )
        state["decision"] = decision
        state["grid_check"] = decision.grid_check
        state["explanations"].append(decision.explanation)
        return state

    def curtail_node(state: _LGState) -> _LGState:
        new_bids, new_asks = _curtail_orders(
            state["working_bids"],
            state["working_asks"],
            guardian.curtail_fraction,
        )
        state["working_bids"] = new_bids
        state["working_asks"] = new_asks
        state["iteration"] += 1
        state["recleared"] = True
        return state

    def settle_node(state: _LGState) -> _LGState:
        decision = state["decision"]
        assert decision is not None
        state["trades"] = decision.approved_trades
        if decision.approved_trades:
            entries = operator.settle(
                interval=state["t"],
                approved_trades=decision.approved_trades,
                ledger=ledger,
                iteration=state["iteration"],
                status="settled",
            )
            state["ledger"] = entries
            for trade in decision.approved_trades:
                state["remaining_caps"][trade.seller_id] = max(
                    0.0,
                    state["remaining_caps"].get(trade.seller_id, 0.0) - trade.quantity_kwh,
                )
            state["outcome"] = "settled"
        else:
            state["outcome"] = "no_deal"
        return state

    def reject_node(state: _LGState) -> _LGState:
        state["trades"] = []
        state["ledger"] = []
        state["outcome"] = "rejected"
        return state

    def should_reclear(state: _LGState) -> str:
        check = state["grid_check"]
        if check is not None and check.ok:
            return "settle"
        if state["iteration"] < 2:
            return "curtail"
        return "reject"

    initial: _LGState = {
        "t": t,
        "households": households,
        "price_band": None,
        "bids": [],
        "asks": [],
        "working_bids": [],
        "working_asks": [],
        "trades": [],
        "grid_check": None,
        "decision": None,
        "iteration": 0,
        "recleared": False,
        "outcome": "no_deal",
        "ledger": [],
        "explanations": [],
        "remaining_caps": remaining_daily_caps,
    }

    try:
        from langgraph.graph import END, StateGraph  # type: ignore[import-not-found]
    except ImportError:
        state = policy_node(initial)
        state = household_node(state)
        while True:
            state = operator_node(state)
            state = guardian_node(state)
            branch = should_reclear(state)
            if branch == "settle":
                state = settle_node(state)
                break
            if branch == "reject":
                state = reject_node(state)
                break
            state = curtail_node(state)
    else:
        graph = StateGraph(_LGState)
        graph.add_node("policy", policy_node)
        graph.add_node("household", household_node)
        graph.add_node("operator", operator_node)
        graph.add_node("guardian", guardian_node)
        graph.add_node("curtail", curtail_node)
        graph.add_node("settle", settle_node)
        graph.add_node("reject", reject_node)

        graph.set_entry_point("policy")
        graph.add_edge("policy", "household")
        graph.add_edge("household", "operator")
        graph.add_edge("operator", "guardian")
        graph.add_conditional_edges(
            "guardian",
            should_reclear,
            {"settle": "settle", "curtail": "curtail", "reject": "reject"},
        )
        graph.add_edge("curtail", "operator")
        graph.add_edge("settle", END)
        graph.add_edge("reject", END)

        app = graph.compile()
        state = app.invoke(initial)

    traded_kwh = round(sum(tr.quantity_kwh for tr in state["trades"]), 6)
    return IntervalReport(
        t=t,
        outcome=state["outcome"],
        iterations_used=state["iteration"] + 1,
        recleared=state["recleared"],
        trade_count=len(state["trades"]),
        traded_kwh=traded_kwh,
        grid_check=state["grid_check"] or GridCheck(ok=True),
        explanations=state["explanations"],
    )


def langgraph_available() -> bool:
    """Return True if the `langgraph` package is installed in this environment."""
    try:
        import langgraph  # type: ignore[import-not-found] # noqa: F401
    except ImportError:
        return False
    return True
