from __future__ import annotations

import unittest
from dataclasses import dataclass

from fib_zones import (
    FibZoneConfig,
    build_support_resistance_ladder,
    combine_timeframes,
    detect_fib_zones,
    fib_price,
    wilder_atr,
)
from scan_fib_zones import build_timeframe_dataset


@dataclass(frozen=True)
class Bar:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 1.0


CONFIG = FibZoneConfig(
    pivot_left=1,
    pivot_right=1,
    atr_length=2,
    minimum_swing_atr=0,
    bos_atr_buffer=0,
)


def bar(index: int, high: float, low: float, close: float) -> Bar:
    return Bar(index, close, high, low, close)


def bearish_bars() -> list[Bar]:
    return [
        bar(0, 10.0, 9.0, 9.5),
        bar(1, 12.0, 9.5, 11.0),
        bar(2, 10.5, 8.0, 8.8),
        bar(3, 11.0, 8.8, 10.4),
        bar(4, 10.0, 8.5, 9.0),
        bar(5, 9.0, 7.0, 7.5),
        bar(6, 8.0, 6.0, 6.5),
        bar(7, 7.5, 6.2, 7.0),
        bar(8, 9.2, 7.0, 8.8),
        bar(9, 10.05, 8.5, 9.9),
    ]


def bullish_bars() -> list[Bar]:
    source = bearish_bars()
    return [
        Bar(
            timestamp=item.timestamp,
            open=20.0 - item.open,
            high=20.0 - item.low,
            low=20.0 - item.high,
            close=20.0 - item.close,
            volume=item.volume,
        )
        for item in source
    ]


class FibGeometryTest(unittest.TestCase):
    def test_course_geometry_is_mirrored_by_direction(self) -> None:
        self.assertAlmostEqual(fib_price(100, 50, 0.618), 80.9)
        self.assertAlmostEqual(fib_price(50, 100, 0.618), 69.1)

    def test_wilder_atr_warms_up_without_future_data(self) -> None:
        values = wilder_atr(bearish_bars(), length=2)
        self.assertIsNone(values[0])
        self.assertAlmostEqual(values[1], 1.75)
        self.assertAlmostEqual(values[2], 2.375)


class DetectionTest(unittest.TestCase):
    def test_bearish_setup_anchors_latest_high_and_generates_short(self) -> None:
        result = detect_fib_zones(bearish_bars(), timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(zone.direction, "bearish")
        self.assertEqual(zone.start_index, 3)
        self.assertEqual(zone.start_price, 11.0)
        self.assertEqual(zone.target_index, 6)
        self.assertEqual(zone.target_price, 6.0)
        self.assertEqual(zone.bos_index, 5)
        self.assertEqual(zone.confirmed_index, 7)
        self.assertAlmostEqual(zone.institutional_zone[0], 9.09)
        self.assertAlmostEqual(zone.institutional_zone[1], 9.93)
        self.assertAlmostEqual(zone.smart_money_zone[0], 9.09)
        self.assertAlmostEqual(zone.smart_money_zone[1], 10.13)
        self.assertAlmostEqual(zone.optimal_entry_zone[0], 9.93)
        self.assertAlmostEqual(zone.optimal_entry_zone[1], 10.13)
        self.assertEqual(zone.recommendation, "short")
        self.assertEqual(zone.status, "entry-ready")
        self.assertEqual(zone.tight_stop, zone.smart_money_zone[1])
        self.assertEqual(zone.structural_invalidation, 11.0)
        self.assertAlmostEqual(zone.emergency_10pct_stop, 11.033)

    def test_bullish_setup_is_exact_mirror_and_generates_long(self) -> None:
        result = detect_fib_zones(bullish_bars(), timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(zone.direction, "bullish")
        self.assertEqual(zone.start_price, 9.0)
        self.assertEqual(zone.target_price, 14.0)
        self.assertEqual(zone.recommendation, "long")
        self.assertEqual(zone.status, "entry-ready")
        self.assertAlmostEqual(zone.smart_money_zone[0], 9.87)
        self.assertAlmostEqual(zone.smart_money_zone[1], 10.91)
        self.assertAlmostEqual(zone.optimal_entry_zone[0], 9.87)
        self.assertAlmostEqual(zone.optimal_entry_zone[1], 10.07)
        self.assertAlmostEqual(zone.emergency_10pct_stop, 8.973)

    def test_endpoint_requires_right_side_confirmation(self) -> None:
        before_confirmation = detect_fib_zones(
            bearish_bars()[:7], timeframe="1D", config=CONFIG
        )
        after_confirmation = detect_fib_zones(
            bearish_bars()[:8], timeframe="1D", config=CONFIG
        )

        self.assertEqual(before_confirmation.zones, ())
        self.assertEqual(len(after_confirmation.zones), 1)
        self.assertEqual(after_confirmation.zones[0].confirmed_index, 7)

    def test_historical_prefix_does_not_change_confirmed_events(self) -> None:
        full = detect_fib_zones(bearish_bars(), timeframe="1D", config=CONFIG)
        for length in range(1, len(bearish_bars()) + 1):
            prefix = detect_fib_zones(
                bearish_bars()[:length], timeframe="1D", config=CONFIG
            )
            expected_pivots = tuple(
                pivot for pivot in full.pivots if pivot.confirmed_index < length
            )
            expected_breaks = tuple(
                event for event in full.breaks_of_structure if event.index < length
            )
            self.assertEqual(prefix.pivots, expected_pivots)
            self.assertEqual(prefix.breaks_of_structure, expected_breaks)

    def test_tight_stop_is_trade_failure_not_structural_failure(self) -> None:
        bars = bearish_bars() + [bar(10, 10.3, 9.5, 10.2)]
        result = detect_fib_zones(bars, timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(zone.status, "tight-stop-breached")
        self.assertEqual(zone.trade_outcome, "stopped")
        self.assertEqual(zone.recommendation, "no-trade")
        self.assertEqual(zone.tight_stop_breached_at, 10)
        self.assertIsNone(zone.structurally_invalidated_at)

    def test_minor_countertrend_bos_does_not_flip_structural_trend(self) -> None:
        bars = bearish_bars()[:8] + [
            bar(8, 8.5, 7.0, 8.0),
            bar(9, 8.0, 7.2, 7.5),
            bar(10, 9.2, 7.5, 8.8),
        ]
        result = detect_fib_zones(bars, timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(result.current_trend, "bearish")
        self.assertIsNone(zone.trend_changed_at)
        self.assertEqual(zone.status, "active")

    def test_structural_invalidation_is_separate_from_tight_stop(self) -> None:
        bars = bearish_bars() + [bar(10, 11.5, 10.5, 11.2)]
        result = detect_fib_zones(bars, timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(zone.status, "structurally-invalidated")
        self.assertEqual(zone.structurally_invalidated_at, 10)

    def test_target_is_only_counted_after_entry_bar(self) -> None:
        bars = bearish_bars() + [bar(10, 10.0, 5.8, 7.0)]
        result = detect_fib_zones(bars, timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(zone.status, "target-reached")
        self.assertEqual(zone.trade_outcome, "target-reached")
        self.assertEqual(zone.target_reached_at, 10)

    def test_target_freezes_lifecycle_before_later_reversal(self) -> None:
        bars = bearish_bars() + [
            bar(10, 10.0, 5.8, 7.0),
            bar(11, 11.5, 10.5, 11.2),
        ]
        result = detect_fib_zones(bars, timeframe="1D", config=CONFIG)
        zone = result.zones[-1]

        self.assertEqual(zone.status, "target-reached")
        self.assertIsNone(zone.tight_stop_breached_at)
        self.assertIsNone(zone.structurally_invalidated_at)

    def test_higher_timeframe_conflict_vetoes_execution_signal(self) -> None:
        execution = detect_fib_zones(
            bearish_bars(), timeframe="1D", symbol="TEST", config=CONFIG
        )
        context = detect_fib_zones(
            bullish_bars(), timeframe="1W", symbol="TEST", config=CONFIG
        )
        decision = combine_timeframes(execution, [context])

        self.assertEqual(decision.direction, "bearish")
        self.assertEqual(decision.recommendation, "no-trade")
        self.assertIn("HIGHER_TIMEFRAME_VETO", decision.reason_codes)

    def test_aligned_higher_timeframe_preserves_execution_signal(self) -> None:
        execution = detect_fib_zones(
            bearish_bars(), timeframe="1D", symbol="TEST", config=CONFIG
        )
        context = detect_fib_zones(
            bearish_bars(), timeframe="1W", symbol="TEST", config=CONFIG
        )
        decision = combine_timeframes(execution, [context])

        self.assertEqual(decision.recommendation, "short")
        self.assertEqual(decision.tight_stop, execution.zones[-1].tight_stop)

    def test_ladder_classifies_and_ranks_timeframe_confluence(self) -> None:
        weekly = detect_fib_zones(
            bullish_bars(), timeframe="1W", symbol="TEST", config=CONFIG
        )
        monthly = detect_fib_zones(
            bullish_bars(), timeframe="1M", symbol="TEST", config=CONFIG
        )
        ladder = build_support_resistance_ladder([weekly, monthly], 10.0)

        self.assertEqual(ladder.resistances, ())
        self.assertEqual(ladder.supports[0].relation, "at-price")
        self.assertEqual(ladder.supports[0].strength, "critical")
        self.assertAlmostEqual(ladder.supports[0].score, 8.75)
        self.assertEqual(ladder.supports[0].timeframes, ("1M", "1W"))
        self.assertEqual(ladder.upside_targets[0].price, 14.0)
        self.assertEqual(ladder.upside_targets[0].strength, "critical")

    def test_ladder_excludes_stopped_setup(self) -> None:
        stopped = detect_fib_zones(
            bearish_bars() + [bar(10, 10.3, 9.5, 10.2)],
            timeframe="1D",
            symbol="TEST",
            config=CONFIG,
        )
        ladder = build_support_resistance_ladder([stopped], 10.2)

        self.assertEqual(ladder.resistances, ())
        self.assertEqual(ladder.downside_targets, ())

    def test_datasource_exposes_levels_without_recommendation(self) -> None:
        bars = bearish_bars()
        result = detect_fib_zones(
            bars, timeframe="1D", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset("TEST", "1D", bars, result, recent=1)
        leg = next(
            item
            for item in dataset["legs"]
            if item["direction"] == "bearish"
            and item["is_latest_confirmed_for_direction"]
        )

        self.assertNotIn("setups", dataset)
        self.assertNotIn("recommendation", dataset)
        self.assertNotIn("recommendation", leg)
        self.assertEqual(leg["zones"]["institutional_core"]["code"], "IS")
        self.assertEqual(leg["zones"]["smart_money"]["code"], "SMZ")
        self.assertEqual(leg["zones"]["optimal_entry_extension"]["code"], "OTE")
        self.assertEqual(leg["zones"]["smart_money"]["ratios"], [0.618, 0.826])
        self.assertEqual(
            [level["ratio"] for level in leg["fib_levels"]],
            [0.0, 0.618, 0.786, 0.826, 1.0],
        )
        self.assertEqual(
            {item["direction"] for item in dataset["legs"]},
            {"bullish", "bearish"},
        )
        self.assertTrue(any(item["is_current_developing"] for item in dataset["legs"]))

    def test_swing_legs_keep_both_directions_and_developing_endpoint(self) -> None:
        result = detect_fib_zones(
            bearish_bars(), timeframe="1D", symbol="TEST", config=CONFIG
        )
        latest_confirmed_bullish = [
            leg
            for leg in result.swing_legs
            if leg.direction == "bullish" and leg.status == "confirmed"
        ][-1]
        latest_confirmed_bearish = [
            leg
            for leg in result.swing_legs
            if leg.direction == "bearish" and leg.status == "confirmed"
        ][-1]
        developing = result.swing_legs[-1]

        self.assertEqual(
            (latest_confirmed_bullish.start_price, latest_confirmed_bullish.end_price),
            (8.0, 11.0),
        )
        self.assertEqual(
            (latest_confirmed_bearish.start_price, latest_confirmed_bearish.end_price),
            (11.0, 6.0),
        )
        self.assertEqual(developing.direction, "bullish")
        self.assertEqual(developing.status, "developing")
        self.assertEqual((developing.start_price, developing.end_price), (6.0, 10.05))


if __name__ == "__main__":
    unittest.main()
