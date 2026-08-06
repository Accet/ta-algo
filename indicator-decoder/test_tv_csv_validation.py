"""Tests for TradingView CSV indicator validation."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bx import calculate_bx, calculate_bx_mtf
from fair_value_bands import FairValueBandsConfig
from tv_csv_validation import (
    compare_series,
    discover_columns,
    parse_number,
    parse_timestamp,
    read_tradingview_csv,
    validate_export,
)


def _write_csv(path: Path, headers: list[str], rows: list[list[object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(headers)
        writer.writerows(rows)


class CSVParsingTests(unittest.TestCase):
    def test_parses_tradingview_timestamps_and_na_numbers(self) -> None:
        self.assertEqual(parse_timestamp("2026-08-05").date().isoformat(), "2026-08-05")
        self.assertEqual(parse_timestamp("1754352000000").year, 2025)
        self.assertIsNone(parse_number("NaN"))
        self.assertEqual(parse_number("−1,234.5"), -1234.5)

    def test_retains_duplicate_plot_headers_and_discovers_public_titles(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.csv"
            _write_csv(
                path,
                [
                    "time",
                    "open",
                    "high",
                    "low",
                    "close",
                    "B-Xtrender Trend - Line",
                    "B-Xtrender Trend - Line",
                    "THT Fair value: Fair value basis",
                ],
                [["2026-01-01", 1, 2, 0, 1, 3, 3, 1]],
            )
            export = read_tradingview_csv(path)
            discovery = discover_columns(export)

        self.assertEqual(
            export.headers[-3:],
            (
                "B-Xtrender Trend - Line",
                "B-Xtrender Trend - Line [2]",
                "THT Fair value: Fair value basis",
            ),
        )
        self.assertEqual(
            discovery.matches["bx.long"],
            ("B-Xtrender Trend - Line", "B-Xtrender Trend - Line [2]"),
        )
        self.assertEqual(
            discovery.matches["fvb.basis"],
            ("THT Fair value: Fair value basis",),
        )


class ComparisonTests(unittest.TestCase):
    def test_strict_tolerance_and_na_transitions_are_reported(self) -> None:
        timestamps = tuple(datetime(2026, month, 1) for month in range(1, 5))
        comparison = compare_series(
            logical_name="example",
            reference_column="Plot",
            timestamps=timestamps,
            reference_values=(None, 10.0, 10.0, None),
            candidate_values=(None, 10.0 + 5e-8, 10.001, 9.0),
            row_indexes=(0, 1, 2, 3),
        )

        self.assertEqual(comparison.numeric_mismatches, 1)
        self.assertEqual(comparison.na_mismatches, 1)
        self.assertEqual([row.kind for row in comparison.mismatches], ["numeric", "reference_na"])
        self.assertEqual(
            [(item.timestamp, item.became_na) for item in comparison.reference_na_transitions],
            [
                ("2026-02-01T00:00:00", False),
                ("2026-04-01T00:00:00", True),
            ],
        )
        self.assertEqual(len(comparison.candidate_na_transitions), 1)


class EndToEndValidationTests(unittest.TestCase):
    def test_fvb_checks_chart_context_and_excludes_final_week(self) -> None:
        headers = [
            "time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "THT Fair value: Fair value basis",
        ]
        rows = [
            ["2026-01-05", 10, 12, 9, 11, 100, ""],
            ["2026-01-09", 11, 14, 10, 13, 100, ""],
            ["2026-01-12", 20, 23, 19, 22, 100, 11.5],
            ["2026-01-16", 22, 25, 21, 24, 100, 11.5],
            ["2026-01-19", 30, 34, 29, 33, 100, ""],
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fvb.csv"
            _write_csv(path, headers, rows)
            report = validate_export(
                read_tradingview_csv(path),
                indicator="fvb",
                chart_timeframe="1D",
                calculation_timeframe="1W",
                fvb_config=FairValueBandsConfig(
                    length=1,
                    calculation_timeframe="1W",
                    pivot_left=1,
                    pivot_right=1,
                ),
            )

        self.assertTrue(report.passed)
        self.assertEqual(report.completed_rows_checked, 4)
        self.assertEqual(report.comparisons[0].numeric_rows, 2)

    def test_volume_weighted_fvb_requires_exported_volume(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "no-volume.csv"
            _write_csv(
                path,
                ["time", "open", "high", "low", "close", "Fair value basis"],
                [
                    ["2026-01-05", 10, 11, 9, 10, 10],
                    ["2026-01-12", 11, 12, 10, 11, 11],
                ],
            )
            export = read_tradingview_csv(path)
            with self.assertRaisesRegex(ValueError, "Volume is required for VWMA"):
                validate_export(
                    export,
                    indicator="fvb",
                    chart_timeframe="1W",
                    calculation_timeframe="1W",
                    include_final_bucket=True,
                    fvb_config=FairValueBandsConfig(
                        smoothing_type="vwma",
                        length=1,
                        calculation_timeframe="1W",
                    ),
                )

    def test_bx_validates_monthly_holdout_and_finds_bad_row(self) -> None:
        closes = ([10, 12, 9, 13, 8, 14, 7, 15] * 4)[:30]
        expected = calculate_bx(closes).short
        rows: list[list[object]] = []
        for index, close in enumerate(closes, start=1):
            reference: object = "" if expected[index - 1] is None else expected[index - 1]
            if index == 27:
                reference = float(reference) + 0.01
            year = 2023 + (index - 1) // 12
            month = (index - 1) % 12 + 1
            rows.append(
                [f"{year}-{month:02d}-28", close, close, close, close, reference]
            )

        with TemporaryDirectory() as directory:
            path = Path(directory) / "bx.csv"
            _write_csv(
                path,
                ["time", "open", "high", "low", "close", "B-Xtrender Osc. - Histogram"],
                rows,
            )
            report = validate_export(
                read_tradingview_csv(path),
                indicator="bx",
                calculation_timeframe="1M",
            )

        self.assertFalse(report.passed)
        self.assertEqual(report.completed_rows_checked, 29)
        self.assertEqual(report.comparisons[0].numeric_mismatches, 1)
        self.assertEqual(report.comparisons[0].mismatches[0].row_number, 28)

    def test_bx_can_validate_chart_aligned_monthly_projection(self) -> None:
        timestamps = tuple(
            datetime.fromisoformat(value)
            for value in (
                "2024-01-02",
                "2024-01-31",
                "2024-02-01",
                "2024-02-29",
                "2024-03-01",
                "2024-03-28",
            )
        )
        closes = [10, 12, 11, 14, 13, 10]
        parameters = {
            "short_l1": 1,
            "short_l2": 2,
            "short_l3": 1,
            "long_l1": 2,
            "long_l2": 1,
        }
        expected = calculate_bx_mtf(
            timestamps, closes, "1M", **parameters
        ).on_source_bars.short
        rows = [
            [
                timestamp.date().isoformat(),
                close,
                close,
                close,
                close,
                "" if value is None else value,
            ]
            for timestamp, close, value in zip(timestamps, closes, expected)
        ]

        with TemporaryDirectory() as directory:
            path = Path(directory) / "bx-mtf.csv"
            _write_csv(
                path,
                ["time", "open", "high", "low", "close", "B-Xtrender Osc. - Histogram"],
                rows,
            )
            report = validate_export(
                read_tradingview_csv(path),
                indicator="bx",
                chart_timeframe="1D",
                calculation_timeframe="1M",
                include_final_bucket=True,
                bx_parameters=parameters,
            )

        self.assertTrue(report.passed)
        self.assertEqual(report.completed_rows_checked, 6)


if __name__ == "__main__":
    unittest.main()
