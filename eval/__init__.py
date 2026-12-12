"""Evaluation metrics and baseline comparisons for NeighborGrid."""

from eval.baselines import BaselineResult, evaluate_day
from eval.metrics import gini_coefficient, solar_self_consumption_pct
from eval.scenarios import DEFAULT_SCENARIOS, evaluate_scenarios

__all__ = [
    "BaselineResult",
    "DEFAULT_SCENARIOS",
    "evaluate_day",
    "evaluate_scenarios",
    "gini_coefficient",
    "solar_self_consumption_pct",
]
