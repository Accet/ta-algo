"""Clean-room implementation of the public B-Xtrender formula."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite
from typing import Optional, Sequence, Union


Number = Union[int, float]
Sample = Optional[float]
Timestamp = Union[date, datetime]


@dataclass(frozen=True)
class BXResult:
    """B-Xtrender short histogram, long histogram, and T3 overlay."""

    short: list[Sample]
    long: list[Sample]
    t3: list[Sample]


@dataclass(frozen=True)
class ResampledCloses:
    """Higher-timeframe closes and their final source-bar indexes."""

    closes: list[float]
    end_indices: list[int]


@dataclass(frozen=True)
class MTFBXResult:
    """BX values at the requested timeframe and expanded to source bars."""

    buckets: ResampledCloses
    at_timeframe: BXResult
    on_source_bars: BXResult


def _validate_length(length: int) -> None:
    if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
        raise ValueError("length must be a positive integer")


def _as_finite_float(value: Number, name: str) -> float:
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"{name} values must be finite")
    return result


def ema(values: Sequence[Optional[Number]], length: int) -> list[Sample]:
    """Return Pine-style EMA, SMA-seeded after ``length`` valid samples."""

    _validate_length(length)
    alpha = 2.0 / (length + 1.0)
    seed: list[float] = []
    accumulator: Sample = None
    output: list[Sample] = []

    for value in values:
        if value is None:
            output.append(accumulator)
            continue

        sample = _as_finite_float(value, "EMA")
        if accumulator is None:
            seed.append(sample)
            if len(seed) == length:
                accumulator = sum(seed) / length
        else:
            accumulator = alpha * sample + (1.0 - alpha) * accumulator
        output.append(accumulator)

    return output


def rma(values: Sequence[Optional[Number]], length: int) -> list[Sample]:
    """Return Wilder's RMA, SMA-seeded after ``length`` valid samples."""

    _validate_length(length)
    alpha = 1.0 / length
    seed: list[float] = []
    accumulator: Sample = None
    output: list[Sample] = []

    for value in values:
        if value is None:
            output.append(accumulator)
            continue

        sample = _as_finite_float(value, "RMA")
        if accumulator is None:
            seed.append(sample)
            if len(seed) == length:
                accumulator = sum(seed) / length
        else:
            accumulator = alpha * sample + (1.0 - alpha) * accumulator
        output.append(accumulator)

    return output


def wilder_rsi(values: Sequence[Optional[Number]], length: int) -> list[Sample]:
    """Return Pine-compatible RSI using Wilder RMAs of gains and losses."""

    _validate_length(length)
    gains: list[Sample] = []
    losses: list[Sample] = []
    previous: Sample = None

    for value in values:
        if value is None:
            gains.append(None)
            losses.append(None)
            continue

        sample = _as_finite_float(value, "RSI")
        if previous is None:
            gains.append(None)
            losses.append(None)
        else:
            change = sample - previous
            gains.append(max(change, 0.0))
            losses.append(max(-change, 0.0))
        previous = sample

    average_gain = rma(gains, length)
    average_loss = rma(losses, length)
    output: list[Sample] = []

    for gain, loss in zip(average_gain, average_loss):
        if gain is None or loss is None:
            output.append(None)
        elif loss == 0.0:
            output.append(100.0)
        elif gain == 0.0:
            output.append(0.0)
        else:
            output.append(100.0 - 100.0 / (1.0 + gain / loss))

    return output


def t3(values: Sequence[Optional[Number]], length: int = 5, factor: float = 0.7) -> list[Sample]:
    """Return the six-EMA Tillson T3 used by the public BX script."""

    _validate_length(length)
    factor = _as_finite_float(factor, "T3 factor")
    if factor < 0.0 or factor > 1.0:
        raise ValueError("T3 factor must be between 0 and 1")

    e1 = ema(values, length)
    e2 = ema(e1, length)
    e3 = ema(e2, length)
    e4 = ema(e3, length)
    e5 = ema(e4, length)
    e6 = ema(e5, length)

    b2 = factor * factor
    b3 = b2 * factor
    c1 = -b3
    c2 = 3.0 * b2 + 3.0 * b3
    c3 = -6.0 * b2 - 3.0 * factor - 3.0 * b3
    c4 = 1.0 + 3.0 * factor + 3.0 * b2 + b3

    output: list[Sample] = []
    for third, fourth, fifth, sixth in zip(e3, e4, e5, e6):
        if third is None or fourth is None or fifth is None or sixth is None:
            output.append(None)
        else:
            output.append(c1 * sixth + c2 * fifth + c3 * fourth + c4 * third)
    return output


def calculate_bx(
    closes: Sequence[Number],
    short_l1: int = 5,
    short_l2: int = 20,
    short_l3: int = 5,
    long_l1: int = 20,
    long_l2: int = 5,
    t3_length: int = 5,
    t3_factor: float = 0.7,
) -> BXResult:
    """Calculate the public BX formula for one already-selected timeframe."""

    for length in (short_l1, short_l2, short_l3, long_l1, long_l2, t3_length):
        _validate_length(length)
    close_values = [_as_finite_float(value, "close") for value in closes]

    fast = ema(close_values, short_l1)
    slow = ema(close_values, short_l2)
    difference = [
        None
        if fast_value is None or slow_value is None
        else fast_value - slow_value
        for fast_value, slow_value in zip(fast, slow)
    ]
    short_rsi = wilder_rsi(difference, short_l3)
    long_rsi = wilder_rsi(ema(close_values, long_l1), long_l2)
    short = [None if value is None else value - 50.0 for value in short_rsi]
    long = [None if value is None else value - 50.0 for value in long_rsi]

    return BXResult(short=short, long=long, t3=t3(short, t3_length, t3_factor))


def histogram_state(values: Sequence[Optional[Number]]) -> list[Optional[str]]:
    """Classify BX bars as bright/dark green or light/dark red."""

    output: list[Optional[str]] = []
    previous: Sample = None
    for value in values:
        if value is None:
            output.append(None)
            continue
        sample = _as_finite_float(value, "histogram")
        if previous is None:
            output.append(None)
        elif sample > 0.0:
            output.append("bright_green" if sample > previous else "dark_green")
        else:
            output.append("light_red" if sample > previous else "dark_red")
        previous = sample
    return output


def _bucket_key(timestamp: Timestamp, timeframe: str) -> tuple[int, ...]:
    normalized = timeframe.strip().upper()
    if normalized in {"D", "1D", "DAY", "DAILY"}:
        return timestamp.year, timestamp.month, timestamp.day
    if normalized in {"W", "1W", "WEEK", "WEEKLY"}:
        iso_year, iso_week, _ = timestamp.isocalendar()
        return iso_year, iso_week
    if normalized in {"M", "1M", "MONTH", "MONTHLY"}:
        return timestamp.year, timestamp.month
    raise ValueError("timeframe must be daily, weekly, or monthly")


def resample_closes(
    timestamps: Sequence[Timestamp], closes: Sequence[Number], timeframe: str
) -> ResampledCloses:
    """Aggregate ordered source bars to daily, ISO-weekly, or monthly closes."""

    if len(timestamps) != len(closes):
        raise ValueError("timestamps and closes must have the same length")
    if not timestamps:
        return ResampledCloses(closes=[], end_indices=[])

    values = [_as_finite_float(value, "close") for value in closes]
    bucket_closes: list[float] = []
    end_indices: list[int] = []
    previous_timestamp: Optional[Timestamp] = None
    previous_key: Optional[tuple[int, ...]] = None

    for index, (timestamp, close) in enumerate(zip(timestamps, values)):
        if not isinstance(timestamp, (date, datetime)):
            raise TypeError("timestamps must contain date or datetime values")
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            raise ValueError("timestamps must be strictly increasing")

        key = _bucket_key(timestamp, timeframe)
        if key != previous_key:
            bucket_closes.append(close)
            end_indices.append(index)
            previous_key = key
        else:
            bucket_closes[-1] = close
            end_indices[-1] = index
        previous_timestamp = timestamp

    return ResampledCloses(closes=bucket_closes, end_indices=end_indices)


def _expand_confirmed(
    values: Sequence[Sample],
    end_indices: Sequence[int],
    source_length: int,
    last_bucket_complete: bool,
    realtime_last_bar: bool,
) -> list[Sample]:
    output: list[Sample] = [None] * source_length
    previous: Sample = None
    start = 0

    for bucket_index, (value, end) in enumerate(zip(values, end_indices)):
        is_complete = bucket_index < len(end_indices) - 1 or last_bucket_complete
        for source_index in range(start, end):
            output[source_index] = previous
        if is_complete:
            output[end] = value
            previous = value
        elif realtime_last_bar:
            # request.security() with lookahead_off exposes the developing HTF
            # value on the current realtime chart bar. Earlier chart bars in
            # that same open bucket retain the last confirmed value.
            output[end] = value
        else:
            output[end] = previous
        start = end + 1

    return output


def calculate_bx_mtf(
    timestamps: Sequence[Timestamp],
    closes: Sequence[Number],
    timeframe: str = "M",
    *,
    last_bucket_complete: bool = True,
    realtime_last_bar: bool = False,
    **bx_parameters: Union[int, float],
) -> MTFBXResult:
    """Calculate BX on resampled closes with historical lookahead-off expansion.

    A completed higher-timeframe value appears only on its final source bar;
    earlier bars retain the preceding confirmed value, matching ``gaps_off``.
    Set ``last_bucket_complete=False`` for a still-developing final period.
    Also set ``realtime_last_bar=True`` to reproduce TradingView's live
    ``request.security(..., lookahead_off)`` value on the final chart bar.
    Historical chart bars in the open bucket still retain the prior confirmed
    value. The two flags cannot both be true.
    """

    if last_bucket_complete and realtime_last_bar:
        raise ValueError(
            "realtime_last_bar requires last_bucket_complete=False"
        )

    buckets = resample_closes(timestamps, closes, timeframe)
    at_timeframe = calculate_bx(buckets.closes, **bx_parameters)
    source_length = len(closes)
    on_source_bars = BXResult(
        short=_expand_confirmed(
            at_timeframe.short,
            buckets.end_indices,
            source_length,
            last_bucket_complete,
            realtime_last_bar,
        ),
        long=_expand_confirmed(
            at_timeframe.long,
            buckets.end_indices,
            source_length,
            last_bucket_complete,
            realtime_last_bar,
        ),
        t3=_expand_confirmed(
            at_timeframe.t3,
            buckets.end_indices,
            source_length,
            last_bucket_complete,
            realtime_last_bar,
        ),
    )
    return MTFBXResult(
        buckets=buckets,
        at_timeframe=at_timeframe,
        on_source_bars=on_source_bars,
    )
