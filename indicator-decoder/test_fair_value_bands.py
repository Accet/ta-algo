import unittest
from datetime import date, datetime, timedelta

from fair_value_bands import (
    Bar,
    FairValueBands,
    FairValueBandsConfig,
    aggregate_bars,
    aggregate_timeframe_bars,
    calculate_fair_value_bands,
    calculate_mtf,
    calculate_tht_simplified,
    confirmed_pivot_high,
    confirmed_pivot_low,
    ema,
    hma,
    ohlc4,
    pine_array_median,
    rma,
    rolling_median,
    sma,
    vwma,
    wma,
)


class FairValueBandsTests(unittest.TestCase):
    def test_ohlc4_sma_and_warmup(self) -> None:
        bars = [
            Bar(1, 1.0, 3.0, 0.0, 4.0),
            Bar(2, 2.0, 4.0, 1.0, 5.0),
            Bar(3, 3.0, 5.0, 2.0, 6.0),
        ]

        self.assertEqual(ohlc4(bars[0]), 2.0)
        self.assertIsNone(sma([2.0, None, 3.0], 3))
        self.assertEqual(sma([2.0, None, 3.0, 4.0], 3), 3.0)

        points = calculate_fair_value_bands(
            bars, FairValueBandsConfig(length=3)
        )
        self.assertIsNone(points[0].basis)
        self.assertIsNone(points[1].basis)
        self.assertEqual(points[2].basis, 3.0)

    def test_na_pushes_remain_in_state_but_median_ignores_them(self) -> None:
        engine = FairValueBands(FairValueBandsConfig(length=1))
        first = engine.update(Bar(1, 10.0, 12.0, 8.0, 10.0))
        second = engine.update(Bar(2, 20.0, 20.0, 20.0, 20.0))

        self.assertEqual(first.median_up_deviation, 1.2)
        self.assertEqual(first.median_down_deviation, 0.8)
        self.assertEqual(engine.state.deviation_up, (1.2, None))
        self.assertEqual(engine.state.deviation_down, (0.8, None))
        self.assertEqual(second.median_up_deviation, 1.2)
        self.assertEqual(second.upper_threshold, 24.0)
        self.assertEqual(pine_array_median([None, 1.0, 3.0, None]), 2.0)

    def test_basis_source_is_independent_from_ohlc4_pivot_source(self) -> None:
        bars = [
            Bar(1, 1.0, 5.0, 0.0, 4.0),
            Bar(2, 2.0, 9.0, 1.0, 8.0),
        ]
        points = calculate_fair_value_bands(
            bars,
            FairValueBandsConfig(
                basis_source="Close", smoothing_type="SMA", length=2
            ),
        )

        self.assertEqual(points[-1].basis, 6.0)
        self.assertEqual(points[-1].ohlc4, 5.0)
        self.assertAlmostEqual(points[-1].ohlc_spread, 5.0 / 6.0)

    def test_moving_average_choices_match_pine_warmup_and_seeding(self) -> None:
        values = [1.0, 2.0, 3.0, 4.0]

        self.assertAlmostEqual(ema(values, 3), 3.125)
        self.assertIsNone(rma(values[:2], 3))
        self.assertAlmostEqual(rma(values, 3), 8.0 / 3.0)
        self.assertAlmostEqual(wma(values[-3:], 3), 10.0 / 3.0)
        self.assertEqual(rolling_median([1.0, 100.0, 3.0, 4.0], 3), 4.0)
        self.assertIsNone(hma(values, 4))
        self.assertAlmostEqual(hma(values + [5.0], 4), 5.0)
        self.assertAlmostEqual(
            hma([float(value) for value in range(1, 10)], 8), 9.0
        )

    def test_vwma_and_anchored_vwap_use_bar_volume(self) -> None:
        self.assertEqual(vwma([10.0, 20.0], [1.0, 3.0], 2), 17.5)

        engine = FairValueBands(
            FairValueBandsConfig(
                basis_source="close",
                smoothing_type="vwap",
                vwap_anchor_timeframe="1D",
            )
        )
        first = engine.update(
            Bar(date(2026, 1, 2), 10.0, 10.0, 10.0, 10.0, 1.0)
        )
        second = engine.update(
            Bar(date(2026, 1, 2), 20.0, 20.0, 20.0, 20.0, 3.0)
        )
        reset = engine.update(
            Bar(date(2026, 1, 3), 30.0, 30.0, 30.0, 30.0, 2.0)
        )

        self.assertEqual(first.basis, 10.0)
        self.assertEqual(second.basis, 17.5)
        self.assertEqual(reset.basis, 30.0)

    def test_deviation_cap_is_checked_before_push(self) -> None:
        engine = FairValueBands(FairValueBandsConfig(length=1))
        for index in range(1002):
            upper_ratio = 1.01 + index * 0.000001
            lower_ratio = 2.0 - upper_ratio
            engine.update(
                Bar(
                    index,
                    100.0,
                    100.0 * upper_ratio,
                    100.0 * lower_ratio,
                    100.0,
                )
            )

        state = engine.state
        self.assertEqual(len(state.deviation_up), 1001)
        self.assertAlmostEqual(state.deviation_up[0], 1.010001)
        self.assertAlmostEqual(state.deviation_up[-1], 1.011001)

    def test_pivots_confirm_five_bars_late_and_resolve_equalities(self) -> None:
        values = [1.0, 2.0, 3.0, 4.0, 5.0, 10.0, 9.0, 8.0, 7.0, 6.0, 5.0]
        self.assertIsNone(confirmed_pivot_high(values[:-1]))
        self.assertEqual(confirmed_pivot_high(values), 10.0)
        self.assertEqual(
            confirmed_pivot_high([10.0, 2.0, 3.0, 4.0, 5.0, 10.0, 9.0, 8.0, 7.0, 6.0, 5.0]),
            10.0,
        )
        self.assertIsNone(
            confirmed_pivot_high([1.0, 2.0, 3.0, 4.0, 5.0, 10.0, 9.0, 8.0, 10.0, 6.0, 5.0])
        )
        self.assertEqual(
            confirmed_pivot_low([10.0, 9.0, 8.0, 7.0, 6.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]),
            1.0,
        )

    def test_confirmed_pivot_is_filtered_on_the_current_bar(self) -> None:
        engine = FairValueBands(FairValueBandsConfig(length=2))
        engine.update(Bar("seed-1", 100.0, 101.0, 99.0, 100.0))
        engine.update(Bar("seed-2", 100.0, 101.0, 99.0, 100.0))

        desired_spreads = [
            1.02,
            1.04,
            1.06,
            1.08,
            1.10,
            1.20,
            1.11,
            1.09,
            1.07,
            1.05,
            1.03,
        ]
        price = 100.0
        point = None
        for index, spread in enumerate(desired_spreads):
            price = spread * price / (2.0 - spread)
            point = engine.update(Bar(index, price, price, price, price))

        assert point is not None
        self.assertAlmostEqual(point.confirmed_pivot_high, 1.20)
        self.assertAlmostEqual(point.median_pivot_high, 1.20)
        self.assertEqual(len(engine.state.pivot_highs), 11)
        self.assertEqual(
            sum(value is not None for value in engine.state.pivot_highs), 1
        )
        self.assertAlmostEqual(point.upper_1, point.basis * 1.20)

    def test_cross_trend_retains_state_when_neither_rule_matches(self) -> None:
        engine = FairValueBands(FairValueBandsConfig(length=2))
        engine.update(Bar(1, 10.0, 11.0, 9.0, 10.0))
        seeded = engine.update(Bar(2, 10.0, 11.0, 9.0, 10.0))
        bullish = engine.update(Bar(3, 20.0, 20.0, 20.0, 20.0))
        neutral = engine.update(Bar(4, 17.5, 17.5, 17.5, 17.5))
        bearish = engine.update(Bar(5, 5.0, 5.0, 5.0, 5.0))

        self.assertEqual(seeded.direction, 0)
        self.assertEqual(bullish.direction, 1)
        self.assertEqual(neutral.direction, 1)
        self.assertEqual(bearish.direction, -1)

    def test_mtf_aggregates_ohlcv_before_running_state(self) -> None:
        source = [
            Bar(datetime(2026, 1, 2, 9), 10.0, 12.0, 9.0, 11.0, 5.0),
            Bar(datetime(2026, 1, 2, 10), 11.0, 13.0, 10.0, 12.0, 6.0),
            Bar(datetime(2026, 1, 3, 9), 12.0, 14.0, 11.0, 13.0, 7.0),
            Bar(datetime(2026, 1, 3, 10), 13.0, 15.0, 12.0, 14.0, 8.0),
        ]
        bucket = lambda bar: bar.timestamp.date()
        aggregated = aggregate_bars(source, bucket)

        self.assertEqual(
            aggregated[0],
            Bar(source[0].timestamp.date(), 10.0, 13.0, 9.0, 12.0, 11.0),
        )
        self.assertEqual(
            calculate_mtf(source, bucket, FairValueBandsConfig(length=1)),
            calculate_fair_value_bands(
                aggregated, FairValueBandsConfig(length=1)
            ),
        )

    def test_configured_calculation_timeframe_uses_calendar_buckets(self) -> None:
        source = [
            Bar(date(2026, 1, 2), 10.0, 12.0, 9.0, 11.0, 5.0),
            Bar(date(2026, 1, 5), 11.0, 13.0, 10.0, 12.0, 6.0),
            Bar(date(2026, 1, 6), 12.0, 14.0, 11.0, 13.0, 7.0),
        ]
        config = FairValueBandsConfig(length=1, calculation_timeframe="1W")

        aggregated = aggregate_timeframe_bars(source, "1W")
        configured = calculate_mtf(source, config=config)

        self.assertEqual(
            [bar.timestamp for bar in aggregated],
            [date(2025, 12, 29), date(2026, 1, 5)],
        )
        self.assertEqual(configured, calculate_fair_value_bands(aggregated, config))

    def test_tht_simplified_projects_confirmed_weekly_values_per_chart_bar(self) -> None:
        calculation = [
            Bar(date(2024, 1, 1), 100.0, 110.0, 90.0, 100.0),
            Bar(date(2024, 1, 8), 100.0, 140.0, 120.0, 140.0),
            Bar(date(2024, 1, 15), 100.0, 130.0, 115.0, 130.0),
            # This is the still-open calculation bar and must not be projected.
            Bar(date(2024, 1, 22), 100.0, 1000.0, 1.0, 900.0),
        ]
        chart = [
            Bar(date(2024, 1, 1) + timedelta(days=week * 7 + day), 1, 1, 1, 1)
            for week in range(4)
            for day in range(5)
        ]
        config = FairValueBandsConfig(
            basis_source="open",
            length=1,
            pivot_left=1,
            pivot_right=1,
            calculation_timeframe="1W",
        )

        result = calculate_tht_simplified(
            chart, "1D", config, calculation_bars=calculation
        )

        self.assertEqual(result.effective_timeframe, "1W")
        self.assertEqual(
            result.projected_calculation_indexes,
            (None,) * 5 + (0,) * 5 + (1,) * 5 + (2,) * 5,
        )
        self.assertTrue(all(point is None for point in result.points[:5]))
        projected_ohlcv = [
            None
            if bar is None
            else (bar.open, bar.high, bar.low, bar.close, bar.volume)
            for bar in result.projected_bars[5:10]
        ]
        self.assertEqual(projected_ohlcv, [projected_ohlcv[0]] * 5)
        last = result.points[-1]
        assert last is not None
        # Five repeated high-week values followed by five lower-week values
        # confirm the most recent member of the plateau under exact 5/5 pivots.
        self.assertEqual(last.confirmed_pivot_high, 1.25)
        self.assertEqual(last.median_pivot_high, 1.25)
        self.assertEqual(last.upper_1, 125.0)
        self.assertEqual(last.upper_2, 150.0)

        fixed_five = calculate_tht_simplified(
            chart,
            "1D",
            FairValueBandsConfig(
                basis_source="open",
                length=1,
                pivot_left=5,
                pivot_right=5,
                calculation_timeframe="1W",
            ),
            calculation_bars=calculation,
        )
        self.assertEqual(result.points, fixed_five.points)

    def test_tht_simplified_incomplete_calculation_bar_does_not_repaint(self) -> None:
        calculation = [
            Bar(date(2024, 1, 1), 10, 12, 8, 11),
            Bar(date(2024, 1, 8), 20, 22, 18, 21),
            Bar(date(2024, 1, 15), 30, 32, 28, 31),
        ]
        chart = [
            Bar(date(2024, 1, 8) + timedelta(days=day), 1, 1, 1, 1)
            for day in range(12)
            if (date(2024, 1, 8) + timedelta(days=day)).weekday() < 5
        ]
        config = FairValueBandsConfig(
            basis_source="open", length=1, calculation_timeframe="1W"
        )

        first = calculate_tht_simplified(
            chart, "1D", config, calculation_bars=calculation
        )
        changed_open_bar = calculation[:-1] + [
            Bar(date(2024, 1, 15), 3000, 3200, 2800, 3100)
        ]
        second = calculate_tht_simplified(
            chart, "1D", config, calculation_bars=changed_open_bar
        )

        self.assertEqual(first.projected_calculation_indexes[-5:], (1,) * 5)
        self.assertEqual(first.projected_bars, second.projected_bars)
        self.assertEqual(first.points, second.points)

    def test_tht_simplified_can_expose_developing_tuple_on_realtime_last_bar(self) -> None:
        calculation = [
            Bar(date(2024, 1, 1), 10, 12, 8, 11),
            Bar(date(2024, 1, 8), 20, 22, 18, 21),
            Bar(date(2024, 1, 15), 30, 32, 28, 31),
        ]
        chart = [
            Bar(date(2024, 1, 8) + timedelta(days=day), 1, 1, 1, 1)
            for day in range(12)
            if (date(2024, 1, 8) + timedelta(days=day)).weekday() < 5
        ]
        config = FairValueBandsConfig(
            basis_source="open", length=1, calculation_timeframe="1W"
        )

        confirmed = calculate_tht_simplified(
            chart, "4H", config, calculation_bars=calculation
        )
        realtime = calculate_tht_simplified(
            chart,
            "4H",
            config,
            calculation_bars=calculation,
            realtime_last_bar=True,
        )

        self.assertEqual(confirmed.points[:-1], realtime.points[:-1])
        self.assertEqual(confirmed.projected_calculation_indexes[-1], 1)
        self.assertEqual(realtime.projected_calculation_indexes[-1], 2)
        assert confirmed.points[-1] is not None
        assert realtime.points[-1] is not None
        self.assertEqual(confirmed.points[-1].basis, 20.0)
        self.assertEqual(realtime.points[-1].basis, 30.0)

        with self.assertRaisesRegex(ValueError, "intraday chart"):
            calculate_tht_simplified(
                chart,
                "1D",
                config,
                calculation_bars=calculation,
                realtime_last_bar=True,
            )

    def test_tht_simplified_uses_chart_timeframe_when_it_is_not_lower(self) -> None:
        weekly = [
            Bar(date(2024, 1, 1), 10, 12, 8, 11),
            Bar(date(2024, 1, 8), 20, 22, 18, 21),
        ]
        config = FairValueBandsConfig(
            basis_source="open", length=1, calculation_timeframe="1W"
        )

        native_weekly = calculate_tht_simplified(weekly, "1W", config)
        self.assertEqual(native_weekly.effective_timeframe, "1W")
        self.assertEqual(native_weekly.projected_calculation_indexes, (0, 1))
        self.assertEqual(native_weekly.projected_basis, (10.0, 20.0))

        monthly = [
            Bar(date(2024, 1, 1), 100, 120, 80, 110),
            Bar(date(2024, 2, 1), 200, 220, 180, 210),
        ]
        native_monthly = calculate_tht_simplified(
            monthly, "1M", config, calculation_bars=weekly
        )
        self.assertEqual(native_monthly.effective_timeframe, "1M")
        self.assertEqual(native_monthly.calculation_bars, tuple(monthly))
        self.assertEqual(native_monthly.projected_calculation_indexes, (0, 1))
        self.assertEqual(native_monthly.projected_basis, (100.0, 200.0))


if __name__ == "__main__":
    unittest.main()
