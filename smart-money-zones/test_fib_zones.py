from __future__ import annotations

import unittest
from dataclasses import dataclass, replace

from fib_zones import (
    BreakOfStructure,
    FibZoneConfig,
    Pivot,
    _valid_target,
    build_support_resistance_ladder,
    combine_timeframes,
    detect_fib_zones,
    fib_price,
    wilder_atr,
)
from scan_fib_zones import (
    _build_active_map,
    _cluster_sources,
    _deduplicate_sources_across_timeframes,
    _leg_lifecycle,
    build_timeframe_dataset,
)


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

    def test_bos_target_must_extend_from_the_starting_anchor(self) -> None:
        anchor = Pivot("low", 1, 1, 10.0, 2, 2, 1.0)
        broken = Pivot("high", 2, 2, 9.0, 3, 3, 1.0)
        target = Pivot("high", 4, 4, 9.5, 5, 5, 1.0)
        bos = BreakOfStructure(
            "bullish", 3, 3, 9.2, broken, anchor, 9.0, 1.0
        )

        self.assertFalse(_valid_target(target, bos, CONFIG))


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
        self.assertAlmostEqual(zone.smart_money_zone[0], 9.93)
        self.assertAlmostEqual(zone.smart_money_zone[1], 10.13)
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
        self.assertAlmostEqual(zone.smart_money_zone[1], 10.07)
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
        self.assertEqual(leg["zones"]["institutional"]["code"], "IS")
        self.assertEqual(leg["zones"]["smart_money"]["code"], "SMZ")
        self.assertNotIn("optimal_entry_extension", leg["zones"])
        self.assertEqual(leg["zones"]["smart_money"]["ratios"], [0.786, 0.826])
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

    def test_structural_layer_keeps_primary_and_macro_legs(self) -> None:
        result = detect_fib_zones(
            bearish_bars()
            + [
                bar(10, 8.0, 6.5, 7.0),
                bar(11, 7.5, 6.0, 6.5),
                bar(12, 7.0, 5.0, 5.5),
                bar(13, 6.5, 5.5, 6.0),
            ],
            timeframe="1D",
            symbol="TEST",
            config=CONFIG,
        )

        primary = [leg for leg in result.structural_legs if leg.hierarchy == "primary"]
        macro = [leg for leg in result.structural_legs if leg.hierarchy == "macro"]
        self.assertEqual(len(primary), len(result.zones))
        self.assertTrue(macro)
        self.assertTrue(all(leg.component_count > 1 for leg in macro))
        self.assertTrue(
            all(leg.start_index < leg.end_index for leg in result.structural_legs)
        )
        self.assertTrue(
            all(
                leg.start_price < leg.end_price
                if leg.direction == "bullish"
                else leg.start_price > leg.end_price
                for leg in result.structural_legs
            )
        )

    def test_lifecycle_invalidation_persists_after_price_returns(self) -> None:
        source = bullish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bullish" and item.status == "confirmed"
        ][-1]
        bars = source + [
            bar(10, 13.0, 11.0, 12.0),
            bar(11, 8.8, 8.0, 8.5),
            bar(12, 13.0, 11.0, 12.0),
        ]

        lifecycle = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=False,
        )

        self.assertEqual(lifecycle["structural_status"], "invalidated")
        self.assertEqual(lifecycle["structure_invalidated_S_at"], 11)

    def test_lifecycle_counts_reentry_events_not_overlapping_bars(self) -> None:
        source = bearish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bearish" and item.status == "confirmed"
        ][-1]
        bars = source[:8] + [
            bar(8, 8.5, 7.5, 8.0),
            bar(9, 10.0, 9.0, 9.5),
            bar(10, 10.1, 9.1, 9.6),
            bar(11, 8.5, 7.5, 8.0),
            bar(12, 10.0, 9.0, 9.5),
        ]

        lifecycle = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=False,
        )

        self.assertEqual(lifecycle["entry_area_touch_count"], 2)
        self.assertEqual(lifecycle["entry_area_overlap_bar_count"], 3)

    def test_latest_deep_breach_wins_over_an_earlier_reclaim(self) -> None:
        source = bullish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bullish" and item.status == "confirmed"
        ][-1]
        bars = source + [
            bar(10, 10.0, 9.5, 9.8),
            bar(11, 13.0, 12.0, 12.5),
            bar(12, 10.0, 9.5, 9.8),
        ]

        lifecycle = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=False,
        )

        self.assertEqual(lifecycle["zone_status"], "deep-breached")
        self.assertEqual(lifecycle["fib_0_826_breached_at"], 10)
        self.assertEqual(lifecycle["latest_fib_0_826_breach_at"], 12)
        self.assertEqual(lifecycle["reclaimed_0_618_at"], 11)

    def test_open_bar_cannot_invalidate_confirmed_structure(self) -> None:
        source = bullish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bullish" and item.status == "confirmed"
        ][-1]
        bars = source + [bar(10, 8.8, 8.0, 8.5)]

        provisional = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=True,
        )
        completed = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=False,
        )

        self.assertEqual(provisional["structural_status"], "active")
        self.assertEqual(completed["structural_status"], "invalidated")

    def test_completed_confirmation_bar_can_invalidate_structure(self) -> None:
        source = bullish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bullish" and item.status == "confirmed"
        ][-1]
        leg = replace(leg, confirmed_index=10, end_confirmed_at=10)
        bars = source + [
            bar(10, 8.8, 8.0, 8.5),
            bar(11, 13.0, 11.0, 12.0),
        ]

        lifecycle = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=False,
        )

        self.assertEqual(lifecycle["structure_invalidated_S_at"], 10)

    def test_active_map_deduplicates_identical_anchor_pairs(self) -> None:
        source = bearish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=False
        )
        selected = dataset["active_map"]["sources"]
        anchor_pairs = {
            (
                item["direction"],
                item["anchors"]["S"]["price"],
                item["anchors"]["T"]["price"],
            )
            for item in selected
        }
        self.assertEqual(len(anchor_pairs), len(selected))

    def test_active_map_separates_developing_anchor_from_confirmed_map(self) -> None:
        source = bearish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=True
        )

        self.assertTrue(dataset["active_map"]["developing_preview"])
        self.assertTrue(
            all(
                item["lifecycle"]["anchor_status"] == "confirmed"
                for item in dataset["active_map"]["sources"]
            )
        )

    def test_cluster_reports_strongest_partial_overlap(self) -> None:
        def source(source_id: str, lower: float, upper: float) -> dict:
            return {
                "source_id": source_id,
                "timeframe": "1W",
                "hierarchy": "primary",
                "priority": 1.0,
                "distance_from_price": 0.0,
                "entry_area": {"lower": lower, "upper": upper},
            }

        clusters = _cluster_sources(
            [source("a", 10.0, 20.0), source("b", 15.0, 25.0), source("c", 18.0, 22.0)],
            current_price=17.0,
            role="support",
        )

        self.assertEqual(clusters[0]["range"], {"lower": 10.0, "upper": 25.0})
        self.assertEqual(
            clusters[0]["display_ranges"],
            [{"lower": 18.0, "upper": 20.0}],
        )
        self.assertEqual(clusters[0]["peak_source_count"], 3)

    def test_failed_support_is_not_reported_as_support(self) -> None:
        def leg(direction: str, lower: float, upper: float) -> dict:
            return {
                "leg_id": direction,
                "timeframe": "1D",
                "direction": direction,
                "status": "confirmed",
                "hierarchy": "tactical",
                "anchors": {
                    "S": {"price": 5.0, "timestamp": 1},
                    "T": {"price": 15.0, "timestamp": 2},
                },
                "zones": {
                    "institutional": {"lower": lower, "upper": upper},
                    "smart_money": {"lower": lower, "upper": upper},
                },
                "reference_levels": {},
                "lifecycle": {
                    "structural_status": "active",
                    "zone_status": "deep-breached",
                    "anchor_status": "confirmed",
                },
            }

        active_map = _build_active_map(
            "1D",
            11.0,
            [leg("bullish", 10.0, 12.0)],
            [],
        )

        self.assertEqual(active_map["supports"], [])
        self.assertEqual(
            active_map["role_transitions"][0]["current_role"],
            "failed-support-overhead",
        )

    def test_open_price_beyond_zone_does_not_preempt_completed_bar_lifecycle(self) -> None:
        def leg() -> dict:
            return {
                "leg_id": "bullish",
                "timeframe": "1W",
                "direction": "bullish",
                "status": "confirmed",
                "hierarchy": "tactical",
                "anchors": {
                    "S": {"price": 5.0, "timestamp": 1},
                    "T": {"price": 15.0, "timestamp": 2},
                },
                "zones": {
                    "institutional": {"lower": 10.0, "upper": 12.0},
                    "smart_money": {"lower": 9.5, "upper": 10.0},
                },
                "reference_levels": {},
                "lifecycle": {
                    "structural_status": "active",
                    "zone_status": "pristine",
                    "anchor_status": "confirmed",
                },
            }

        active_map = _build_active_map("1W", 9.0, [leg()], [])

        self.assertEqual(len(active_map["supports"]), 1)
        self.assertEqual(active_map["role_transitions"], [])

    def test_cross_timeframe_identical_anchors_count_once(self) -> None:
        def source(timeframe: str) -> dict:
            return {
                "source_id": timeframe,
                "timeframe": timeframe,
                "direction": "bullish",
                "priority": 3.0,
                "anchors": {
                    "S": {"price": 10.0},
                    "T": {"price": 20.0},
                },
            }

        selected = _deduplicate_sources_across_timeframes(
            [source("1D"), source("1W"), source("1M")]
        )

        self.assertEqual([item["timeframe"] for item in selected], ["1M"])


if __name__ == "__main__":
    unittest.main()
