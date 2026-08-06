"""Validate reconstructed indicators against TradingView CSV chart exports.

The validator uses only Python's standard library plus the clean-room engines in
this directory. With ``--chart-timeframe``, BX and FVB are compared on every
chart bar using their multi-timeframe execution models; BX falls back to
confirmed calculation-bucket ends when it is omitted. The final calculation
bucket is excluded by default because a CSV export alone cannot prove that it
is complete.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from math import isfinite
from pathlib import Path
from typing import Iterable, Sequence

from bx import calculate_bx, calculate_bx_mtf
from fair_value_bands import (
    Bar,
    FairValueBandsConfig,
    aggregate_timeframe_bars,
    calculate_tht_simplified,
    timeframe_bucket,
)


ABSOLUTE_TOLERANCE = 1e-10
RELATIVE_TOLERANCE = 1e-8
NA_MARKERS = {"", "-", "--", "na", "n/a", "nan", "null", "none"}


@dataclass(frozen=True, slots=True)
class TradingViewExport:
    path: str
    headers: tuple[str, ...]
    original_headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]

    def column(self, header: str) -> tuple[str, ...]:
        try:
            index = self.headers.index(header)
        except ValueError as error:
            raise KeyError(f"CSV column not found: {header}") from error
        return tuple(row[index] for row in self.rows)


@dataclass(frozen=True, slots=True)
class ColumnDiscovery:
    """Logical names mapped to one or more equally plausible CSV headers."""

    matches: dict[str, tuple[str, ...]]
    unmatched_headers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class NAMarkerTransition:
    timestamp: str
    became_na: bool


@dataclass(frozen=True, slots=True)
class MismatchRow:
    row_number: int
    timestamp: str
    kind: str
    reference: float | None
    candidate: float | None
    absolute_error: float | None
    tolerance: float | None


@dataclass(frozen=True, slots=True)
class SeriesComparison:
    logical_name: str
    reference_column: str
    rows_checked: int
    numeric_rows: int
    matching_na_rows: int
    numeric_mismatches: int
    na_mismatches: int
    max_absolute_error: float | None
    reference_na_transitions: tuple[NAMarkerTransition, ...]
    candidate_na_transitions: tuple[NAMarkerTransition, ...]
    mismatches: tuple[MismatchRow, ...]

    @property
    def passed(self) -> bool:
        return self.numeric_mismatches == 0 and self.na_mismatches == 0


@dataclass(frozen=True, slots=True)
class ValidationReport:
    csv_path: str
    indicator: str
    chart_timeframe: str | None
    calculation_timeframe: str
    total_csv_rows: int
    completed_rows_checked: int
    included_final_bucket: bool
    discovered_columns: dict[str, tuple[str, ...]]
    comparisons: tuple[SeriesComparison, ...]

    @property
    def passed(self) -> bool:
        return bool(self.comparisons) and all(item.passed for item in self.comparisons)


_ALIASES: dict[str, tuple[str, ...]] = {
    "time": ("time", "timestamp", "date", "datetime"),
    "open": ("open",),
    "high": ("high",),
    "low": ("low",),
    "close": ("close",),
    "volume": ("volume", "vol"),
    "bx.short": (
        "b xtrender osc histogram",
        "b xtrender oscillator histogram",
        "short term xtrender",
        "bx short",
        "=tht multi timeframe bx",
    ),
    "bx.long": (
        "b xtrender trend histogram",
        "b xtrender trend line",
        "long term xtrender",
        "bx long",
    ),
    "bx.t3": (
        "b xtrender shadow",
        "b xtrender color",
        "bx t3",
        "t3 overlay",
    ),
    "fvb.ohlc4": ("ohlc4",),
    "fvb.threshold_up": ("threshold band up", "upper threshold", "threshold up"),
    "fvb.threshold_down": (
        "threshold band down",
        "lower threshold",
        "threshold down",
    ),
    "fvb.basis": ("fair value basis", "basis"),
    "fvb.upper_1": (
        "fair value deviation band up 1x",
        "upper deviation 1",
        "upper 1",
    ),
    "fvb.upper_2": (
        "fair value deviation band up 2x",
        "upper deviation 2",
        "upper 2",
    ),
    "fvb.upper_3": (
        "fair value deviation band up 3x",
        "upper deviation 3",
        "upper 3",
    ),
    "fvb.lower_1": (
        "fair value deviation band down 1x",
        "lower deviation 1",
        "lower 1",
    ),
    "fvb.lower_2": (
        "fair value deviation band down 2x",
        "lower deviation 2",
        "lower 2",
    ),
    "fvb.lower_3": (
        "fair value deviation band down 3x",
        "lower deviation 3",
        "lower 3",
    ),
}

_BX_FIELDS = {
    "bx.short": "short",
    "bx.long": "long",
    "bx.t3": "t3",
}

_FVB_FIELDS = {
    "fvb.ohlc4": "ohlc4",
    "fvb.threshold_up": "upper_threshold_boosted",
    "fvb.threshold_down": "lower_threshold_boosted",
    "fvb.basis": "basis",
    "fvb.upper_1": "upper_1",
    "fvb.upper_2": "upper_2",
    "fvb.upper_3": "upper_3",
    "fvb.lower_1": "lower_1",
    "fvb.lower_2": "lower_2",
    "fvb.lower_3": "lower_3",
}


def read_tradingview_csv(path: str | Path) -> TradingViewExport:
    """Read a TradingView export while retaining duplicate plot columns."""

    csv_path = Path(path)
    with csv_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        try:
            original_headers = tuple(value.strip() for value in next(reader))
        except StopIteration as error:
            raise ValueError("CSV export is empty") from error
        if not original_headers or all(not header for header in original_headers):
            raise ValueError("CSV export has no headers")

        headers = _deduplicate_headers(original_headers)
        rows: list[tuple[str, ...]] = []
        for number, raw in enumerate(reader, start=2):
            if not raw or all(not value.strip() for value in raw):
                continue
            if len(raw) > len(headers):
                raise ValueError(f"CSV row {number} has more fields than its header")
            padded = raw + [""] * (len(headers) - len(raw))
            rows.append(tuple(value.strip() for value in padded))

    if not rows:
        raise ValueError("CSV export contains no data rows")
    return TradingViewExport(
        path=str(csv_path),
        headers=headers,
        original_headers=original_headers,
        rows=tuple(rows),
    )


def discover_columns(
    export: TradingViewExport, overrides: dict[str, str] | None = None
) -> ColumnDiscovery:
    """Identify OHLCV and known TradingView plot titles.

    A logical field can have multiple matches, which is useful for indicators
    that export the same series as both a line and a histogram.  Required price
    fields must resolve uniquely during validation.  ``overrides`` replaces
    auto-discovery for protected scripts with generic plot titles.
    """

    matches: dict[str, tuple[str, ...]] = {}
    assigned: set[str] = set()
    for logical, aliases in _ALIASES.items():
        scored: list[tuple[int, str]] = []
        for effective, original in zip(export.headers, export.original_headers):
            score = _alias_score(_normalize_header(original), aliases)
            if score:
                scored.append((score, effective))
        if scored:
            best = max(score for score, _ in scored)
            winners = tuple(header for score, header in scored if score == best)
            matches[logical] = winners
            assigned.update(winners)

    for logical, requested in (overrides or {}).items():
        matches[logical] = (_resolve_requested_header(export, requested),)
        assigned.update(matches[logical])

    return ColumnDiscovery(
        matches=matches,
        unmatched_headers=tuple(header for header in export.headers if header not in assigned),
    )


def validate_export(
    export: TradingViewExport,
    *,
    indicator: str,
    calculation_timeframe: str,
    chart_timeframe: str | None = None,
    include_final_bucket: bool = False,
    realtime_last_bar: bool = False,
    overrides: dict[str, str] | None = None,
    fvb_config: FairValueBandsConfig | None = None,
    bx_parameters: dict[str, int | float] | None = None,
    absolute_tolerance: float = ABSOLUTE_TOLERANCE,
    relative_tolerance: float = RELATIVE_TOLERANCE,
) -> ValidationReport:
    """Recompute an indicator and compare it with discovered export columns."""

    kind = indicator.strip().lower().replace("_", "-")
    if kind not in {"bx", "fvb", "fair-value-bands"}:
        raise ValueError("indicator must be 'bx' or 'fvb'")
    if absolute_tolerance < 0 or relative_tolerance < 0:
        raise ValueError("tolerances must be non-negative")
    if realtime_last_bar and include_final_bucket:
        raise ValueError(
            "realtime_last_bar and include_final_bucket are mutually exclusive"
        )

    discovery = discover_columns(export, overrides)
    time_header = _required_unique(discovery, "time")
    timestamps = tuple(parse_timestamp(value) for value in export.column(time_header))
    _validate_timestamp_order(timestamps)
    bars = _read_bars(export, discovery, timestamps)
    groups = _bucket_groups(timestamps, calculation_timeframe)
    aggregated = aggregate_timeframe_bars(bars, calculation_timeframe)
    if len(aggregated) != len(groups):
        raise AssertionError("internal bucket alignment failure")

    if kind == "bx":
        if chart_timeframe is None:
            selected_groups = groups if include_final_bucket else groups[:-1]
            selected_indexes = tuple(end for _, end in selected_groups)
            candidate_indexes = tuple(range(len(selected_groups)))
            if not selected_indexes:
                raise ValueError(
                    "CSV does not contain a confirmed calculation-timeframe bucket"
                )
            calculated = calculate_bx(
                [bar.close for bar in aggregated], **(bx_parameters or {})
            )
            candidate_by_logical = {
                logical: tuple(getattr(calculated, field))
                for logical, field in _BX_FIELDS.items()
            }
        else:
            calculated_mtf = calculate_bx_mtf(
                timestamps,
                [bar.close for bar in bars],
                calculation_timeframe,
                last_bucket_complete=include_final_bucket,
                realtime_last_bar=realtime_last_bar,
                **(bx_parameters or {}),
            )
            candidate_by_logical = {
                logical: tuple(getattr(calculated_mtf.on_source_bars, field))
                for logical, field in _BX_FIELDS.items()
            }
            if include_final_bucket or realtime_last_bar:
                selected_indexes = tuple(range(len(bars)))
            else:
                if len(groups) < 2:
                    raise ValueError(
                        "CSV does not contain a confirmed calculation-timeframe bucket"
                    )
                selected_indexes = tuple(range(groups[-2][1] + 1))
            candidate_indexes = selected_indexes
        fields = _BX_FIELDS
        report_kind = "bx"
    else:
        if chart_timeframe is None:
            raise ValueError("chart_timeframe is required for FVB validation")
        resolved_config = fvb_config or FairValueBandsConfig(
            calculation_timeframe=calculation_timeframe
        )
        if (
            resolved_config.smoothing_type.lower() in {"vwma", "vwap"}
            and not discovery.matches.get("volume")
        ):
            raise ValueError(
                f"Volume is required for {resolved_config.smoothing_type.upper()} validation"
            )
        result = calculate_tht_simplified(
            bars,
            chart_timeframe,
            resolved_config,
            calculation_bars=aggregated,
            realtime_last_bar=realtime_last_bar,
        )
        candidate_by_logical = {
            logical: tuple(
                None if point is None else getattr(point, field)
                for point in result.points
            )
            for logical, field in _FVB_FIELDS.items()
        }
        if include_final_bucket or realtime_last_bar:
            selected_indexes = tuple(range(len(bars)))
        else:
            if len(groups) < 2:
                raise ValueError(
                    "CSV does not contain a confirmed calculation-timeframe bucket"
                )
            selected_indexes = tuple(range(groups[-2][1] + 1))
        candidate_indexes = selected_indexes
        fields = _FVB_FIELDS
        report_kind = "fvb"

    comparisons: list[SeriesComparison] = []
    for logical in fields:
        for reference_header in discovery.matches.get(logical, ()):
            reference = tuple(parse_number(value) for value in export.column(reference_header))
            candidates = candidate_by_logical[logical]
            comparisons.append(
                compare_series(
                    logical_name=logical,
                    reference_column=reference_header,
                    timestamps=timestamps,
                    reference_values=reference,
                    candidate_values=tuple(candidates[index] for index in candidate_indexes),
                    row_indexes=selected_indexes,
                    absolute_tolerance=absolute_tolerance,
                    relative_tolerance=relative_tolerance,
                )
            )

    if not comparisons:
        available = ", ".join(export.headers)
        raise ValueError(
            f"No {report_kind} plot columns were identified. Available columns: {available}. "
            "Use --column LOGICAL=HEADER to map a protected script's generic plot title."
        )

    return ValidationReport(
        csv_path=export.path,
        indicator=report_kind,
        chart_timeframe=chart_timeframe,
        calculation_timeframe=calculation_timeframe,
        total_csv_rows=len(export.rows),
        completed_rows_checked=len(selected_indexes),
        included_final_bucket=include_final_bucket,
        discovered_columns=discovery.matches,
        comparisons=tuple(comparisons),
    )


def compare_series(
    *,
    logical_name: str,
    reference_column: str,
    timestamps: Sequence[datetime],
    reference_values: Sequence[float | None],
    candidate_values: Sequence[float | None],
    row_indexes: Sequence[int],
    absolute_tolerance: float = ABSOLUTE_TOLERANCE,
    relative_tolerance: float = RELATIVE_TOLERANCE,
) -> SeriesComparison:
    """Compare selected CSV rows and report every numeric/NA mismatch."""

    if len(reference_values) != len(timestamps):
        raise ValueError("reference_values must align with timestamps")
    if len(candidate_values) != len(row_indexes):
        raise ValueError("candidate_values must align with row_indexes")

    mismatches: list[MismatchRow] = []
    numeric_rows = 0
    matching_na_rows = 0
    numeric_mismatches = 0
    na_mismatches = 0
    max_error: float | None = None
    selected_reference: list[float | None] = []

    for row_index, candidate in zip(row_indexes, candidate_values):
        reference = reference_values[row_index]
        selected_reference.append(reference)
        timestamp = timestamps[row_index].isoformat()
        if reference is None and candidate is None:
            matching_na_rows += 1
            continue
        if reference is None or candidate is None:
            na_mismatches += 1
            mismatches.append(
                MismatchRow(
                    row_number=row_index + 2,
                    timestamp=timestamp,
                    kind="reference_na" if reference is None else "candidate_na",
                    reference=reference,
                    candidate=candidate,
                    absolute_error=None,
                    tolerance=None,
                )
            )
            continue

        numeric_rows += 1
        error = abs(candidate - reference)
        tolerance = max(
            absolute_tolerance,
            relative_tolerance * max(1.0, abs(reference)),
        )
        max_error = error if max_error is None else max(max_error, error)
        if error > tolerance:
            numeric_mismatches += 1
            mismatches.append(
                MismatchRow(
                    row_number=row_index + 2,
                    timestamp=timestamp,
                    kind="numeric",
                    reference=reference,
                    candidate=candidate,
                    absolute_error=error,
                    tolerance=tolerance,
                )
            )

    selected_timestamps = tuple(timestamps[index] for index in row_indexes)
    return SeriesComparison(
        logical_name=logical_name,
        reference_column=reference_column,
        rows_checked=len(row_indexes),
        numeric_rows=numeric_rows,
        matching_na_rows=matching_na_rows,
        numeric_mismatches=numeric_mismatches,
        na_mismatches=na_mismatches,
        max_absolute_error=max_error,
        reference_na_transitions=_na_transitions(selected_timestamps, selected_reference),
        candidate_na_transitions=_na_transitions(selected_timestamps, candidate_values),
        mismatches=tuple(mismatches),
    )


def parse_timestamp(value: str) -> datetime:
    text = value.strip()
    if not text:
        raise ValueError("timestamp cannot be empty")
    try:
        numeric = float(text)
    except ValueError:
        numeric = None
    if numeric is not None and isfinite(numeric):
        magnitude = abs(numeric)
        if magnitude >= 1e14:
            numeric /= 1_000_000.0
        elif magnitude >= 1e11:
            numeric /= 1_000.0
        return datetime.fromtimestamp(numeric, timezone.utc)

    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        try:
            parsed_date = date.fromisoformat(normalized)
        except ValueError as error:
            raise ValueError(f"unsupported TradingView timestamp: {value}") from error
        return datetime.combine(parsed_date, datetime.min.time())
    return parsed


def parse_number(value: str) -> float | None:
    text = value.strip().lower().replace("−", "-")
    if text in NA_MARKERS:
        return None
    try:
        result = float(text.replace(",", ""))
    except ValueError as error:
        raise ValueError(f"invalid numeric CSV value: {value}") from error
    return result if isfinite(result) else None


def report_as_text(report: ValidationReport, max_mismatch_rows: int = 20) -> str:
    lines = [
        f"CSV: {report.csv_path}",
        f"Indicator: {report.indicator}; chart timeframe: {report.chart_timeframe or 'not supplied'}; "
        f"calculation timeframe: {report.calculation_timeframe}",
        f"Rows: {report.total_csv_rows} CSV; {report.completed_rows_checked} rows checked; "
        f"final bucket included: {report.included_final_bucket}",
    ]
    for item in report.comparisons:
        status = "PASS" if item.passed else "FAIL"
        error = "NA" if item.max_absolute_error is None else f"{item.max_absolute_error:.12g}"
        lines.append(
            f"[{status}] {item.logical_name} <- {item.reference_column}: "
            f"numeric={item.numeric_rows}, matching_NA={item.matching_na_rows}, "
            f"numeric_mismatches={item.numeric_mismatches}, NA_mismatches={item.na_mismatches}, "
            f"max_abs_error={error}"
        )
        lines.append(
            "  NA transitions reference="
            f"{_format_transitions(item.reference_na_transitions)} candidate="
            f"{_format_transitions(item.candidate_na_transitions)}"
        )
        for mismatch in item.mismatches[:max_mismatch_rows]:
            lines.append(
                f"  row {mismatch.row_number} {mismatch.timestamp} {mismatch.kind}: "
                f"reference={mismatch.reference!r} candidate={mismatch.candidate!r} "
                f"error={mismatch.absolute_error!r} tolerance={mismatch.tolerance!r}"
            )
        omitted = len(item.mismatches) - max_mismatch_rows
        if omitted > 0:
            lines.append(f"  ... {omitted} additional mismatch rows omitted")
    lines.append("OVERALL: " + ("PASS" if report.passed else "FAIL"))
    return "\n".join(lines)


def _deduplicate_headers(headers: Sequence[str]) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    output: list[str] = []
    for header in headers:
        counts[header] = counts.get(header, 0) + 1
        suffix = "" if counts[header] == 1 else f" [{counts[header]}]"
        output.append(header + suffix)
    return tuple(output)


def _normalize_header(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def _alias_score(header: str, aliases: Sequence[str]) -> int:
    best = 0
    for alias in aliases:
        exact_only = alias.startswith("=")
        normalized_alias = _normalize_header(alias[1:] if exact_only else alias)
        if header == normalized_alias:
            best = max(best, 1000 + len(normalized_alias))
        elif not exact_only and header.endswith(" " + normalized_alias):
            best = max(best, 800 + len(normalized_alias))
        elif not exact_only and f" {normalized_alias} " in f" {header} ":
            best = max(best, 600 + len(normalized_alias))
    return best


def _resolve_requested_header(export: TradingViewExport, requested: str) -> str:
    if requested in export.headers:
        return requested
    originals = [
        effective
        for effective, original in zip(export.headers, export.original_headers)
        if original == requested
    ]
    if len(originals) == 1:
        return originals[0]
    if len(originals) > 1:
        raise ValueError(
            f"Column override '{requested}' is duplicated; use its disambiguated name: "
            + ", ".join(originals)
        )
    raise ValueError(f"Column override not present in CSV: {requested}")


def _required_unique(discovery: ColumnDiscovery, logical: str) -> str:
    matches = discovery.matches.get(logical, ())
    if len(matches) != 1:
        resolution = "not found" if not matches else "ambiguous: " + ", ".join(matches)
        raise ValueError(f"Required CSV column '{logical}' is {resolution}")
    return matches[0]


def _read_bars(
    export: TradingViewExport,
    discovery: ColumnDiscovery,
    timestamps: Sequence[datetime],
) -> tuple[Bar, ...]:
    fields = {
        name: tuple(parse_number(value) for value in export.column(_required_unique(discovery, name)))
        for name in ("open", "high", "low", "close")
    }
    volume_headers = discovery.matches.get("volume", ())
    if len(volume_headers) > 1:
        raise ValueError("Required CSV column 'volume' is ambiguous: " + ", ".join(volume_headers))
    volumes = (
        tuple(parse_number(value) for value in export.column(volume_headers[0]))
        if volume_headers
        else (0.0,) * len(timestamps)
    )
    bars: list[Bar] = []
    for index, timestamp in enumerate(timestamps):
        values = [fields[name][index] for name in ("open", "high", "low", "close")]
        if any(value is None for value in values):
            raise ValueError(f"OHLC value is NA at CSV row {index + 2}")
        open_, high, low, close = values
        assert open_ is not None and high is not None and low is not None and close is not None
        volume = volumes[index]
        bars.append(Bar(timestamp, open_, high, low, close, volume or 0.0))
    return tuple(bars)


def _validate_timestamp_order(timestamps: Sequence[datetime]) -> None:
    for previous, current in zip(timestamps, timestamps[1:]):
        try:
            ordered = current > previous
        except TypeError as error:
            raise ValueError("CSV mixes timezone-aware and timezone-naive timestamps") from error
        if not ordered:
            raise ValueError("TradingView CSV rows must be strictly chronological")


def _bucket_groups(
    timestamps: Sequence[datetime], timeframe: str
) -> tuple[tuple[object, int], ...]:
    groups: list[tuple[object, int]] = []
    previous_key: object | None = None
    for index, timestamp in enumerate(timestamps):
        key = timeframe_bucket(timestamp, timeframe)
        if key != previous_key:
            groups.append((key, index))
            previous_key = key
        else:
            groups[-1] = (key, index)
    return tuple(groups)


def _na_transitions(
    timestamps: Sequence[datetime], values: Sequence[float | None]
) -> tuple[NAMarkerTransition, ...]:
    output: list[NAMarkerTransition] = []
    previous: bool | None = None
    for timestamp, value in zip(timestamps, values):
        current = value is None
        if previous is not None and current != previous:
            output.append(NAMarkerTransition(timestamp.isoformat(), current))
        previous = current
    return tuple(output)


def _format_transitions(values: Sequence[NAMarkerTransition]) -> str:
    if not values:
        return "[]"
    return "[" + ", ".join(
        f"{item.timestamp}:{'NA' if item.became_na else 'value'}" for item in values
    ) + "]"


def _parse_overrides(values: Iterable[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"invalid column override '{value}'; expected LOGICAL=HEADER")
        logical, header = value.split("=", 1)
        if not logical or not header:
            raise ValueError(f"invalid column override '{value}'; expected LOGICAL=HEADER")
        result[logical] = header
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="TradingView Download chart data CSV")
    parser.add_argument("--indicator", choices=("bx", "fvb"), required=True)
    parser.add_argument(
        "--chart-timeframe",
        help="chart timeframe, required for FVB and chart-aligned BX",
    )
    parser.add_argument("--calculation-timeframe", required=True, help="for example 1W or 1M")
    parser.add_argument(
        "--include-final-bucket",
        action="store_true",
        help="compare the final CSV bucket only when it is known to be complete",
    )
    parser.add_argument(
        "--realtime-last-bar",
        action="store_true",
        help="compare the developing value on the final realtime chart bar",
    )
    parser.add_argument(
        "--column",
        action="append",
        default=[],
        metavar="LOGICAL=HEADER",
        help="override auto-discovery; repeat for multiple columns",
    )
    parser.add_argument("--absolute-tolerance", type=float, default=ABSOLUTE_TOLERANCE)
    parser.add_argument("--relative-tolerance", type=float, default=RELATIVE_TOLERANCE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--max-mismatch-rows", type=int, default=20)
    parser.add_argument("--basis-source", default="ohlc4")
    parser.add_argument("--smoothing", default="sma")
    parser.add_argument("--length", type=int, default=33)
    parser.add_argument("--vwap-anchor", default="1D")
    parser.add_argument("--threshold-width", type=float, default=1.0)
    parser.add_argument("--deviation-width", type=float, default=1.0)
    parser.add_argument("--trend-mode", choices=("cross", "direction"), default="cross")
    parser.add_argument("--up-source", default="low")
    parser.add_argument("--down-source", default="high")
    parser.add_argument("--short-l1", type=int, default=5)
    parser.add_argument("--short-l2", type=int, default=20)
    parser.add_argument("--short-l3", type=int, default=5)
    parser.add_argument("--long-l1", type=int, default=20)
    parser.add_argument("--long-l2", type=int, default=5)
    parser.add_argument("--t3-length", type=int, default=5)
    parser.add_argument("--t3-factor", type=float, default=0.7)
    args = parser.parse_args()

    overrides = _parse_overrides(args.column)
    fvb_config = FairValueBandsConfig(
        basis_source=args.basis_source,
        smoothing_type=args.smoothing,
        length=args.length,
        vwap_anchor_timeframe=args.vwap_anchor,
        threshold_boost=args.threshold_width,
        deviation_boost=args.deviation_width,
        trend_mode=args.trend_mode,
        threshold_up_source=args.up_source,
        threshold_down_source=args.down_source,
        calculation_timeframe=args.calculation_timeframe,
    )
    bx_parameters = {
        "short_l1": args.short_l1,
        "short_l2": args.short_l2,
        "short_l3": args.short_l3,
        "long_l1": args.long_l1,
        "long_l2": args.long_l2,
        "t3_length": args.t3_length,
        "t3_factor": args.t3_factor,
    }
    report = validate_export(
        read_tradingview_csv(args.csv),
        indicator=args.indicator,
        chart_timeframe=args.chart_timeframe,
        calculation_timeframe=args.calculation_timeframe,
        include_final_bucket=args.include_final_bucket,
        realtime_last_bar=args.realtime_last_bar,
        overrides=overrides,
        fvb_config=fvb_config,
        bx_parameters=bx_parameters,
        absolute_tolerance=args.absolute_tolerance,
        relative_tolerance=args.relative_tolerance,
    )
    if args.json:
        payload = asdict(report)
        payload["passed"] = report.passed
        print(json.dumps(payload, indent=2))
    else:
        print(report_as_text(report, args.max_mismatch_rows))
    raise SystemExit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
