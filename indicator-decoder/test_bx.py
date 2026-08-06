"""Deterministic tests for the clean-room B-Xtrender implementation."""

from datetime import date
import unittest

from bx import (
    calculate_bx,
    calculate_bx_mtf,
    ema,
    histogram_state,
    rma,
    t3,
    wilder_rsi,
)


class SmoothingTests(unittest.TestCase):
    def test_ema_uses_sma_warmup(self) -> None:
        self.assertEqual(ema([1, 2, 3, 4], 3), [None, None, 2.0, 3.0])

    def test_rma_uses_sma_warmup(self) -> None:
        actual = rma([1, 2, 3, 4, 5], 3)
        expected = [None, None, 2.0, 8.0 / 3.0, 31.0 / 9.0]
        for value, reference in zip(actual, expected):
            if reference is None:
                self.assertIsNone(value)
            else:
                self.assertAlmostEqual(value, reference)

    def test_wilder_rsi_reference_vector(self) -> None:
        actual = wilder_rsi([1, 2, 1, 3, 2, 4], 3)
        expected = [None, None, None, 75.0, 600.0 / 11.0, 75.0]
        for value, reference in zip(actual, expected):
            if reference is None:
                self.assertIsNone(value)
            else:
                self.assertAlmostEqual(value, reference)

    def test_t3_preserves_constant_series(self) -> None:
        actual = t3([None] + [7.5] * 30)
        self.assertEqual(actual[:25], [None] * 25)
        for value in actual[25:]:
            self.assertAlmostEqual(value, 7.5)


class BXTests(unittest.TestCase):
    def test_constant_prices_reach_positive_rsi_extreme(self) -> None:
        result = calculate_bx([10.0] * 60)
        self.assertEqual(result.short[:24], [None] * 24)
        self.assertEqual(result.long[:24], [None] * 24)
        self.assertEqual(result.short[24:], [50.0] * 36)
        self.assertEqual(result.long[24:], [50.0] * 36)
        self.assertEqual(result.t3[:48], [None] * 48)
        for value in result.t3[48:]:
            self.assertAlmostEqual(value, 50.0)

    def test_histogram_four_state_logic(self) -> None:
        values = [None, -3, -2, -4, 2, 1, 3]
        self.assertEqual(
            histogram_state(values),
            [
                None,
                None,
                "light_red",
                "dark_red",
                "bright_green",
                "dark_green",
                "bright_green",
            ],
        )

    def test_public_formula_reference_vector(self) -> None:
        closes = [10, 12, 9, 13, 8, 14, 7, 15, 11, 16, 10, 17]
        result = calculate_bx(
            closes,
            short_l1=2,
            short_l2=4,
            short_l3=3,
            long_l1=4,
            long_l2=3,
            t3_length=2,
        )
        expected_short = [
            None,
            None,
            None,
            None,
            None,
            None,
            -18.878441529193,
            8.046406672245,
            -4.759209009830,
            10.206096279921,
            -13.298503587194,
            9.475310699442,
        ]
        expected_long = [
            None,
            None,
            None,
            None,
            None,
            None,
            -14.041095890411,
            11.929967426710,
            6.656485137451,
            24.639485553813,
            1.329704698338,
            21.618149037875,
        ]
        expected_t3 = [None] * len(closes)
        for actual, expected in zip(result.short, expected_short):
            if expected is None:
                self.assertIsNone(actual)
            else:
                self.assertAlmostEqual(actual, expected, places=10)
        for actual, expected in zip(result.long, expected_long):
            if expected is None:
                self.assertIsNone(actual)
            else:
                self.assertAlmostEqual(actual, expected, places=10)
        for actual, expected in zip(result.t3, expected_t3):
            if expected is None:
                self.assertIsNone(actual)
            else:
                self.assertAlmostEqual(actual, expected, places=10)

    def test_new_listing_warmup_matches_completed_cifr_month(self) -> None:
        closes = [
            9.95, 10.26, 10.4, 10.83, 10.1, 9.93, 9.95, 9.92, 10.77,
            10.34, 7.86, 7.89, 4.63, 3.04, 3.05, 3.64, 3.03, 2.43,
            1.37, 1.72, 2.01, 1.26, 1.01, 0.7816, 0.56, 1.2, 1.52,
            2.33, 2.31, 2.54,
        ]

        result = calculate_bx(closes)

        self.assertEqual(result.short[:24], [None] * 24)
        self.assertEqual(result.short[-1], 50.0)

    def test_monthly_lookahead_off_expansion(self) -> None:
        timestamps = [
            date(2024, 1, 2),
            date(2024, 1, 31),
            date(2024, 2, 1),
            date(2024, 2, 29),
            date(2024, 3, 1),
            date(2024, 3, 28),
        ]
        parameters = {
            "short_l1": 1,
            "short_l2": 2,
            "short_l3": 1,
            "long_l1": 2,
            "long_l2": 1,
        }
        complete = calculate_bx_mtf(
            timestamps,
            [10, 12, 11, 14, 13, 10],
            "M",
            **parameters,
        )
        developing = calculate_bx_mtf(
            timestamps,
            [10, 12, 11, 14, 13, 10],
            "M",
            last_bucket_complete=False,
            **parameters,
        )
        realtime = calculate_bx_mtf(
            timestamps,
            [10, 12, 11, 14, 13, 10],
            "M",
            last_bucket_complete=False,
            realtime_last_bar=True,
            **parameters,
        )

        self.assertEqual(complete.buckets.closes, [12.0, 14.0, 10.0])
        self.assertEqual(complete.buckets.end_indices, [1, 3, 5])
        self.assertEqual(
            complete.on_source_bars.long,
            [None, None, None, None, None, -50.0],
        )
        self.assertEqual(
            developing.on_source_bars.long,
            [None, None, None, None, None, None],
        )
        self.assertEqual(
            realtime.on_source_bars.long,
            [None, None, None, None, None, -50.0],
        )

    def test_realtime_value_requires_an_open_last_bucket(self) -> None:
        with self.assertRaisesRegex(
            ValueError, "last_bucket_complete=False"
        ):
            calculate_bx_mtf(
                [date(2024, 1, 31)],
                [10],
                realtime_last_bar=True,
            )


if __name__ == "__main__":
    unittest.main()
