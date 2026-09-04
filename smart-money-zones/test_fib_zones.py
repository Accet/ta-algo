from __future__ import annotations

import unittest
from dataclasses import dataclass, replace
from datetime import datetime, timezone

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
    _analysis_hierarchy,
    _build_active_map,
    _cluster_sources,
    _deduplicate_sources_across_timeframes,
    _entry_confirmation,
    _leg_lifecycle,
    _macro_decision_usage,
    _mark_weekly_internal_market_structure,
    _retain_farthest_target_per_origin,
    _skips_confirmed_directional_extreme,
    _suppress_superseded_internal_sources,
    build_cross_timeframe_active_map,
    build_timeframe_dataset,
    last_bar_may_be_open,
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


def nbis_like_weekly_bars() -> list[Bar]:
    return [
        bar(0, 116.57, 86.50, 112.95),
        bar(1, 132.30, 112.634, 117.62),
        bar(2, 121.31, 100.27, 100.82),
        bar(3, 108.96, 89.6525, 108.82),
        bar(4, 149.82, 107.45, 144.97),
        bar(5, 168.71, 142.30, 157.14),
        bar(6, 167.43, 145.81, 147.16),
        bar(7, 156.00, 132.70, 154.49),
        bar(8, 197.89, 159.70, 177.05),
        bar(9, 233.7299, 172.25, 219.94),
        bar(10, 226.81, 183.00, 214.77),
        bar(11, 233.60, 198.31, 231.09),
        bar(12, 278.8399, 216.69, 227.81),
        bar(13, 243.59, 200.30, 232.36),
        bar(14, 298.80, 245.24, 286.69),
        bar(15, 299.86, 234.40, 240.30),
        bar(16, 290.60, 207.299, 215.62),
        bar(17, 229.499, 192.67, 219.65),
        bar(18, 222.75, 164.31, 177.71),
        bar(19, 230.30, 179.08, 187.77),
        bar(20, 204.5659, 145.80, 190.41),
        bar(21, 229.47, 176.25, 187.97),
        bar(22, 278.66, 183.11, 277.68),
        bar(23, 280.83, 212.04, 219.13),
        bar(24, 228.50, 201.8906, 209.18),
        bar(25, 208.88, 194.80, 199.54),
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


class AnalysisHierarchyTest(unittest.TestCase):
    def internal_source(
        self,
        source_id: str,
        direction: str,
        start_index: int,
        start: float,
        target_index: int,
        target: float,
    ) -> dict:
        return {
            "source_id": source_id,
            "timeframe": "1W",
            "direction": direction,
            "hierarchy": "tactical",
            "priority": float(start_index),
            "anchors": {
                "S": {
                    "index": start_index,
                    "price": start,
                    "confirmed_at": start_index + 1,
                },
                "T": {"index": target_index, "price": target},
            },
            "entry_area": {"lower": 1.0, "upper": 2.0},
            "smart_money": {"lower": 1.0, "upper": 1.5},
            "institutional": {"lower": 1.5, "upper": 2.0},
            "reference_levels": {},
            "lifecycle": {},
            "current_observation": {},
            "signal": {},
            "risk_levels": {},
        }

    def test_relaxed_weekly_internal_does_not_fill_strict_slot(self) -> None:
        nested = {
            "source_id": "weekly-nested-bull",
            "anchor_method": "weekly-close-confirmed-wick-extremes",
        }
        weekly = {
            "timeframe": "1W",
            "active_map": {
                "structure_layers": {
                    "bullish": {
                        "tactical": {
                            "primary_source_id": nested["source_id"],
                            "alternate_source_ids": [],
                        }
                    }
                }
            },
        }

        hierarchy = _analysis_hierarchy([weekly], [nested])["weekly_internal"]

        self.assertIsNone(hierarchy["bullish"])
        self.assertEqual(hierarchy["nested"]["bullish"], [nested])
        self.assertEqual(hierarchy["active"]["bullish"], [nested])

    def test_same_endpoint_keeps_latest_protected_internal_start(self) -> None:
        older_bull = self.internal_source(
            "older-bull", "bullish", 10, 80.0, 30, 150.0
        )
        newer_bull = self.internal_source(
            "newer-bull", "bullish", 20, 100.0, 30, 150.0
        )
        older_bear = self.internal_source(
            "older-bear", "bearish", 40, 200.0, 60, 120.0
        )
        newer_bear = self.internal_source(
            "newer-bear", "bearish", 50, 180.0, 60, 120.0
        )

        retained, suppressed = _suppress_superseded_internal_sources(
            [older_bull, newer_bull, older_bear, newer_bear]
        )

        self.assertEqual(
            {source["source_id"] for source in retained},
            {"newer-bull", "newer-bear"},
        )
        suppression = {
            source["source_id"]: source["suppression"] for source in suppressed
        }
        self.assertEqual(suppression["older-bull"]["superseded_by"], "newer-bull")
        self.assertEqual(suppression["older-bull"]["scope"], "weekly_internal")
        self.assertEqual(
            suppression["older-bull"]["reactivation_condition"],
            {
                "rule": "completed-source-timeframe-close-beyond-superseding-S",
                "timeframe": "1W",
                "relation": "below",
                "price": 100.0,
            },
        )
        self.assertEqual(suppression["older-bear"]["superseded_by"], "newer-bear")
        self.assertEqual(
            suppression["older-bear"]["reactivation_condition"]["relation"],
            "above",
        )

    def test_same_endpoint_suppression_does_not_cross_structure_scopes(self) -> None:
        macro = self.internal_source(
            "macro", "bullish", 10, 80.0, 30, 150.0
        )
        trend = self.internal_source(
            "trend", "bullish", 20, 100.0, 30, 150.0
        )
        macro["anchor_candidate"] = {"weekly_scope_roles": ["macro"]}
        trend["anchor_candidate"] = {"weekly_scope_roles": ["trend"]}

        retained, suppressed = _suppress_superseded_internal_sources(
            [macro, trend]
        )

        self.assertEqual(
            {source["source_id"] for source in retained},
            {"macro", "trend"},
        )
        self.assertEqual(suppressed, [])

    def test_external_source_is_context_until_internal_fails_or_zone_is_tested(self) -> None:
        external = self.internal_source(
            "external", "bullish", 1, 50.0, 30, 150.0
        )
        internal = self.internal_source(
            "internal", "bullish", 20, 100.0, 30, 150.0
        )
        external["current_role"] = "support"
        external["current_observation"] = {
            "bar_overlaps_smz": False,
            "bar_overlaps_ib_is": False,
        }
        internal["current_role"] = "support"

        context_only = _macro_decision_usage(external, [internal])
        self.assertFalse(context_only["decision_eligible"])
        self.assertEqual(
            context_only["reason"],
            "intact-internal-structure-governs",
        )

        external["current_observation"]["bar_overlaps_smz"] = True
        current_test = _macro_decision_usage(external, [internal])
        self.assertTrue(current_test["decision_eligible"])
        self.assertEqual(current_test["reason"], "current-external-zone-test")

        external["current_observation"]["bar_overlaps_smz"] = False
        no_internal = _macro_decision_usage(external, [])
        self.assertTrue(no_internal["decision_eligible"])
        self.assertEqual(
            no_internal["reason"],
            "no-intact-same-direction-internal-zone",
        )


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
        self.assertAlmostEqual(zone.smart_money_zone[0], 9.09)
        self.assertAlmostEqual(zone.smart_money_zone[1], 9.93)
        self.assertAlmostEqual(zone.institutional_zone[0], 9.93)
        self.assertAlmostEqual(zone.institutional_zone[1], 10.13)
        self.assertEqual(zone.recommendation, "short")
        self.assertEqual(zone.status, "entry-ready")
        self.assertEqual(zone.tight_stop, zone.institutional_zone[1])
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
        self.assertAlmostEqual(zone.institutional_zone[0], 9.87)
        self.assertAlmostEqual(zone.institutional_zone[1], 10.07)
        self.assertAlmostEqual(zone.smart_money_zone[0], 10.07)
        self.assertAlmostEqual(zone.smart_money_zone[1], 10.91)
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
        self.assertEqual(leg["zones"]["smart_money"]["ratios"], [0.618, 0.786])
        self.assertEqual(leg["zones"]["institutional"]["ratios"], [0.786, 0.826])
        self.assertEqual(
            [level["ratio"] for level in leg["fib_levels"]],
            [0.0, 0.618, 0.786, 0.826, 1.0],
        )
        self.assertEqual(
            {item["direction"] for item in dataset["legs"]},
            {"bullish", "bearish"},
        )
        self.assertTrue(any(item["is_current_developing"] for item in dataset["legs"]))

    def test_weekly_internal_uses_close_confirmation_and_wick_geometry(self) -> None:
        bars = nbis_like_weekly_bars()
        result = detect_fib_zones(
            bars,
            timeframe="1W",
            symbol="TEST",
            config=CONFIG,
        )
        dataset = build_timeframe_dataset(
            "TEST",
            "1W",
            bars,
            result,
            recent=20,
            last_bar_may_be_open=True,
        )
        internal = {
            (round(item["anchors"]["S"]["price"], 4), round(item["anchors"]["T"]["price"], 2)): item
            for item in dataset["weekly_internal_legs"]
            if item["lifecycle"]["structural_status"] == "active"
        }

        self.assertIn((89.6525, 299.86), internal)
        self.assertIn((132.7, 299.86), internal)
        self.assertIn((164.31, 280.83), internal)
        latest = internal[(164.31, 280.83)]
        self.assertEqual(latest["validation"]["S"]["validation_close"], 177.71)
        self.assertEqual(latest["validation"]["T"]["validation_close"], 277.68)
        self.assertAlmostEqual(latest["zones"]["smart_money"]["lower"], 189.24528)
        self.assertAlmostEqual(latest["zones"]["smart_money"]["upper"], 208.82064)
        self.assertAlmostEqual(latest["zones"]["institutional"]["lower"], 184.58448)
        self.assertEqual(latest["lifecycle"]["structural_status"], "active")

    def test_weekly_roles_use_independent_pivot_confirmation_windows(self) -> None:
        bars = nbis_like_weekly_bars()
        result = detect_fib_zones(
            bars,
            timeframe="1W",
            symbol="TEST",
            config=CONFIG,
        )
        dataset = build_timeframe_dataset(
            "TEST",
            "1W",
            bars,
            result,
            recent=20,
            last_bar_may_be_open=True,
        )
        ancestry = build_cross_timeframe_active_map(
            [dataset],
            dataset["current_bar"]["close"],
        )["analysis_hierarchy"]["weekly_structure_ancestry"]

        trend = ancestry["bullish"]["trend"]
        internal = ancestry["bullish"]["internal"]
        overlapping_internal = ancestry["bearish"]["internal"]
        self.assertEqual(
            (trend["anchors"]["S"]["price"], trend["anchors"]["T"]["price"]),
            (132.7, 299.86),
        )
        self.assertEqual(trend["role_confirmation"]["left_bars"], 2)
        self.assertEqual(trend["role_confirmation"]["right_bars"], 2)
        self.assertEqual(trend["role_confirmation"]["S"]["confirmed_at"], 9)
        self.assertEqual(trend["role_confirmation"]["T"]["confirmed_at"], 17)
        self.assertEqual(
            internal["anchor_method"],
            "weekly-close-confirmed-wick-extremes",
        )
        self.assertEqual(internal["validation"]["left_bars"], 1)
        self.assertEqual(internal["validation"]["right_bars"], 1)
        self.assertEqual(
            (internal["anchors"]["S"]["price"], internal["anchors"]["T"]["price"]),
            (164.31, 280.83),
        )
        self.assertTrue(
            overlapping_internal["anchor_candidate"]["contains_strict_source"]
        )
        self.assertTrue(
            overlapping_internal["anchor_candidate"]["contains_nested_source"]
        )
        self.assertEqual(
            overlapping_internal["anchor_method"],
            "weekly-close-confirmed-wick-extremes",
        )
        self.assertEqual(
            overlapping_internal["validation"]["S"]["validation_close"],
            286.69,
        )
        self.assertEqual(
            overlapping_internal["role_evidence_leg_id"],
            "1W-internal-close-bearish-14-18-15-18",
        )

    def test_weekly_internal_requires_a_completed_close_for_invalidation(self) -> None:
        bars = nbis_like_weekly_bars()
        result = detect_fib_zones(
            bars,
            timeframe="1W",
            symbol="TEST",
            config=CONFIG,
        )
        open_dataset = build_timeframe_dataset(
            "TEST",
            "1W",
            bars,
            result,
            recent=20,
            last_bar_may_be_open=True,
        )
        open_leg = next(
            item
            for item in open_dataset["weekly_internal_legs"]
            if round(item["anchors"]["S"]["price"], 2) == 164.31
            and round(item["anchors"]["T"]["price"], 2) == 280.83
        )
        self.assertEqual(open_leg["lifecycle"]["structural_status"], "active")

        completed_bars = [*bars, bar(26, 205.0, 150.0, 160.0)]
        completed_result = detect_fib_zones(
            completed_bars,
            timeframe="1W",
            symbol="TEST",
            config=CONFIG,
        )
        completed_dataset = build_timeframe_dataset(
            "TEST",
            "1W",
            completed_bars,
            completed_result,
            recent=20,
            last_bar_may_be_open=False,
        )
        completed_leg = next(
            item
            for item in completed_dataset["weekly_internal_legs"]
            if round(item["anchors"]["S"]["price"], 2) == 164.31
            and round(item["anchors"]["T"]["price"], 2) == 280.83
        )
        self.assertEqual(completed_leg["lifecycle"]["structural_status"], "invalidated")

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

    def test_deep_breach_reclaims_ib_smz_and_full_zone_progressively(self) -> None:
        source = bullish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bullish" and item.status == "confirmed"
        ][-1]
        p618 = fib_price(leg.start_price, leg.end_price, CONFIG.smart_money_start)
        p786 = fib_price(leg.start_price, leg.end_price, CONFIG.institutional_start)
        p826 = fib_price(leg.start_price, leg.end_price, CONFIG.institutional_end)

        def price_bar(index: int, close: float) -> Bar:
            return bar(index, close + 0.2, close - 0.2, close)

        breached = source + [price_bar(10, (leg.start_price + p826) / 2.0)]
        ib_reclaimed = breached + [price_bar(11, (p826 + p786) / 2.0)]
        smz_reclaimed = ib_reclaimed + [price_bar(12, (p786 + p618) / 2.0)]
        fully_reclaimed = smz_reclaimed + [price_bar(13, p618 + 0.2)]

        self.assertEqual(
            _leg_lifecycle(
                leg,
                ib_reclaimed,
                CONFIG,
                last_bar_may_be_open=False,
            )["zone_status"],
            "ib-reclaimed",
        )
        self.assertEqual(
            _leg_lifecycle(
                leg,
                smz_reclaimed,
                CONFIG,
                last_bar_may_be_open=False,
            )["zone_status"],
            "smz-reclaimed",
        )
        lifecycle = _leg_lifecycle(
            leg,
            fully_reclaimed,
            CONFIG,
            last_bar_may_be_open=False,
        )
        self.assertEqual(lifecycle["zone_status"], "fully-reclaimed")
        self.assertEqual(lifecycle["reclaimed_0_826_at"], 11)
        self.assertEqual(lifecycle["reclaimed_0_786_at"], 12)
        self.assertEqual(lifecycle["reclaimed_0_618_at"], 13)

    def test_close_structure_invalidation_keeps_wick_invalidation_separate(self) -> None:
        bullish = {
            "leg_id": "bull-10-20",
            "direction": "bullish",
            "confirmed_index": 2,
            "lifecycle": {"structural_status": "active"},
            "validation": {
                "S": {"validation_close": 11.0},
                "T": {"validation_index": 1, "validation_close": 19.0},
            },
        }
        bars = [
            bar(0, 12.0, 10.0, 11.0),
            bar(1, 20.0, 18.0, 19.0),
            bar(2, 19.0, 17.0, 18.0),
            bar(3, 12.0, 9.5, 10.9),
        ]

        _mark_weekly_internal_market_structure(
            [bullish],
            bars,
            last_bar_may_be_open=False,
        )

        lifecycle = bullish["lifecycle"]
        self.assertEqual(lifecycle["market_structure_status"], "close-invalidated")
        self.assertEqual(lifecycle["market_structure_invalidated_at"], 3)
        self.assertEqual(lifecycle["market_structure_invalidation_close"], 10.9)
        self.assertEqual(lifecycle["market_structure_invalidation_level"], 11.0)
        self.assertEqual(lifecycle["structural_status"], "active")

        _mark_weekly_internal_market_structure(
            [bullish],
            bars,
            last_bar_may_be_open=True,
        )
        self.assertEqual(bullish["lifecycle"]["market_structure_status"], "active")

    def test_causal_reaction_starts_after_anchor_confirmation(self) -> None:
        source = bullish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        leg = [
            item
            for item in result.swing_legs
            if item.direction == "bullish" and item.status == "confirmed"
        ][-1]
        leg = replace(leg, confirmed_index=8, end_confirmed_at=8)
        bars = source + [bar(10, 11.5, 10.1, 11.2)]

        lifecycle = _leg_lifecycle(
            leg,
            bars,
            CONFIG,
            last_bar_may_be_open=False,
        )
        reaction = lifecycle["causal_reaction"]

        self.assertEqual(reaction["zone_available_at"], 8)
        self.assertEqual(reaction["first_touch_at"], 9)
        self.assertEqual(reaction["first_expected_direction_exit_at"], 10)
        self.assertEqual(reaction["deepest_level"], "IB")
        self.assertEqual(reaction["status"], "defended")
        self.assertEqual(reaction["bars_since_expected_direction_exit"], 0)

    def test_directional_extreme_filter_is_symmetric(self) -> None:
        result = detect_fib_zones(
            bearish_bars(), timeframe="1D", symbol="TEST", config=CONFIG
        )
        with_extremes = replace(
            result,
            pivots=(
                Pivot("high", 3, 3, 15.0, 4, 4, 1.0),
                Pivot("low", 4, 4, 5.0, 5, 5, 1.0),
            ),
        )

        self.assertTrue(
            _skips_confirmed_directional_extreme(
                with_extremes,
                direction="bullish",
                start_index=1,
                end_index=6,
                end_price=14.0,
            )
        )
        self.assertTrue(
            _skips_confirmed_directional_extreme(
                with_extremes,
                direction="bearish",
                start_index=1,
                end_index=6,
                end_price=6.0,
            )
        )
        self.assertFalse(
            _skips_confirmed_directional_extreme(
                with_extremes,
                direction="bullish",
                start_index=1,
                end_index=6,
                end_price=16.0,
            )
        )
        self.assertFalse(
            _skips_confirmed_directional_extreme(
                with_extremes,
                direction="bearish",
                start_index=1,
                end_index=6,
                end_price=4.0,
            )
        )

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

    def test_active_map_hides_unconfirmed_numeric_anchor(self) -> None:
        source = bearish_bars()
        result = detect_fib_zones(source, timeframe="1D", config=CONFIG)
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=True
        )

        self.assertNotIn("developing_preview", dataset["active_map"])
        self.assertTrue(
            all(
                "anchors" not in state and "zones" not in state
                for state in dataset["active_map"]["extension_state"]
            )
        )
        self.assertTrue(
            all(
                item["lifecycle"]["anchor_status"] == "confirmed"
                for item in dataset["active_map"]["sources"]
            )
        )

    def test_broken_endpoint_yields_state_only_until_replacement_confirms(self) -> None:
        source = bearish_bars() + [bar(10, 7.0, 5.4, 5.7)]
        result = detect_fib_zones(
            source, timeframe="1D", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=False
        )

        self.assertFalse(
            any(item["direction"] == "bearish" for item in dataset["active_map"]["sources"])
        )
        state = next(
            item
            for item in dataset["active_map"]["extension_state"]
            if item["direction"] == "bearish"
        )
        self.assertEqual(state["state"], "extending")
        self.assertTrue(state["numeric_anchor_hidden"])
        self.assertNotIn("anchors", state)
        self.assertNotIn("zones", state)

    def test_broken_endpoint_without_replacement_emits_no_extension_state(self) -> None:
        confirmed = {
            "leg_id": "old-bull",
            "timeframe": "1D",
            "direction": "bullish",
            "hierarchy": "tactical",
            "lifecycle": {
                "structural_status": "active",
                "anchor_status": "confirmed",
                "continuation_T_reached_at": 8,
            },
        }

        active_map = _build_active_map(
            "1D",
            16.0,
            [confirmed],
            [],
            ranked_candidates={
                "candidates": [],
                "excluded": {"endpoint_broken_leg_ids": [confirmed["leg_id"]]},
                "directions": {
                    direction: {
                        "scopes": {
                            scope: {
                                "primary_candidate_id": None,
                                "alternate_candidate_ids": [],
                            }
                            for scope in ("tactical", "structural", "macro")
                        }
                    }
                    for direction in ("bullish", "bearish")
                },
            },
        )

        self.assertEqual(active_map["extension_state"], [])

    def test_same_origin_keeps_only_farthest_confirmed_target(self) -> None:
        def leg(leg_id: str, target: float, index: int) -> dict:
            return {
                "leg_id": leg_id,
                "direction": "bullish",
                "hierarchy": "tactical",
                "anchors": {
                    "S": {"index": 1, "price": 10.0},
                    "T": {"index": index, "price": target},
                },
                "lifecycle": {"zone_status": "pristine", "anchor_status": "confirmed"},
            }

        retained, consumed = _retain_farthest_target_per_origin(
            [leg("old", 20.0, 5), leg("replacement", 30.0, 9)]
        )

        self.assertEqual([item["leg_id"] for item in retained], ["replacement"])
        self.assertEqual(consumed, ["old"])

    def test_anchor_candidates_rank_structural_causality_and_explain_score(self) -> None:
        source = bearish_bars()
        result = detect_fib_zones(
            source, timeframe="1D", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=False
        )
        candidate = dataset["anchor_candidates"]["candidates"][0]

        self.assertEqual(candidate["direction"], "bearish")
        self.assertEqual(candidate["selection"], "primary")
        self.assertIn("bos_origin", candidate["roles"])
        self.assertIn("CAUSED_BOS", candidate["reason_codes"])
        self.assertGreater(candidate["structural_score_0_100"], 0)
        self.assertAlmostEqual(
            candidate["structural_score_0_100"],
            sum(candidate["score_breakdown"].values()),
        )
        self.assertNotEqual(candidate["scopes"], [])
        self.assertIsNotNone(candidate["decision_relevance"]["rank"])

    def test_ranked_map_retains_recent_and_larger_structural_anchor(self) -> None:
        source = bearish_bars() + [
            bar(10, 8.0, 6.5, 7.0),
            bar(11, 7.5, 6.0, 6.5),
            bar(12, 7.0, 5.0, 5.5),
            bar(13, 6.5, 5.5, 6.0),
        ]
        result = detect_fib_zones(
            source, timeframe="1D", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=False
        )
        retained = [
            candidate
            for candidate in dataset["anchor_candidates"]["candidates"]
            if candidate["selection"] in {"primary", "alternate"}
        ]
        pairs = {
            (
                candidate["anchors"]["S"]["price"],
                candidate["anchors"]["T"]["price"],
            )
            for candidate in retained
        }

        self.assertIn((10.05, 5.0), pairs)
        self.assertIn((11.0, 5.0), pairs)
        self.assertTrue(
            any("recent_continuation" in candidate["roles"] for candidate in retained)
        )
        self.assertTrue(any("regime_origin" in candidate["roles"] for candidate in retained))
        self.assertEqual(
            set(dataset["active_map"]["selected_anchor_candidate_ids"]),
            {candidate["candidate_id"] for candidate in retained},
        )
        self.assertTrue(
            all("anchor_candidate" in source for source in dataset["active_map"]["sources"])
        )

    def test_anchor_candidates_rank_each_scope_separately(self) -> None:
        source = bearish_bars() + [
            bar(10, 8.0, 6.5, 7.0),
            bar(11, 7.5, 6.0, 6.5),
            bar(12, 7.0, 5.0, 5.5),
            bar(13, 6.5, 5.5, 6.0),
        ]
        result = detect_fib_zones(
            source, timeframe="1D", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=False
        )
        bearish = dataset["anchor_candidates"]["directions"]["bearish"]

        self.assertIsNotNone(bearish["scopes"]["tactical"]["primary_candidate_id"])
        self.assertIsNotNone(bearish["scopes"]["macro"]["primary_candidate_id"])
        self.assertIsNotNone(
            bearish["decision_relevance"]["nearest_candidate_id"]
        )
        retained_ids = set(dataset["active_map"]["selected_anchor_candidate_ids"])
        self.assertIn(
            bearish["scopes"]["tactical"]["primary_candidate_id"], retained_ids
        )
        self.assertIn(
            bearish["scopes"]["macro"]["primary_candidate_id"], retained_ids
        )

    def test_active_map_exposes_structure_layers_and_governing_surface(self) -> None:
        source = bearish_bars() + [
            bar(10, 8.0, 6.5, 7.0),
            bar(11, 7.5, 6.0, 6.5),
            bar(12, 7.0, 5.0, 5.5),
            bar(13, 6.5, 5.5, 6.0),
        ]
        result = detect_fib_zones(
            source, timeframe="1W", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset(
            "TEST", "1W", source, result, recent=20, last_bar_may_be_open=False
        )
        layers = dataset["active_map"]["structure_layers"]["bearish"]
        surface = dataset["active_map"]["structure_surface"]

        self.assertEqual(
            (
                layers["tactical"]["primary"]["anchors"]["S"]["price"],
                layers["tactical"]["primary"]["anchors"]["T"]["price"],
            ),
            (10.05, 5.0),
        )
        self.assertEqual(
            (
                layers["macro"]["primary"]["anchors"]["S"]["price"],
                layers["macro"]["primary"]["anchors"]["T"]["price"],
            ),
            (11.0, 5.0),
        )
        self.assertEqual(surface["support_ladder"], [])
        self.assertEqual(len(surface["resistance_ladder"]), 1)
        self.assertEqual(
            surface["nearest_governing_resistance"]["governing_source_ids"],
            ["1W-bearish-anchor-3-12", "1W-bearish-anchor-9-12"],
        )

    def test_completed_friday_daily_and_weekly_bars_are_not_provisional(self) -> None:
        friday_open = datetime(2026, 8, 21, 13, 30, tzinfo=timezone.utc)
        saturday = datetime(2026, 8, 22, 14, 0, tzinfo=timezone.utc)

        self.assertFalse(last_bar_may_be_open(friday_open, "1D", now=saturday))
        self.assertFalse(last_bar_may_be_open(friday_open, "1W", now=saturday))

    def test_current_month_remains_provisional_after_completed_week(self) -> None:
        august_open = datetime(2026, 8, 3, 13, 30, tzinfo=timezone.utc)
        saturday = datetime(2026, 8, 22, 14, 0, tzinfo=timezone.utc)

        self.assertTrue(last_bar_may_be_open(august_open, "1M", now=saturday))

    def test_invalidated_anchor_is_hard_excluded_from_candidates(self) -> None:
        source = bullish_bars() + [bar(10, 8.8, 8.0, 8.5)]
        result = detect_fib_zones(
            source, timeframe="1D", symbol="TEST", config=CONFIG
        )
        dataset = build_timeframe_dataset(
            "TEST", "1D", source, result, recent=20, last_bar_may_be_open=False
        )

        self.assertTrue(
            all(
                candidate["lifecycle"]["structural_status"] == "active"
                for candidate in dataset["anchor_candidates"]["candidates"]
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
        self.assertEqual(
            active_map["role_transitions"][0]["signal"]["label"],
            "SUPPORT_ZONE_FAILED",
        )

    def test_zone_stage_signals_are_directional_and_depth_aware(self) -> None:
        def leg(direction: str) -> dict:
            bullish = direction == "bullish"
            return {
                "leg_id": direction,
                "timeframe": "1D",
                "direction": direction,
                "status": "confirmed",
                "hierarchy": "tactical",
                "anchors": {
                    "S": {"price": 5.0 if bullish else 15.0, "timestamp": 1},
                    "T": {"price": 15.0 if bullish else 5.0, "timestamp": 2},
                },
                "zones": {
                    "smart_money": {"lower": 8.0, "upper": 10.0},
                    "institutional": {"lower": 7.0, "upper": 8.0},
                },
                "reference_levels": {},
                "lifecycle": {
                    "structural_status": "active",
                    "zone_status": "pristine",
                    "anchor_status": "confirmed",
                },
            }

        bullish_smz = _build_active_map("1D", 9.0, [leg("bullish")], [])
        bullish_ib = _build_active_map("1D", 7.5, [leg("bullish")], [])
        bearish_smz = _build_active_map("1D", 9.0, [leg("bearish")], [])
        bearish_is = _build_active_map("1D", 7.5, [leg("bearish")], [])

        self.assertEqual(
            bullish_smz["sources"][0]["signal"]["label"],
            "STRONG_SUPPORT_REACHED",
        )
        self.assertEqual(
            bullish_ib["sources"][0]["signal"]["label"], "IB_ENTRY_WATCH"
        )
        self.assertEqual(
            bearish_smz["sources"][0]["signal"]["label"],
            "STRONG_RESISTANCE_REACHED",
        )
        self.assertEqual(
            bearish_is["sources"][0]["signal"]["label"], "IS_ENTRY_WATCH"
        )

    def test_daily_structure_break_confirms_entry_and_sets_tactical_stop(self) -> None:
        source = {
            "current_role": "support",
            "direction": "bullish",
            "lifecycle": {"causal_reaction": {"latest_touch_at": 10}},
        }
        daily = {
            "completed_structure_events": {
                "latest_completed_bar": {
                    "index": 14,
                    "timestamp": 14,
                    "close": 12.5,
                },
                "breaks_of_structure": [
                    {
                        "direction": "bullish",
                        "index": 14,
                        "timestamp": 14,
                        "close": 12.5,
                        "threshold": 12.0,
                        "reaction_pivot": {
                            "kind": "low",
                            "timestamp": 11,
                            "price": 9.5,
                            "confirmed_at": 13,
                        },
                        "broken_pivot": {
                            "kind": "high",
                            "timestamp": 12,
                            "price": 12.0,
                        },
                    }
                ]
            }
        }

        confirmation = _entry_confirmation(source, daily)

        self.assertTrue(confirmation["confirmed"])
        self.assertTrue(confirmation["is_current_trigger"])
        self.assertEqual(confirmation["signal"], "BUY_CONFIRMED")
        self.assertEqual(confirmation["reaction_pivot"]["price"], 9.5)

    def test_historical_entry_confirmation_is_not_a_current_signal(self) -> None:
        source = {
            "current_role": "support",
            "direction": "bullish",
            "lifecycle": {"causal_reaction": {"latest_touch_at": 10}},
        }
        daily = {
            "completed_structure_events": {
                "latest_completed_bar": {
                    "index": 20,
                    "timestamp": 20,
                    "close": 15.0,
                },
                "breaks_of_structure": [
                    {
                        "direction": "bullish",
                        "index": 14,
                        "timestamp": 14,
                        "close": 12.5,
                        "threshold": 12.0,
                        "reaction_pivot": {
                            "kind": "low",
                            "timestamp": 11,
                            "price": 9.5,
                            "confirmed_at": 13,
                        },
                        "broken_pivot": {
                            "kind": "high",
                            "timestamp": 12,
                            "price": 12.0,
                        },
                    }
                ],
            }
        }

        confirmation = _entry_confirmation(source, daily)

        self.assertTrue(confirmation["confirmed"])
        self.assertFalse(confirmation["is_current_trigger"])
        self.assertEqual(confirmation["status"], "historical-confirmation")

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
