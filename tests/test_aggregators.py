"""Tests for the aggregation strategies."""

import unittest

from archguard.scoring.aggregators import MinGateAggregator, WeightedMeanAggregator


class AggregatorTests(unittest.TestCase):
    def test_weighted_mean(self) -> None:
        aggregator = WeightedMeanAggregator()
        self.assertAlmostEqual(aggregator.combine([(1.0, 1), (0.0, 1)], {}), 0.5)
        self.assertAlmostEqual(aggregator.combine([(1.0, 3), (0.0, 1)], {}), 0.75)
        self.assertEqual(aggregator.combine([], {}), 0.0)
        self.assertEqual(aggregator.combine([(1.0, 0)], {}), 0.0)

    def test_min_gate_caps_by_weakest_item(self) -> None:
        aggregator = MinGateAggregator()
        items = [(1.0, 1), (1.0, 1), (0.0, 1)]
        # Mean is 0.667, but the weakest (0.0) plus a 40/100 margin caps it at 0.4.
        self.assertAlmostEqual(aggregator.combine(items, {"scale": 100, "gate_margin": 40}), 0.4)
        # A generous margin leaves the mean unchanged.
        self.assertAlmostEqual(aggregator.combine(items, {"scale": 100, "gate_margin": 90}), 2 / 3)

    def test_min_gate_ignores_zero_weight_items(self) -> None:
        aggregator = MinGateAggregator()
        self.assertAlmostEqual(aggregator.combine([(1.0, 1), (0.0, 0)], {"gate_margin": 10}), 1.0)


if __name__ == "__main__":
    unittest.main()
