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
from scan_fib_zones import build_timeframe_dataset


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
        self.assertAlmostEqual(daily_bearish.smart_money_zone[0], 40.55494)
        self.assertAlmostEqual(daily_bearish.smart_money_zone[1], 41.14654)
        self.assertAlmostEqual(daily_bearish.institutional_zone[1], 40.55494)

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
        self.assertAlmostEqual(matches[0].institutional_zone[1], 321.64, places=2)
        self.assertAlmostEqual(matches[0].smart_money_zone[0], 262.00, places=2)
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
