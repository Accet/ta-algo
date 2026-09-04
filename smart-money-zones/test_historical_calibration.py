"""Optional TradingView OHLCV integration/regression tests.

Run with:

    RUN_TV_INTEGRATION=1 python3 -m unittest -v test_historical_calibration.py
"""

from __future__ import annotations

import os
import sys
import unittest
from datetime import date, datetime
from pathlib import Path

from fib_zones import detect_fib_zones
from scan_fib_zones import build_cross_timeframe_active_map, build_timeframe_dataset


CLIENT_DIR = Path(__file__).resolve().parents[1] / "indicator-decoder"
sys.path.insert(0, str(CLIENT_DIR))
from tradingview_bats_data import fetch_history


def day(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise TypeError(value)


@unittest.skipUnless(os.environ.get("RUN_TV_INTEGRATION") == "1", "network integration")
class HistoricalCalibrationTest(unittest.TestCase):
    def detect(self, symbol: str, timeframe: str, as_of: date):
        history = fetch_history(symbol, timeframe, count=2500)
        bars = [bar for bar in history.bars if day(bar.timestamp) <= as_of]
        return detect_fib_zones(
            bars, timeframe=timeframe, symbol=history.symbol
        )

    def dataset(self, symbol: str, timeframe: str, as_of: date):
        history = fetch_history(symbol, timeframe, count=2500)
        bars = [bar for bar in history.bars if day(bar.timestamp) <= as_of]
        result = detect_fib_zones(
            bars, timeframe=timeframe, symbol=history.symbol
        )
        return build_timeframe_dataset(
            history.symbol,
            timeframe,
            bars,
            result,
            recent=20,
            last_bar_may_be_open=False,
        )

    def active_map(self, symbol: str, as_of: date):
        datasets = [
            self.dataset(symbol, timeframe, as_of)
            for timeframe in ("1D", "1W", "1M")
        ]
        return build_cross_timeframe_active_map(
            datasets, datasets[0]["current_bar"]["close"]
        )

    def assert_anchor(
        self,
        symbol: str,
        timeframe: str,
        as_of: date,
        start_at: date,
        start_price: float,
        target_at: date,
        target_price: float,
    ) -> None:
        result = self.detect(symbol, timeframe, as_of)
        matches = [
            zone
            for zone in result.zones
            if day(zone.start_at) == start_at and day(zone.target_at) == target_at
        ]
        self.assertEqual(len(matches), 1)
        self.assertAlmostEqual(matches[0].start_price, start_price, places=2)
        self.assertAlmostEqual(matches[0].target_price, target_price, places=2)

    def test_tsla_course_bearish_leg(self) -> None:
        self.assert_anchor(
            "TSLA", "1D", date(2023, 10, 31),
            date(2023, 7, 19), 299.29,
            date(2023, 8, 18), 212.36,
        )

    def test_tsla_course_bullish_leg(self) -> None:
        self.assert_anchor(
            "TSLA", "1D", date(2024, 10, 31),
            date(2024, 6, 11), 167.41,
            date(2024, 7, 11), 271.00,
        )

    def test_tsla_broken_course_period_endpoints_are_not_actionable(self) -> None:
        dataset = self.dataset("TSLA", "1D", date(2023, 10, 31))
        retained = [
            candidate
            for candidate in dataset["anchor_candidates"]["candidates"]
            if candidate["direction"] == "bearish"
            and candidate["selection"] in {"primary", "alternate"}
        ]
        pairs = {
            (
                round(candidate["anchors"]["S"]["price"], 2),
                round(candidate["anchors"]["T"]["price"], 2),
            )
            for candidate in retained
        }

        self.assertNotIn((299.29, 202.51), pairs)
        self.assertNotIn((268.94, 202.51), pairs)
        self.assertTrue(
            dataset["anchor_candidates"]["excluded"]["endpoint_broken_leg_ids"]
        )

    def test_unrelated_weekly_chart_anchors(self) -> None:
        cases = (
            ("IREN", date(2024, 4, 29), 4.15, date(2024, 7, 8), 15.75),
            ("MSFT", date(2024, 4, 22), 388.03, date(2024, 7, 1), 468.35),
            ("AMZN", date(2024, 7, 8), 201.20, date(2024, 8, 5), 151.61),
            ("SHOP", date(2023, 10, 30), 45.50, date(2024, 2, 12), 91.57),
            ("NVDA", date(2025, 4, 7), 86.62, date(2025, 8, 11), 184.48),
        )
        for symbol, start_at, start_price, target_at, target_price in cases:
            with self.subTest(symbol=symbol):
                self.assert_anchor(
                    symbol, "1W", date(2025, 12, 31),
                    start_at, start_price, target_at, target_price,
                )

    def test_iren_recent_two_sided_legs(self) -> None:
        four_hour = self.detect("IREN", "4H", date(2026, 8, 5))
        four_hour_recent = four_hour.swing_legs[-2:]
        self.assertEqual(
            [
                (
                    leg.direction,
                    leg.status,
                    round(leg.start_price, 2),
                    round(leg.end_price, 2),
                )
                for leg in four_hour_recent
            ],
            [
                ("bearish", "confirmed", 43.72, 28.93),
                ("bullish", "confirmed", 28.93, 42.23),
            ],
        )

        daily = self.detect("IREN", "1D", date(2026, 8, 5))
        daily_pairs = {
            (
                leg.direction,
                leg.status,
                day(leg.start_at),
                round(leg.start_price, 2),
                day(leg.end_at),
                round(leg.end_price, 2),
            )
            for leg in daily.swing_legs
        }
        self.assertIn(
            (
                "bullish",
                "confirmed",
                date(2026, 7, 17),
                32.22,
                date(2026, 7, 22),
                43.72,
            ),
            daily_pairs,
        )
        self.assertIn(
            (
                "bearish",
                "confirmed",
                date(2026, 7, 22),
                43.72,
                date(2026, 7, 29),
                28.93,
            ),
            daily_pairs,
        )
        daily_bearish = next(
            leg
            for leg in daily.swing_legs
            if leg.direction == "bearish"
            and day(leg.start_at) == date(2026, 7, 22)
            and day(leg.end_at) == date(2026, 7, 29)
        )
        self.assertAlmostEqual(daily_bearish.smart_money_zone[0], 38.07022)
        self.assertAlmostEqual(daily_bearish.smart_money_zone[1], 40.55494)
        self.assertAlmostEqual(daily_bearish.institutional_zone[0], 40.55494)
        self.assertAlmostEqual(daily_bearish.institutional_zone[1], 41.14654)

        weekly = self.detect("IREN", "1W", date(2026, 7, 31))
        weekly_recent = weekly.swing_legs[-2:]
        self.assertEqual(
            (
                weekly_recent[0].direction,
                weekly_recent[0].status,
                round(weekly_recent[0].start_price, 2),
                round(weekly_recent[0].end_price, 4),
            ),
            ("bullish", "confirmed", 30.76, 70.7066),
        )
        self.assertEqual(
            (
                weekly_recent[1].direction,
                weekly_recent[1].status,
                round(weekly_recent[1].start_price, 4),
                round(weekly_recent[1].end_price, 2),
            ),
            ("bearish", "developing", 70.7066, 28.93),
        )

        monthly = self.detect("IREN", "1M", date(2026, 8, 5))
        monthly_recent = monthly.swing_legs[-3:]
        self.assertEqual(
            [
                (
                    leg.direction,
                    leg.status,
                    round(leg.start_price, 4),
                    round(leg.end_price, 4),
                )
                for leg in monthly_recent
            ],
            [
                ("bullish", "confirmed", 5.125, 76.87),
                ("bearish", "confirmed", 76.87, 30.76),
                ("bullish", "developing", 30.76, 70.7066),
            ],
        )

    def test_unrelated_symbols_have_recent_two_sided_daily_and_weekly_legs(self) -> None:
        cases = (
            (
                "MSFT",
                "1D",
                (
                    ("bullish", "confirmed", 373.35, 405.99),
                    ("bearish", "confirmed", 405.99, 377.39),
                    ("bullish", "developing", 377.39, 499.4399),
                ),
            ),
            (
                "MSFT",
                "1W",
                (
                    ("bullish", "confirmed", 356.28, 466.32),
                    ("bearish", "confirmed", 466.32, 349.20),
                    ("bullish", "developing", 349.20, 466.84),
                ),
            ),
            (
                "NVDA",
                "1D",
                (
                    ("bullish", "confirmed", 197.97, 214.39),
                    ("bearish", "confirmed", 214.39, 190.01),
                    ("bullish", "developing", 190.01, 222.22),
                ),
            ),
            (
                "NVDA",
                "1W",
                (
                    ("bullish", "confirmed", 164.27, 236.54),
                    ("bearish", "confirmed", 236.54, 189.80),
                    ("bullish", "developing", 189.80, 214.39),
                ),
            ),
            (
                "AMZN",
                "1D",
                (
                    ("bullish", "confirmed", 225.55, 258.0825),
                    ("bearish", "confirmed", 258.0825, 226.16),
                    ("bullish", "developing", 226.16, 287.20),
                ),
            ),
            (
                "AMZN",
                "1W",
                (
                    ("bullish", "confirmed", 196.00, 278.56),
                    ("bearish", "confirmed", 278.56, 225.55),
                    ("bullish", "developing", 225.55, 273.23),
                ),
            ),
        )
        for symbol, timeframe, expected in cases:
            with self.subTest(symbol=symbol, timeframe=timeframe):
                as_of = date(2026, 7, 31) if timeframe == "1W" else date(2026, 8, 5)
                result = self.detect(symbol, timeframe, as_of)
                actual = tuple(
                    (
                        leg.direction,
                        leg.status,
                        round(leg.start_price, 4),
                        round(leg.end_price, 4),
                    )
                    for leg in result.swing_legs[-3:]
                )
                self.assertEqual(actual, expected)

    def test_tsla_weekly_macro_leg_preserves_major_support(self) -> None:
        result = self.detect("TSLA", "1W", date(2026, 8, 5))
        matches = [
            leg
            for leg in result.structural_legs
            if leg.hierarchy == "macro"
            and leg.direction == "bullish"
            and round(leg.start_price, 2) == 212.11
            and round(leg.end_price, 2) == 498.83
        ]

        self.assertEqual(len(matches), 1)
        self.assertAlmostEqual(matches[0].smart_money_zone[1], 321.64, places=2)
        self.assertAlmostEqual(matches[0].institutional_zone[0], 262.00, places=2)
        developing_extensions = [
            leg
            for leg in result.structural_legs
            if leg.hierarchy == "primary"
            and leg.status == "developing"
            and leg.direction == "bearish"
        ]
        self.assertIn(
            (453.40, 297.38),
            [
                (round(leg.start_price, 2), round(leg.end_price, 2))
                for leg in developing_extensions
            ],
        )

    def test_iren_weekly_keeps_recent_primary_and_macro_bull_legs(self) -> None:
        history = fetch_history("IREN", "1W", count=2500)
        bars = [bar for bar in history.bars if day(bar.timestamp) <= date(2026, 8, 5)]
        result = detect_fib_zones(bars, timeframe="1W", symbol=history.symbol)
        dataset = build_timeframe_dataset(
            history.symbol,
            "1W",
            bars,
            result,
            recent=5,
            last_bar_may_be_open=True,
        )
        selected = {
            (
                source["hierarchy"],
                round(source["anchors"]["S"]["price"], 2),
                round(source["anchors"]["T"]["price"], 2),
            )
            for source in dataset["active_map"]["sources"]
            if source["direction"] == "bullish"
        }

        self.assertIn(("primary", 14.72, 76.87), selected)
        self.assertIn(("macro", 2.79, 76.87), selected)
        self.assertTrue(
            all(
                source["lifecycle"]["structural_status"] == "active"
                for source in dataset["active_map"]["sources"]
            )
        )

    def test_iren_weekly_scope_ranks_separate_nested_move_from_macro_origin(self) -> None:
        dataset = self.dataset("IREN", "1W", date(2026, 8, 22))
        scopes = dataset["anchor_candidates"]["directions"]["bullish"]["scopes"]
        candidates = {
            candidate["candidate_id"]: candidate
            for candidate in dataset["anchor_candidates"]["candidates"]
        }
        tactical = candidates[scopes["tactical"]["primary_candidate_id"]]
        macro = candidates[scopes["macro"]["primary_candidate_id"]]

        self.assertEqual(
            (
                round(tactical["anchors"]["S"]["price"], 2),
                round(tactical["anchors"]["T"]["price"], 4),
            ),
            (28.93, 49.185),
        )
        self.assertEqual(
            tactical["anchor_method"],
            "weekly-close-confirmed-wick-extremes",
        )
        self.assertEqual(
            (
                round(macro["anchors"]["S"]["price"], 4),
                round(macro["anchors"]["T"]["price"], 4),
            ),
            (2.7899, 76.87),
        )
        self.assertFalse(
            any(
                round(candidate["anchors"]["S"]["price"], 4) == 2.7899
                and round(candidate["anchors"]["T"]["price"], 4) == 70.7066
                for candidate in candidates.values()
            )
        )
        self.assertTrue(
            any(
                candidate["anchor_method"] is None
                and round(candidate["anchors"]["S"]["price"], 2) == 30.76
                and round(candidate["anchors"]["T"]["price"], 4) == 70.7066
                for candidate in candidates.values()
            )
        )

    def test_msft_completed_friday_promotes_recent_bearish_pivot(self) -> None:
        dataset = self.dataset("MSFT", "1D", date(2026, 8, 22))
        matches = [
            candidate
            for candidate in dataset["anchor_candidates"]["candidates"]
            if candidate["direction"] == "bearish"
            and round(candidate["anchors"]["S"]["price"], 2) == 513.73
            and round(candidate["anchors"]["T"]["price"], 4) == 477.1505
        ]

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["lifecycle"]["anchor_status"], "confirmed")
        self.assertEqual(matches[0]["scope_selection"]["tactical"], "primary")
        self.assertFalse(
            any(
                round(source["anchors"]["S"]["price"], 2) == 513.73
                and round(source["anchors"]["T"]["price"], 4) == 477.1505
                for source in dataset["active_map"]["sources"]
                if source["lifecycle"]["anchor_status"] != "confirmed"
            )
        )

    def test_iren_major_weekly_support_explains_28_93_reaction(self) -> None:
        dataset = self.dataset("IREN", "1W", date(2026, 8, 22))
        source = next(
            source
            for source in dataset["active_map"]["sources"]
            if source["direction"] == "bullish"
            and round(source["anchors"]["S"]["price"], 2) == 14.72
            and round(source["anchors"]["T"]["price"], 2) == 76.87
        )

        self.assertLessEqual(source["smart_money"]["lower"], 28.93)
        self.assertGreaterEqual(source["smart_money"]["upper"], 28.93)
        self.assertEqual(source["lifecycle"]["causal_reaction"]["status"], "defended")
        self.assertEqual(
            day(source["lifecycle"]["causal_reaction"]["latest_touch_at"]),
            date(2026, 8, 3),
        )
        self.assertIn(
            source["source_id"],
            dataset["active_map"]["structure_surface"]["nearest_governing_support"][
                "governing_source_ids"
            ],
        )

    def test_iren_analysis_hierarchy_keeps_external_bull_and_internal_bear(self) -> None:
        active_map = self.active_map("IREN", date(2026, 8, 28))
        hierarchy = active_map["analysis_hierarchy"]
        ancestry = hierarchy["weekly_structure_ancestry"]
        external = ancestry["bullish"]["macro"]
        bull_trend = ancestry["bullish"]["trend"]
        bull_internal = ancestry["bullish"]["internal"]
        bear_trend = ancestry["bearish"]["trend"]
        bear_internal = ancestry["bearish"]["internal"]

        self.assertEqual(
            (round(external["anchors"]["S"]["price"], 2), round(external["anchors"]["T"]["price"], 2)),
            (14.72, 76.87),
        )
        self.assertEqual(
            (round(bull_trend["anchors"]["S"]["price"], 2), round(bull_trend["anchors"]["T"]["price"], 4)),
            (30.76, 70.7066),
        )
        self.assertEqual(
            bull_internal,
            None,
        )
        self.assertEqual(
            (round(bear_trend["anchors"]["S"]["price"], 4), round(bear_trend["anchors"]["T"]["price"], 2)),
            (70.7066, 28.93),
        )
        self.assertEqual(
            (round(bear_internal["anchors"]["S"]["price"], 2), round(bear_internal["anchors"]["T"]["price"], 2)),
            (63.17, 28.93),
        )
        self.assertAlmostEqual(external["smart_money"]["lower"], 28.0201, places=4)
        self.assertAlmostEqual(external["smart_money"]["upper"], 38.4613, places=4)

        weekly = self.dataset("IREN", "1W", date(2026, 8, 28))
        invalidated_bull = next(
            source
            for source in weekly["weekly_internal_legs"]
            if round(source["anchors"]["S"]["price"], 2) == 28.93
            and round(source["anchors"]["T"]["price"], 3) == 49.185
        )
        lifecycle = invalidated_bull["lifecycle"]
        self.assertEqual(lifecycle["market_structure_status"], "close-invalidated")
        self.assertEqual(lifecycle["market_structure_invalidation_close"], 35.45)
        self.assertEqual(lifecycle["market_structure_invalidation_level"], 36.8)

    def test_celh_weekly_ancestry_exposes_current_support_without_stale_bear(self) -> None:
        active_map = self.active_map("CELH", date(2026, 8, 28))
        ancestry = active_map["analysis_hierarchy"]["weekly_structure_ancestry"]

        self.assertEqual(
            [
                (
                    round(ancestry["bullish"][role]["anchors"]["S"]["price"], 6),
                    round(ancestry["bullish"][role]["anchors"]["T"]["price"], 6),
                )
                for role in ("macro", "trend", "internal")
            ],
            [(12.770021, 99.6199), (21.1, 66.74), (23.555, 36.15)],
        )
        self.assertEqual(
            (
                round(ancestry["bearish"]["trend"]["anchors"]["S"]["price"], 2),
                round(ancestry["bearish"]["trend"]["anchors"]["T"]["price"], 3),
            ),
            (59.31, 23.555),
        )
        self.assertEqual(
            ancestry["bearish"]["trend"]["role_confirmation"]["right_bars"],
            2,
        )
        self.assertIsNone(ancestry["bearish"]["internal"])

        weekly = self.dataset("CELH", "1W", date(2026, 8, 28))
        stale_bear = next(
            source
            for source in weekly["weekly_internal_legs"]
            if source["direction"] == "bearish"
            and round(source["anchors"]["S"]["price"], 2) == 34.19
            and round(source["anchors"]["T"]["price"], 3) == 23.555
        )
        self.assertEqual(
            stale_bear["lifecycle"]["market_structure_status"],
            "close-invalidated",
        )
        exact_transition = next(
            overlap
            for cluster in active_map["supports"]
            for overlap in cluster["zone_overlaps"]
            if round(overlap["range"]["lower"], 6) == 30.86696
            and round(overlap["range"]["upper"], 6) == 31.355895
        )
        self.assertEqual(
            {tuple(zones) for zones in exact_transition["source_zones"].values()},
            {("IB",), ("SMZ",)},
        )

    def test_meta_internal_bull_is_removed_after_validation_close_break(self) -> None:
        history = fetch_history("META", "1W", count=2500)
        bars = [
            bar
            for bar in history.bars
            if day(bar.timestamp) <= date(2026, 9, 3)
        ]
        result = detect_fib_zones(
            bars,
            timeframe="1W",
            symbol=history.symbol,
        )
        weekly = build_timeframe_dataset(
            history.symbol,
            "1W",
            bars,
            result,
            recent=20,
            last_bar_may_be_open=True,
        )
        active_map = build_cross_timeframe_active_map(
            [weekly],
            weekly["current_bar"]["close"],
        )
        ancestry = active_map["analysis_hierarchy"]["weekly_structure_ancestry"]

        self.assertIsNone(ancestry["bullish"]["internal"])
        bearish_internal = ancestry["bearish"]["internal"]
        self.assertEqual(
            (
                round(bearish_internal["anchors"]["S"]["price"], 2),
                round(bearish_internal["anchors"]["T"]["price"], 2),
            ),
            (686.08, 524.49),
        )
        self.assertEqual(
            bearish_internal["anchor_method"],
            "weekly-close-confirmed-wick-extremes",
        )

        invalidated_bull = next(
            source
            for source in weekly["weekly_internal_legs"]
            if round(source["anchors"]["S"]["price"], 2) == 540.18
            and round(source["anchors"]["T"]["price"], 2) == 686.08
        )
        lifecycle = invalidated_bull["lifecycle"]
        self.assertEqual(lifecycle["structural_status"], "active")
        self.assertEqual(lifecycle["market_structure_status"], "close-invalidated")
        self.assertEqual(lifecycle["market_structure_invalidation_close"], 549.9)
        self.assertEqual(lifecycle["market_structure_invalidation_level"], 550.25)
        self.assertEqual(
            day(lifecycle["market_structure_invalidated_at"]),
            date(2026, 8, 17),
        )

    def test_avgo_weekly_ancestry_drops_obsolete_nested_bull(self) -> None:
        active_map = self.active_map("AVGO", date(2026, 8, 28))
        ancestry = active_map["analysis_hierarchy"]["weekly_structure_ancestry"]

        self.assertEqual(
            (
                round(ancestry["bullish"]["macro"]["anchors"]["S"]["price"], 2),
                round(ancestry["bullish"]["macro"]["anchors"]["T"]["price"], 2),
            ),
            (138.10, 495.00),
        )
        self.assertEqual(
            (
                round(ancestry["bullish"]["trend"]["anchors"]["S"]["price"], 2),
                round(ancestry["bullish"]["trend"]["anchors"]["T"]["price"], 2),
            ),
            (289.96, 495.00),
        )
        self.assertIsNone(ancestry["bullish"]["internal"])
        self.assertEqual(
            (
                round(ancestry["bearish"]["internal"]["anchors"]["S"]["price"], 2),
                round(ancestry["bearish"]["internal"]["anchors"]["T"]["price"], 2),
            ),
            (432.73, 350.06),
        )

    def test_nbis_weekly_internal_hierarchy_suppresses_older_same_target_lows(self) -> None:
        history = fetch_history("NBIS", "1W", count=2500)
        bars = [
            bar
            for bar in history.bars
            if day(bar.timestamp) <= date(2026, 9, 1)
        ]
        result = detect_fib_zones(
            bars,
            timeframe="1W",
            symbol=history.symbol,
        )
        weekly = build_timeframe_dataset(
            history.symbol,
            "1W",
            bars,
            result,
            recent=20,
            last_bar_may_be_open=True,
        )
        active_map = build_cross_timeframe_active_map(
            [weekly],
            weekly["current_bar"]["close"],
        )
        hierarchy = active_map["analysis_hierarchy"]
        ancestry = hierarchy["weekly_structure_ancestry"]
        internal = hierarchy["weekly_internal"]["active"]["bullish"]

        self.assertEqual(
            (
                round(ancestry["bullish"]["macro"]["anchors"]["S"]["price"], 2),
                round(ancestry["bullish"]["macro"]["anchors"]["T"]["price"], 2),
            ),
            (18.31, 299.86),
        )
        self.assertEqual(
            (
                round(ancestry["bullish"]["trend"]["anchors"]["S"]["price"], 2),
                round(ancestry["bullish"]["trend"]["anchors"]["T"]["price"], 2),
            ),
            (132.70, 299.86),
        )
        self.assertEqual(
            ancestry["bullish"]["trend"]["role_confirmation"]["left_bars"],
            2,
        )
        self.assertEqual(
            ancestry["bullish"]["trend"]["role_confirmation"]["right_bars"],
            2,
        )
        self.assertAlmostEqual(
            ancestry["bullish"]["trend"]["smart_money"]["lower"],
            168.47224,
        )
        self.assertAlmostEqual(
            ancestry["bullish"]["trend"]["smart_money"]["upper"],
            196.55512,
        )
        self.assertAlmostEqual(
            ancestry["bullish"]["trend"]["institutional"]["lower"],
            161.78584,
        )
        self.assertAlmostEqual(
            ancestry["bullish"]["trend"]["institutional"]["upper"],
            168.47224,
        )
        self.assertEqual(
            ancestry["bullish"]["trend"]["signal"]["label"],
            "STRONG_SUPPORT_REACHED",
        )
        self.assertEqual(
            (
                round(ancestry["bullish"]["internal"]["anchors"]["S"]["price"], 2),
                round(ancestry["bullish"]["internal"]["anchors"]["T"]["price"], 2),
            ),
            (164.31, 280.83),
        )
        self.assertEqual(
            [
                (
                    round(source["anchors"]["S"]["price"], 4),
                    round(source["anchors"]["T"]["price"], 2),
                )
                for source in internal
            ],
            [(164.31, 280.83), (132.70, 299.86)],
        )
        latest = internal[0]
        self.assertEqual(
            latest["anchor_method"],
            "weekly-close-confirmed-wick-extremes",
        )
        self.assertEqual(latest["validation"]["S"]["validation_close"], 177.71)
        self.assertAlmostEqual(latest["smart_money"]["lower"], 189.24528)
        self.assertAlmostEqual(latest["smart_money"]["upper"], 208.82064)
        self.assertEqual(latest["signal"]["label"], "STRONG_SUPPORT_REACHED")
        self.assertTrue(latest["signal"]["provisional"])

    def test_role_specific_weekly_hierarchy_matrix(self) -> None:
        expected = {
            "NBIS": (
                (18.31, 299.86), (132.70, 299.86), (164.31, 280.83),
                None, (299.86, 145.80), None,
            ),
            "CELH": (
                (12.77, 99.6199), (21.10, 66.74), (23.555, 36.15),
                (98.848, 21.10), (59.3095, 23.555), None,
            ),
            "AVGO": (
                (138.10, 495.00), (289.96, 495.00), None,
                None, (495.00, 356.43), (432.73, 350.06),
            ),
            "IREN": (
                (14.72, 76.87), (30.76, 70.7066), None,
                None, (70.7066, 28.93), (63.17, 28.93),
            ),
            "CIFR": (
                (4.5501, 30.14), (11.72, 30.14), None,
                None, None, None,
            ),
            "MSFT": (
                (344.79, 555.45), None, (377.39, 513.73),
                None, (555.45, 349.20), (553.72, 349.20),
            ),
            "TSLA": (
                None, (297.82, 498.83), (297.38, 366.50),
                (498.83, 297.38), (432.8599, 297.38), (420.00, 297.38),
            ),
            "AFRM": (
                (30.901, 100.00), (42.095, 86.80), (61.18, 86.7699),
                (84.65, 42.095), (86.80, 69.62), (86.7699, 69.62),
            ),
            "AMZN": (
                (161.38, 287.20), (225.55, 287.20), (226.16, 287.20),
                None, (278.56, 225.55), (287.20, 255.02),
            ),
            "SHOP": (
                None, (69.84, 182.19), (111.055, 158.87),
                None, (172.98, 94.00), (170.90, 94.00),
            ),
            "NVDA": (
                (86.62, 236.54), (164.27, 236.54), (190.01, 227.92),
                None, (236.54, 189.80), None,
            ),
            "RKLB": (
                (56.132, 150.9999), (58.20, 86.83), None,
                None, (150.9999, 58.20), (107.5999, 58.20),
            ),
            "META": (
                (479.80, 796.25), (524.49, 612.43), None,
                (744.00, 520.26), (691.52, 540.18), (686.08, 524.49),
            ),
        }
        cutoff = date(2026, 8, 28)
        roles = ("macro", "trend", "internal")

        for symbol, expected_pairs in expected.items():
            with self.subTest(symbol=symbol):
                weekly = self.dataset(symbol, "1W", cutoff)
                ancestry = build_cross_timeframe_active_map(
                    [weekly],
                    weekly["current_bar"]["close"],
                )["analysis_hierarchy"]["weekly_structure_ancestry"]
                sources = [
                    ancestry[direction][role]
                    for direction in ("bullish", "bearish")
                    for role in roles
                ]
                observed = tuple(
                    None
                    if source is None
                    else (
                        round(source["anchors"]["S"]["price"], 4),
                        round(source["anchors"]["T"]["price"], 4),
                    )
                    for source in sources
                )
                self.assertEqual(observed, expected_pairs)
                for direction in ("bullish", "bearish"):
                    trend = ancestry[direction]["trend"]
                    internal = ancestry[direction]["internal"]
                    if trend is not None:
                        self.assertEqual(
                            (
                                trend["role_confirmation"]["left_bars"],
                                trend["role_confirmation"]["right_bars"],
                            ),
                            (2, 2),
                        )
                    if internal is not None:
                        self.assertEqual(
                            internal["anchor_method"],
                            "weekly-close-confirmed-wick-extremes",
                        )
                        self.assertEqual(
                            (
                                internal["validation"]["left_bars"],
                                internal["validation"]["right_bars"],
                            ),
                            (1, 1),
                        )

    def test_cifr_consumes_old_bull_and_hides_extending_bear_endpoint(self) -> None:
        active_map = self.active_map("CIFR", date(2026, 8, 28))
        hierarchy = active_map["analysis_hierarchy"]
        ancestry = hierarchy["weekly_structure_ancestry"]
        external = ancestry["bullish"]["macro"]
        trend = ancestry["bullish"]["trend"]

        self.assertEqual(
            (round(external["anchors"]["S"]["price"], 4), round(external["anchors"]["T"]["price"], 2)),
            (4.5501, 30.14),
        )
        self.assertEqual(
            (round(trend["anchors"]["S"]["price"], 2), round(trend["anchors"]["T"]["price"], 2)),
            (11.72, 30.14),
        )
        self.assertIsNone(ancestry["bullish"]["internal"])
        self.assertTrue(
            all(ancestry["bearish"][role] is None for role in ("macro", "trend", "internal"))
        )
        self.assertFalse(
            any(
                round(source["anchors"]["S"]["price"], 2) == 11.72
                and round(source["anchors"]["T"]["price"], 2) == 20.24
                for source in active_map["sources"]
            )
        )
        extending_bear = next(
            state
            for state in active_map["extension_state"]
            if state["timeframe"] == "1W" and state["direction"] == "bearish"
        )
        self.assertTrue(extending_bear["numeric_anchor_hidden"])
        self.assertNotIn("anchors", extending_bear)

    def test_msft_reclaimed_weekly_bounce_zone_becomes_diagnostic_after_T_break(self) -> None:
        dataset = self.dataset("MSFT", "1W", date(2026, 8, 22))
        source = next(
            source
            for source in dataset["structural_legs"]
            if source["direction"] == "bullish"
            and round(source["anchors"]["S"]["price"], 2) == 356.28
            and round(source["anchors"]["T"]["price"], 2) == 466.32
        )
        reaction = source["lifecycle"]["causal_reaction"]

        self.assertAlmostEqual(source["zones"]["institutional"]["lower"], 375.42696)
        self.assertAlmostEqual(source["zones"]["smart_money"]["upper"], 398.31528)
        self.assertEqual(reaction["status"], "fully-reclaimed")
        self.assertEqual(day(reaction["first_touch_at"]), date(2026, 6, 29))
        self.assertEqual(
            day(reaction["post_touch_continuation_T_reached_at"]),
            date(2026, 8, 3),
        )
        self.assertFalse(
            any(
                round(active["anchors"]["S"]["price"], 2) == 356.28
                and round(active["anchors"]["T"]["price"], 2) == 466.32
                for active in dataset["active_map"]["sources"]
            )
        )

    def test_skipped_extreme_extensions_are_not_candidates(self) -> None:
        cases = (
            ("MSFT", 553.72, 477.1505),
            ("AFRM", 165.80, 71.50),
            ("AFRM", 176.65, 69.62),
        )
        datasets: dict[str, dict] = {}
        for symbol, start, target in cases:
            with self.subTest(symbol=symbol, start=start, target=target):
                dataset = datasets.setdefault(
                    symbol,
                    self.dataset(symbol, "1D", date(2026, 8, 22)),
                )
                pairs = {
                    (
                        round(candidate["anchors"]["S"]["price"], 4),
                        round(candidate["anchors"]["T"]["price"], 4),
                    )
                    for candidate in dataset["anchor_candidates"]["candidates"]
                }

                self.assertNotIn((round(start, 4), round(target, 4)), pairs)

    def test_structural_legs_keep_directional_price_geometry(self) -> None:
        cases = (
            ("CIFR", "1D"),
            ("MSFT", "1W"),
            ("NBIS", "1D"),
            ("TSLA", "1W"),
        )
        for symbol, timeframe in cases:
            with self.subTest(symbol=symbol, timeframe=timeframe):
                result = self.detect(symbol, timeframe, date(2026, 8, 7))
                self.assertTrue(
                    all(
                        leg.start_index < leg.end_index
                        and (
                            leg.start_price < leg.end_price
                            if leg.direction == "bullish"
                            else leg.start_price > leg.end_price
                        )
                        for leg in result.structural_legs
                    )
                )


if __name__ == "__main__":
    unittest.main()
