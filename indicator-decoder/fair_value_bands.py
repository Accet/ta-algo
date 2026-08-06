"""Clean-room implementation of the public quantifytools Fair Value Bands.

The algorithm follows the public Pine v5 indicator published at:
https://www.tradingview.com/script/eos9U1qM-Fair-value-bands-Flowly-Indicators/

The public source is licensed CC BY-NC-SA 4.0. This implementation is intended
for research and validation under the same attribution/non-commercial/share-
alike terms; it does not contain or recover code from a protected script.

Missing Pine values (``na``) are represented by ``None``. Feed the engine bars
from the beginning of the desired TradingView history because all four median
arrays are persistent.

``calculate_mtf`` preserves the public aggregate-first interpretation: OHLCV is
aggregated and the complete public algorithm executes once per aggregate bar.
``calculate_tht_simplified`` implements the separately observed protected
"Simplified" profile. That profile resolves a confirmed calculation-timeframe
OHLCV/basis tuple and projects it across chart bars, while threshold arrays and
the fixed 5/5 pivots execute once per chart bar. These are intentionally
different state machines.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from math import isnan, sqrt
from typing import Callable, Hashable, Iterable, Sequence


OptionalFloat = float | None


@dataclass(frozen=True, slots=True)
class Bar:
    """One calculation-timeframe OHLCV bar."""

    timestamp: Hashable
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True, slots=True)
class FairValueBandsConfig:
    """Visible inputs that affect the public Fair Value Bands lineage."""

    basis_source: str = "ohlc4"
    smoothing_type: str = "sma"
    length: int = 33
    vwap_anchor_timeframe: str = "1D"
    threshold_boost: float = 1.0
    deviation_boost: float = 1.0
    trend_mode: str = "cross"
    threshold_up_source: str = "low"
    threshold_down_source: str = "high"
    pivot_left: int = 5
    pivot_right: int = 5
    calculation_timeframe: str | None = None

    def __post_init__(self) -> None:
        if self.length < 1:
            raise ValueError("length must be at least 1")
        if self.threshold_boost < 0:
            raise ValueError("threshold_boost must be non-negative")
        if self.deviation_boost < 0:
            raise ValueError("deviation_boost must be non-negative")
        if self.pivot_left < 1 or self.pivot_right < 1:
            raise ValueError("pivot lengths must be at least 1")
        if self.trend_mode.lower() not in {"cross", "direction"}:
            raise ValueError("trend_mode must be 'cross' or 'direction'")
        if self.smoothing_type.lower() not in _SMOOTHING_TYPES:
            raise ValueError(f"unsupported smoothing type: {self.smoothing_type}")
        _validate_source(self.basis_source)
        _validate_source(self.threshold_up_source)
        _validate_source(self.threshold_down_source)
        _parse_timeframe(self.vwap_anchor_timeframe)
        if self.calculation_timeframe is not None:
            _parse_timeframe(self.calculation_timeframe)


@dataclass(frozen=True, slots=True)
class FairValueBandsPoint:
    """Indicator values emitted after processing one calculation bar."""

    timestamp: Hashable
    ohlc4: float
    basis: OptionalFloat
    median_up_deviation: OptionalFloat
    median_down_deviation: OptionalFloat
    upper_threshold: OptionalFloat
    lower_threshold: OptionalFloat
    upper_threshold_boosted: OptionalFloat
    lower_threshold_boosted: OptionalFloat
    direction: int
    ohlc_spread: OptionalFloat
    confirmed_pivot_high: OptionalFloat
    confirmed_pivot_low: OptionalFloat
    median_pivot_high: OptionalFloat
    median_pivot_low: OptionalFloat
    upper_1: OptionalFloat
    upper_2: OptionalFloat
    upper_3: OptionalFloat
    lower_1: OptionalFloat
    lower_2: OptionalFloat
    lower_3: OptionalFloat


@dataclass(frozen=True, slots=True)
class FairValueBandsState:
    """Immutable diagnostic snapshot of the persistent Pine ``var`` state."""

    bars_seen: int
    direction: int
    deviation_up: tuple[OptionalFloat, ...]
    deviation_down: tuple[OptionalFloat, ...]
    pivot_highs: tuple[OptionalFloat, ...]
    pivot_lows: tuple[OptionalFloat, ...]


@dataclass(frozen=True, slots=True)
class THTSimplifiedResult:
    """Chart-aligned output and diagnostics for the protected profile.

    ``points`` and ``projected_calculation_indexes`` align one-to-one with the
    supplied chart bars. A point/index is ``None`` only when no prior confirmed
    calculation bar exists. When the effective timeframe equals the chart
    timeframe, the current chart bar is used and every index is populated.
    """

    effective_timeframe: str
    calculation_bars: tuple[Bar, ...]
    projected_calculation_indexes: tuple[int | None, ...]
    projected_bars: tuple[Bar | None, ...]
    projected_basis: tuple[OptionalFloat, ...]
    points: tuple[FairValueBandsPoint | None, ...]


_PIVOT_LEFT = 5
_PIVOT_RIGHT = 5
_DEVIATION_HISTORY_LIMIT = 1000
_PIVOT_HISTORY_LIMIT = 2000
_SOURCES = {"ohlc4", "open", "high", "low", "close", "hl2", "hlc3", "hlcc4"}
_SMOOTHING_TYPES = {"sma", "ema", "hma", "rma", "wma", "vwma", "median", "vwap"}


def ohlc4(bar: Bar) -> float:
    return (bar.open + bar.high + bar.low + bar.close) / 4.0


def sma(values: Sequence[OptionalFloat], length: int) -> OptionalFloat:
    """Pine-like SMA: warm up on ``length`` non-``na`` observations."""

    _validate_length(length)
    valid: list[float] = []
    for value in reversed(values):
        if not _is_na(value):
            valid.append(float(value))
            if len(valid) == length:
                return sum(valid) / length
    return None


def ema(values: Sequence[OptionalFloat], length: int) -> OptionalFloat:
    """Pine-like EMA, seeded from the first non-``na`` observation."""

    _validate_length(length)
    alpha = 2.0 / (length + 1.0)
    result: OptionalFloat = None
    for value in values:
        if _is_na(value):
            continue
        numeric = float(value)
        result = (
            numeric
            if result is None
            else alpha * numeric + (1.0 - alpha) * result
        )
    return result


def rma(values: Sequence[OptionalFloat], length: int) -> OptionalFloat:
    """Wilder's moving average, seeded by an SMA after full warmup."""

    _validate_length(length)
    valid = [float(value) for value in values if not _is_na(value)]
    if len(valid) < length:
        return None
    result = sum(valid[:length]) / length
    for value in valid[length:]:
        result = (value + (length - 1.0) * result) / length
    return result


def wma(values: Sequence[OptionalFloat], length: int) -> OptionalFloat:
    """Linearly weighted average of the latest ``length`` non-``na`` values."""

    _validate_length(length)
    valid = _last_valid(values, length)
    if valid is None:
        return None
    denominator = length * (length + 1) / 2.0
    return sum(weight * value for weight, value in enumerate(valid, 1)) / denominator


def rolling_median(values: Sequence[OptionalFloat], length: int) -> OptionalFloat:
    """Pine ``ta.median`` over the latest ``length`` non-``na`` values."""

    _validate_length(length)
    valid = _last_valid(values, length)
    return None if valid is None else pine_array_median(valid)


def vwma(
    values: Sequence[OptionalFloat], volumes: Sequence[OptionalFloat], length: int
) -> OptionalFloat:
    """Pine-like rolling volume-weighted moving average."""

    _validate_length(length)
    if len(values) != len(volumes):
        raise ValueError("values and volumes must have equal lengths")
    pairs: list[tuple[float, float]] = []
    for value, volume in zip(reversed(values), reversed(volumes)):
        if _is_na(value) or _is_na(volume):
            continue
        pairs.append((float(value), float(volume)))
        if len(pairs) == length:
            break
    if len(pairs) < length:
        return None
    total_volume = sum(volume for _, volume in pairs)
    if total_volume == 0.0:
        return None
    return sum(value * volume for value, volume in pairs) / total_volume


def hma(values: Sequence[OptionalFloat], length: int) -> OptionalFloat:
    """Hull moving average using Pine's WMA composition."""

    _validate_length(length)
    half_length = max(1, length // 2)
    root_length = max(1, int(sqrt(length)))
    differences: list[OptionalFloat] = []
    for end in range(1, len(values) + 1):
        prefix = values[:end]
        half = wma(prefix, half_length)
        full = wma(prefix, length)
        differences.append(
            None if half is None or full is None else 2.0 * half - full
        )
    return wma(differences, root_length)


def smooth(
    values: Sequence[OptionalFloat],
    length: int,
    smoothing_type: str,
    *,
    volumes: Sequence[OptionalFloat] | None = None,
) -> OptionalFloat:
    """Apply one of the public non-anchored smoothing choices."""

    kind = smoothing_type.lower()
    if kind == "sma":
        return sma(values, length)
    if kind == "ema":
        return ema(values, length)
    if kind == "hma":
        return hma(values, length)
    if kind == "rma":
        return rma(values, length)
    if kind == "wma":
        return wma(values, length)
    if kind == "median":
        return rolling_median(values, length)
    if kind == "vwma":
        if volumes is None:
            raise ValueError("volumes are required for VWMA")
        return vwma(values, volumes, length)
    if kind == "vwap":
        raise ValueError("anchored VWAP requires timestamped bars")
    raise ValueError(f"unsupported smoothing type: {smoothing_type}")


def pine_array_median(values: Sequence[OptionalFloat]) -> OptionalFloat:
    """Median of non-``na`` elements, matching Pine array aggregation."""

    valid = sorted(float(value) for value in values if not _is_na(value))
    size = len(valid)
    if size == 0:
        return None
    middle = size // 2
    if size % 2:
        return valid[middle]
    return (valid[middle - 1] + valid[middle]) / 2.0


def confirmed_pivot_high(
    values: Sequence[OptionalFloat], left: int = _PIVOT_LEFT, right: int = _PIVOT_RIGHT
) -> OptionalFloat:
    """Return a pivot when the latest bar confirms it ``right`` bars later.

    Pine resolves equal extrema to the most recent occurrence: equality is
    allowed on the older/left side, but a newer/right-side equality rejects the
    candidate.
    """

    return _confirmed_pivot(values, left, right, high=True)


def confirmed_pivot_low(
    values: Sequence[OptionalFloat], left: int = _PIVOT_LEFT, right: int = _PIVOT_RIGHT
) -> OptionalFloat:
    """Return a confirmed pivot low, using Pine's equal-extrema behavior."""

    return _confirmed_pivot(values, left, right, high=False)


class FairValueBands:
    """Streaming Fair Value Bands engine with persistent Pine history."""

    def __init__(self, config: FairValueBandsConfig | None = None) -> None:
        self.config = config or FairValueBandsConfig()
        self._source_history: list[float] = []
        self._volume_history: list[float] = []
        self._basis_history: list[OptionalFloat] = []
        self._spread_history: list[OptionalFloat] = []
        self._deviation_up: list[OptionalFloat] = []
        self._deviation_down: list[OptionalFloat] = []
        self._pivot_highs: list[OptionalFloat] = []
        self._pivot_lows: list[OptionalFloat] = []
        self._vwap_initialized = False
        self._vwap_anchor_key: Hashable | None = None
        self._vwap_volume = 0.0
        self._vwap_value_volume = 0.0
        self._direction = 0

    @property
    def state(self) -> FairValueBandsState:
        return FairValueBandsState(
            bars_seen=len(self._basis_history),
            direction=self._direction,
            deviation_up=tuple(self._deviation_up),
            deviation_down=tuple(self._deviation_down),
            pivot_highs=tuple(self._pivot_highs),
            pivot_lows=tuple(self._pivot_lows),
        )

    def update(self, bar: Bar) -> FairValueBandsPoint:
        """Process exactly one calculation-timeframe bar."""

        source = _price_source(bar, self.config.basis_source)
        self._source_history.append(source)
        self._volume_history.append(bar.volume)
        basis = self._calculate_basis(bar, source)
        return self._update_resolved(bar, basis)

    def _update_resolved(
        self, bar: Bar, basis: OptionalFloat
    ) -> FairValueBandsPoint:
        """Update chart-context state from an externally resolved basis/bar."""

        ohlc_value = ohlc4(bar)
        self._basis_history.append(basis)

        low_spread = _ratio(bar.low, basis)
        high_spread = _ratio(bar.high, basis)
        straddles_basis = (
            basis is not None and bar.low < basis and bar.high > basis
        )
        deviation_down = low_spread if straddles_basis else None
        deviation_up = high_spread if straddles_basis else None

        # The public Pine checks the old size, removes only when it is already
        # above the nominal limit, and then pushes. The steady sizes are 1001.
        _remove_oldest_if_over(self._deviation_up, _DEVIATION_HISTORY_LIMIT)
        _remove_oldest_if_over(self._deviation_down, _DEVIATION_HISTORY_LIMIT)
        self._deviation_up.append(deviation_up)
        self._deviation_down.append(deviation_down)

        median_up = pine_array_median(self._deviation_up)
        median_down = pine_array_median(self._deviation_down)
        upper_threshold = _product(basis, median_up)
        lower_threshold = _product(basis, median_down)
        upper_boosted = _boosted_upper(
            basis, upper_threshold, self.config.threshold_boost
        )
        lower_boosted = _boosted_lower(
            basis, lower_threshold, self.config.threshold_boost
        )

        self._update_direction(bar, basis, upper_boosted, lower_boosted)

        spread = _ratio(ohlc_value, basis)
        self._spread_history.append(spread)
        pivot_high = confirmed_pivot_high(
            self._spread_history, self.config.pivot_left, self.config.pivot_right
        )
        pivot_low = confirmed_pivot_low(
            self._spread_history, self.config.pivot_left, self.config.pivot_right
        )

        # As in Pine, cap checks occur on every bar before the conditional push.
        # A qualifying bar can therefore leave a transient/stable size of 2001.
        _remove_oldest_if_over(self._pivot_highs, _PIVOT_HISTORY_LIMIT)
        _remove_oldest_if_over(self._pivot_lows, _PIVOT_HISTORY_LIMIT)
        if upper_threshold is not None and bar.low > upper_threshold:
            self._pivot_highs.append(pivot_high)
        elif lower_threshold is not None and bar.high < lower_threshold:
            self._pivot_lows.append(pivot_low)

        median_pivot_high = pine_array_median(self._pivot_highs)
        median_pivot_low = pine_array_median(self._pivot_lows)
        upper_step = _upper_step(
            basis, median_pivot_high, self.config.deviation_boost
        )
        lower_step = _lower_step(
            basis, median_pivot_low, self.config.deviation_boost
        )

        return FairValueBandsPoint(
            timestamp=bar.timestamp,
            ohlc4=ohlc_value,
            basis=basis,
            median_up_deviation=median_up,
            median_down_deviation=median_down,
            upper_threshold=upper_threshold,
            lower_threshold=lower_threshold,
            upper_threshold_boosted=upper_boosted,
            lower_threshold_boosted=lower_boosted,
            direction=self._direction,
            ohlc_spread=spread,
            confirmed_pivot_high=pivot_high,
            confirmed_pivot_low=pivot_low,
            median_pivot_high=median_pivot_high,
            median_pivot_low=median_pivot_low,
            upper_1=_level(basis, upper_step, 1.0, up=True),
            upper_2=_level(basis, upper_step, 2.0, up=True),
            upper_3=_level(basis, upper_step, 3.0, up=True),
            lower_1=_level(basis, lower_step, 1.0, up=False),
            lower_2=_level(basis, lower_step, 2.0, up=False),
            lower_3=_level(basis, lower_step, 3.0, up=False),
        )

    def run(self, bars: Iterable[Bar]) -> list[FairValueBandsPoint]:
        return [self.update(bar) for bar in bars]

    def _calculate_basis(self, bar: Bar, source: float) -> OptionalFloat:
        if self.config.smoothing_type.lower() != "vwap":
            return smooth(
                self._source_history,
                self.config.length,
                self.config.smoothing_type,
                volumes=self._volume_history,
            )

        anchor_key = timeframe_bucket(
            bar.timestamp, self.config.vwap_anchor_timeframe
        )
        if not self._vwap_initialized or anchor_key != self._vwap_anchor_key:
            self._vwap_initialized = True
            self._vwap_anchor_key = anchor_key
            self._vwap_volume = 0.0
            self._vwap_value_volume = 0.0
        self._vwap_volume += bar.volume
        self._vwap_value_volume += source * bar.volume
        if self._vwap_volume == 0.0:
            return None
        return self._vwap_value_volume / self._vwap_volume

    def _update_direction(
        self,
        bar: Bar,
        basis: OptionalFloat,
        upper_boosted: OptionalFloat,
        lower_boosted: OptionalFloat,
    ) -> None:
        if self.config.trend_mode.lower() == "direction":
            previous_basis = (
                self._basis_history[-2] if len(self._basis_history) > 1 else None
            )
            trend_up = (
                basis is not None
                and previous_basis is not None
                and basis > previous_basis
            )
            trend_down = (
                basis is not None
                and previous_basis is not None
                and basis < previous_basis
            )
        else:
            up_source = _price_source(bar, self.config.threshold_up_source)
            down_source = _price_source(bar, self.config.threshold_down_source)
            trend_up = upper_boosted is not None and up_source > upper_boosted
            trend_down = lower_boosted is not None and down_source < lower_boosted

        # This ordering is intentional: the public Pine gives the down rule
        # priority and otherwise retains the prior state when neither is true.
        if trend_down:
            self._direction = -1
        elif trend_up:
            self._direction = 1


def calculate_fair_value_bands(
    bars: Iterable[Bar], config: FairValueBandsConfig | None = None
) -> list[FairValueBandsPoint]:
    """Run a fresh engine across already-aggregated calculation bars."""

    return FairValueBands(config).run(bars)


def aggregate_bars(
    bars: Iterable[Bar], bucket: Callable[[Bar], Hashable]
) -> list[Bar]:
    """Aggregate consecutive lower-timeframe bars before indicator execution.

    ``bucket`` defines the calculation period, for example
    ``lambda bar: (bar.timestamp.year, bar.timestamp.isocalendar().week)``.
    The last bucket is included; callers that require confirmed-only behavior
    must omit an incomplete final source period before calling this function.
    """

    result: list[Bar] = []
    current_key: Hashable | None = None
    current: Bar | None = None
    seen: set[Hashable] = set()

    for bar in bars:
        key = bucket(bar)
        if current is None:
            current_key = key
            current = Bar(key, bar.open, bar.high, bar.low, bar.close, bar.volume)
            seen.add(key)
        elif key == current_key:
            current = Bar(
                current.timestamp,
                current.open,
                max(current.high, bar.high),
                min(current.low, bar.low),
                bar.close,
                current.volume + bar.volume,
            )
        else:
            if key in seen:
                raise ValueError("bucket keys must be consecutive and chronological")
            result.append(current)
            current_key = key
            current = Bar(key, bar.open, bar.high, bar.low, bar.close, bar.volume)
            seen.add(key)

    if current is not None:
        result.append(current)
    return result


def timeframe_bucket(timestamp: Hashable, timeframe: str) -> Hashable:
    """Return a calendar bucket start for a TradingView-style timeframe.

    Plain integers denote minutes (``"60"``), while ``S``, ``H``, ``D``,
    ``W`` and ``M`` suffixes denote seconds, hours, days, weeks and months.
    Date or datetime timestamps are required.
    """

    amount, unit = _parse_timeframe(timeframe)
    if not isinstance(timestamp, date):
        raise TypeError("timeframe aggregation requires date or datetime timestamps")

    timestamp_date = (
        timestamp.date() if isinstance(timestamp, datetime) else timestamp
    )
    if unit == "M":
        month_index = timestamp_date.year * 12 + timestamp_date.month - 1
        bucket_index = month_index - month_index % amount
        return date(bucket_index // 12, bucket_index % 12 + 1, 1)
    if unit == "W":
        monday = timestamp_date - timedelta(days=timestamp_date.weekday())
        epoch_monday = date(1970, 1, 5)
        weeks = (monday - epoch_monday).days // 7
        return epoch_monday + timedelta(weeks=weeks - weeks % amount)
    if unit == "D":
        ordinal = timestamp_date.toordinal()
        return date.fromordinal(ordinal - (ordinal - 1) % amount)

    if not isinstance(timestamp, datetime):
        raise TypeError("intraday aggregation requires datetime timestamps")
    day_start = timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
    if unit == "H":
        seconds = amount * 3600
    elif unit == "S":
        seconds = amount
    else:
        seconds = amount * 60
    elapsed = int((timestamp - day_start).total_seconds())
    return day_start + timedelta(seconds=elapsed - elapsed % seconds)


def aggregate_timeframe_bars(bars: Iterable[Bar], timeframe: str) -> list[Bar]:
    """Aggregate lower-timeframe bars using a calendar timeframe string."""

    return aggregate_bars(
        bars, lambda bar: timeframe_bucket(bar.timestamp, timeframe)
    )


def calculate_mtf(
    source_bars: Iterable[Bar],
    bucket: Callable[[Bar], Hashable] | None = None,
    config: FairValueBandsConfig | None = None,
) -> list[FairValueBandsPoint]:
    """Aggregate source bars, then execute all state on calculation bars.

    Existing callers can pass a custom ``bucket``. When it is omitted, the
    config's ``calculation_timeframe`` supplies a TradingView-style timeframe.
    """

    resolved_config = config or FairValueBandsConfig()
    if bucket is not None:
        aggregated = aggregate_bars(source_bars, bucket)
    else:
        if resolved_config.calculation_timeframe is None:
            raise ValueError(
                "calculation_timeframe is required when no bucket is supplied"
            )
        aggregated = aggregate_timeframe_bars(
            source_bars, resolved_config.calculation_timeframe
        )
    return calculate_fair_value_bands(aggregated, resolved_config)


def calculate_tht_simplified(
    chart_bars: Sequence[Bar],
    chart_timeframe: str,
    config: FairValueBandsConfig | None = None,
    *,
    calculation_bars: Sequence[Bar] | None = None,
    realtime_last_bar: bool = False,
) -> THTSimplifiedResult:
    """Run the observed two-context THT Simplified profile.

    The effective timeframe is the larger of the configured calculation
    timeframe and the chart timeframe. When it is higher than the chart, each
    chart bar receives the *previous confirmed* effective-timeframe OHLCV and
    basis, equivalent to Pine's non-repainting ``expression[1]`` with
    ``barmerge.lookahead_on`` and ``barmerge.gaps_off``. Threshold arrays and
    exact 5/5 pivots then update once per chart bar from that repeated tuple.

    ``calculation_bars`` can supply native TradingView bars, including history
    before the first chart bar. If omitted, they are calendar-aggregated from
    ``chart_bars``. When the configured timeframe is not higher than the chart
    timeframe, the chart bars are the calculation bars and the current bar is
    used, matching the profile's lower-timeframe fallback.

    ``realtime_last_bar`` reproduces the live intraday observation where
    ordinary higher-timeframe security behavior exposes the developing current
    tuple on the final realtime chart bar. Historical chart bars still use the
    previous confirmed tuple, so the option changes exactly one output point
    and does not retroactively repaint array state.
    """

    resolved_config = config or FairValueBandsConfig()
    if resolved_config.calculation_timeframe is None:
        raise ValueError("calculation_timeframe is required for THT Simplified")
    _parse_timeframe(chart_timeframe)
    chart = tuple(chart_bars)
    _validate_bar_order(chart, "chart_bars")

    calculation_timeframe = resolved_config.calculation_timeframe
    uses_higher_timeframe = _timeframe_seconds(calculation_timeframe) > _timeframe_seconds(
        chart_timeframe
    )
    if realtime_last_bar and (
        not uses_higher_timeframe or _timeframe_seconds(chart_timeframe) >= 86400.0
    ):
        raise ValueError(
            "realtime_last_bar requires an intraday chart below the calculation timeframe"
        )
    effective_timeframe = calculation_timeframe if uses_higher_timeframe else chart_timeframe

    if uses_higher_timeframe:
        calculation = (
            tuple(calculation_bars)
            if calculation_bars is not None
            else tuple(aggregate_timeframe_bars(chart, effective_timeframe))
        )
    else:
        calculation = chart
    _validate_bar_order(calculation, "calculation_bars")

    # Pivot widths are not inputs in the observed protected profile. They stay
    # at the public lineage's exact 5/5 even though repeated HTF values make the
    # resulting targets depend on the chart timeframe.
    profile_config = replace(
        resolved_config,
        pivot_left=_PIVOT_LEFT,
        pivot_right=_PIVOT_RIGHT,
        calculation_timeframe=None,
    )
    calculation_points = calculate_fair_value_bands(calculation, profile_config)
    calculation_basis = tuple(point.basis for point in calculation_points)

    if uses_higher_timeframe:
        indexes_by_bucket: dict[Hashable, int] = {}
        for index, bar in enumerate(calculation):
            key = timeframe_bucket(bar.timestamp, effective_timeframe)
            if key in indexes_by_bucket:
                raise ValueError("calculation_bars must contain one bar per timeframe bucket")
            indexes_by_bucket[key] = index
        projected_indexes_list = [
            _previous_calculation_index(
                indexes_by_bucket.get(timeframe_bucket(bar.timestamp, effective_timeframe))
            )
            for bar in chart
        ]
        if realtime_last_bar and chart:
            projected_indexes_list[-1] = indexes_by_bucket.get(
                timeframe_bucket(chart[-1].timestamp, effective_timeframe)
            )
        projected_indexes = tuple(projected_indexes_list)
    else:
        projected_indexes = tuple(range(len(chart)))

    engine = FairValueBands(profile_config)
    projected_bars: list[Bar | None] = []
    projected_basis: list[OptionalFloat] = []
    points: list[FairValueBandsPoint | None] = []
    for chart_bar, calculation_index in zip(chart, projected_indexes):
        if calculation_index is None:
            projected_bars.append(None)
            projected_basis.append(None)
            points.append(None)
            continue
        calculation_bar = calculation[calculation_index]
        projected_bar = Bar(
            timestamp=chart_bar.timestamp,
            open=calculation_bar.open,
            high=calculation_bar.high,
            low=calculation_bar.low,
            close=calculation_bar.close,
            volume=calculation_bar.volume,
        )
        basis = calculation_basis[calculation_index]
        projected_bars.append(projected_bar)
        projected_basis.append(basis)
        points.append(engine._update_resolved(projected_bar, basis))

    return THTSimplifiedResult(
        effective_timeframe=effective_timeframe,
        calculation_bars=calculation,
        projected_calculation_indexes=projected_indexes,
        projected_bars=tuple(projected_bars),
        projected_basis=tuple(projected_basis),
        points=tuple(points),
    )


def _previous_calculation_index(index: int | None) -> int | None:
    if index is None or index == 0:
        return None
    return index - 1


def _timeframe_seconds(timeframe: str) -> float:
    amount, unit = _parse_timeframe(timeframe)
    seconds_per_unit = {
        "S": 1.0,
        "MIN": 60.0,
        "H": 3600.0,
        "D": 86400.0,
        "W": 604800.0,
        # TradingView uses an average Gregorian month for timeframe ordering.
        "M": 2629746.0,
    }
    return amount * seconds_per_unit[unit]


def _validate_bar_order(bars: Sequence[Bar], name: str) -> None:
    previous: date | datetime | None = None
    for bar in bars:
        timestamp = bar.timestamp
        if not isinstance(timestamp, (date, datetime)):
            raise TypeError(f"{name} timestamps must be date or datetime values")
        if previous is not None and timestamp <= previous:
            raise ValueError(f"{name} must be strictly chronological")
        previous = timestamp


def _confirmed_pivot(
    values: Sequence[OptionalFloat], left: int, right: int, *, high: bool
) -> OptionalFloat:
    if left < 0 or right < 0:
        raise ValueError("pivot widths must be non-negative")
    width = left + right + 1
    if len(values) < width:
        return None
    window = values[-width:]
    candidate = window[left]
    if _is_na(candidate) or any(_is_na(value) for value in window):
        return None
    candidate_value = float(candidate)
    older = (float(value) for value in window[:left])
    newer = (float(value) for value in window[left + 1 :])
    if high:
        matches = all(candidate_value >= value for value in older) and all(
            candidate_value > value for value in newer
        )
    else:
        matches = all(candidate_value <= value for value in older) and all(
            candidate_value < value for value in newer
        )
    return candidate_value if matches else None


def _parse_timeframe(timeframe: str) -> tuple[int, str]:
    value = timeframe.strip().upper()
    if not value:
        raise ValueError("timeframe cannot be empty")
    if value[-1].isalpha():
        unit = value[-1]
        amount_text = value[:-1]
        amount = 1 if not amount_text else _positive_int(amount_text, timeframe)
        if unit not in {"S", "H", "D", "W", "M"}:
            raise ValueError(f"unsupported timeframe: {timeframe}")
        return amount, unit
    return _positive_int(value, timeframe), "MIN"


def _positive_int(value: str, timeframe: str) -> int:
    try:
        result = int(value)
    except ValueError as error:
        raise ValueError(f"unsupported timeframe: {timeframe}") from error
    if result < 1:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    return result


def _validate_length(length: int) -> None:
    if length < 1:
        raise ValueError("length must be at least 1")


def _last_valid(
    values: Sequence[OptionalFloat], length: int
) -> list[float] | None:
    valid: list[float] = []
    for value in reversed(values):
        if _is_na(value):
            continue
        valid.append(float(value))
        if len(valid) == length:
            valid.reverse()
            return valid
    return None


def _validate_source(source: str) -> None:
    if source.lower() not in _SOURCES:
        raise ValueError(f"unsupported price source: {source}")


def _price_source(bar: Bar, source: str) -> float:
    key = source.lower()
    if key == "open":
        return bar.open
    if key == "high":
        return bar.high
    if key == "low":
        return bar.low
    if key == "close":
        return bar.close
    if key == "hl2":
        return (bar.high + bar.low) / 2.0
    if key == "hlc3":
        return (bar.high + bar.low + bar.close) / 3.0
    if key == "hlcc4":
        return (bar.high + bar.low + 2.0 * bar.close) / 4.0
    if key == "ohlc4":
        return ohlc4(bar)
    raise ValueError(f"unsupported price source: {source}")


def _is_na(value: OptionalFloat) -> bool:
    return value is None or isnan(value)


def _ratio(numerator: float, denominator: OptionalFloat) -> OptionalFloat:
    if denominator is None or denominator == 0.0 or _is_na(denominator):
        return None
    return numerator / denominator


def _product(left: OptionalFloat, right: OptionalFloat) -> OptionalFloat:
    if left is None or right is None or _is_na(left) or _is_na(right):
        return None
    return left * right


def _boosted_upper(
    basis: OptionalFloat, band: OptionalFloat, boost: float
) -> OptionalFloat:
    if basis is None or band is None:
        return None
    return basis + (band - basis) * boost


def _boosted_lower(
    basis: OptionalFloat, band: OptionalFloat, boost: float
) -> OptionalFloat:
    if basis is None or band is None:
        return None
    return basis - (basis - band) * boost


def _upper_step(
    basis: OptionalFloat, median_pivot: OptionalFloat, boost: float
) -> OptionalFloat:
    if basis is None or median_pivot is None:
        return None
    return (basis * median_pivot - basis) * boost


def _lower_step(
    basis: OptionalFloat, median_pivot: OptionalFloat, boost: float
) -> OptionalFloat:
    if basis is None or median_pivot is None:
        return None
    return (basis - basis * median_pivot) * boost


def _level(
    basis: OptionalFloat, step: OptionalFloat, multiple: float, *, up: bool
) -> OptionalFloat:
    if basis is None or step is None:
        return None
    return basis + step * multiple if up else basis - step * multiple


def _remove_oldest_if_over(values: list[OptionalFloat], limit: int) -> None:
    if len(values) > limit:
        values.pop(0)
