"""Aggregation strategies that combine normalized scores into one value.

Each aggregator takes ``(value, weight)`` pairs with values in [0, 1] and
returns a combined value in [0, 1]. The same strategies are used for both
levels of the roll-up (criterion -> group, group -> overall), selected by
name in the scoring profile.
"""

from typing import Any, Mapping, Protocol, Sequence, Tuple


WeightedValue = Tuple[float, float]


class Aggregator(Protocol):
    def combine(self, items: Sequence[WeightedValue], options: Mapping[str, Any]) -> float:
        """Combine weighted values in [0, 1] into a single value in [0, 1]."""


class WeightedMeanAggregator:
    """Weighted arithmetic mean: sum(w * v) / sum(w)."""

    def combine(self, items: Sequence[WeightedValue], options: Mapping[str, Any]) -> float:
        total_weight = sum(weight for _, weight in items)
        if not items or total_weight <= 0:
            return 0.0
        return sum(value * weight for value, weight in items) / total_weight


class MinGateAggregator:
    """Weighted mean capped by the weakest item plus a margin.

    One very weak pillar (for example security) limits the overall score:
    ``min(weighted_mean, min(values) + gate_margin / scale)``. ``gate_margin``
    is read from the aggregation options in score units (default 40 of 100).
    """

    def combine(self, items: Sequence[WeightedValue], options: Mapping[str, Any]) -> float:
        if not items:
            return 0.0
        mean = WeightedMeanAggregator().combine(items, options)
        scale = float(options.get("scale", 100.0))
        margin = float(options.get("gate_margin", 40.0)) / scale
        weakest = min(value for value, weight in items if weight > 0) if any(w > 0 for _, w in items) else 0.0
        return min(mean, weakest + margin)


__all__ = ["Aggregator", "MinGateAggregator", "WeightedMeanAggregator"]
