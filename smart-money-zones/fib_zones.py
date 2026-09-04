"""Non-repainting multi-timeframe Fibonacci support/resistance zones.

The detector consumes chronological OHLCV bars from one selected timeframe. It
does not resample or inspect lower-timeframe bars: callers fetch the exact
timeframe they want to trade. A setup is published only after both anchor
pivots are confirmed, so every ``confirmed_index`` is safe for historical
prefix/backtest use.

Price geometry follows the course chart rather than its reversed spoken 0/1
labels::

    P(r) = target + r * (start - target)

For a bullish leg ``start`` is the swing low and ``target`` the swing high. For
a bearish leg those roles are reversed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Hashable, Literal, Mapping, Protocol, Sequence


Direction = Literal["bullish", "bearish"]
PivotKind = Literal["high", "low"]
Recommendation = Literal["long", "short", "watch", "no-trade"]
TradeOutcome = Literal["not-entered", "open", "stopped", "target-reached"]
ZoneStatus = Literal[
    "active",
    "entry-ready",
    "tight-stop-breached",
    "target-reached",
    "trend-changed",
    "structurally-invalidated",
    "superseded",
]
LevelRole = Literal["support", "resistance"]
LevelLayer = Literal["institutional", "smart-money"]
LevelRelation = Literal["below", "at-price", "above"]
LevelStrength = Literal["low", "medium", "high", "critical"]
TargetSide = Literal["downside", "upside"]
SwingLegStatus = Literal["confirmed", "developing"]
SwingLegHierarchy = Literal["tactical", "primary", "macro"]


DEFAULT_TIMEFRAME_WEIGHTS: Mapping[str, float] = {
    "4H": 1.0,
    "1D": 2.0,
    "1W": 3.0,
    "1M": 4.0,
}
DEFAULT_LAYER_WEIGHTS: Mapping[LevelLayer, float] = {
    "institutional": 1.25,
    "smart-money": 1.0,
}


class OHLCVBar(Protocol):
    timestamp: Hashable
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class FibZoneConfig:
    pivot_left: int = 3
    pivot_right: int = 3
    atr_length: int = 14
    minimum_swing_atr: float = 1.5
    bos_atr_buffer: float = 0.1
    smart_money_start: float = 0.618
    institutional_start: float = 0.786
    institutional_end: float = 0.826
    emergency_stop_percent: float = 0.10

    def __post_init__(self) -> None:
        if self.pivot_left < 1 or self.pivot_right < 1:
            raise ValueError("pivot_left and pivot_right must be positive")
        if self.atr_length < 1:
            raise ValueError("atr_length must be positive")
        if self.minimum_swing_atr < 0 or self.bos_atr_buffer < 0:
            raise ValueError("ATR multipliers cannot be negative")
        levels = (
            self.smart_money_start,
            self.institutional_start,
            self.institutional_end,
        )
        if not 0 < levels[0] < levels[1] < levels[2] < 1:
            raise ValueError("zone levels must increase strictly between 0 and 1")
        if not 0 < self.emergency_stop_percent < 1:
            raise ValueError("emergency_stop_percent must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class Pivot:
    kind: PivotKind
    index: int
    timestamp: Hashable
    price: float
    confirmed_index: int
    confirmed_at: Hashable
    atr: float | None


@dataclass(frozen=True, slots=True)
class BreakOfStructure:
    direction: Direction
    index: int
    timestamp: Hashable
    price: float
    broken_pivot: Pivot
    anchor_pivot: Pivot
    threshold: float
    atr: float


@dataclass(frozen=True, slots=True)
class FibZone:
    id: str
    symbol: str | None
    timeframe: str
    direction: Direction
    start_index: int
    start_at: Hashable
    start_price: float
    target_index: int
    target_at: Hashable
    target_price: float
    bos_index: int
    bos_at: Hashable
    bos_price: float
    confirmed_index: int
    confirmed_at: Hashable
    institutional_zone: tuple[float, float]
    smart_money_zone: tuple[float, float]
    suggested_entry: float
    tight_stop: float
    structural_invalidation: float
    emergency_10pct_stop: float
    target: float
    reward_to_risk: float
    structural_reward_to_risk: float
    recommendation: Recommendation
    trade_outcome: TradeOutcome
    status: ZoneStatus
    reason_codes: tuple[str, ...]
    last_evaluated_index: int
    last_evaluated_at: Hashable
    smart_money_touched_at: Hashable | None
    institutional_touched_at: Hashable | None
    entry_touched_at: Hashable | None
    tight_stop_breached_at: Hashable | None
    target_reached_at: Hashable | None
    trend_changed_at: Hashable | None
    structurally_invalidated_at: Hashable | None
    superseded_at: Hashable | None


@dataclass(frozen=True, slots=True)
class FibSwingLeg:
    id: str
    symbol: str | None
    timeframe: str
    direction: Direction
    status: SwingLegStatus
    hierarchy: SwingLegHierarchy
    component_count: int
    confirmed_index: int | None
    start_index: int
    start_at: Hashable
    start_price: float
    start_confirmed_at: Hashable
    end_index: int
    end_at: Hashable
    end_price: float
    end_confirmed_at: Hashable | None
    distance: float
    distance_percent: float
    distance_atr: float | None
    institutional_zone: tuple[float, float]
    smart_money_zone: tuple[float, float]
    structural_invalidation: float
    continuation_level: float


@dataclass(frozen=True, slots=True)
class DetectionResult:
    symbol: str | None
    timeframe: str
    config: FibZoneConfig
    atr: tuple[float | None, ...]
    pivots: tuple[Pivot, ...]
    breaks_of_structure: tuple[BreakOfStructure, ...]
    swing_legs: tuple[FibSwingLeg, ...]
    structural_legs: tuple[FibSwingLeg, ...]
    zones: tuple[FibZone, ...]
    current_trend: Direction | None

    @property
    def actionable_zones(self) -> tuple[FibZone, ...]:
        return tuple(
            zone
            for zone in self.zones
            if zone.status in {"active", "entry-ready"}
            and zone.superseded_at is None
        )


@dataclass(frozen=True, slots=True)
class MultiTimeframeDecision:
    symbol: str | None
    execution_timeframe: str
    context_timeframes: tuple[str, ...]
    recommendation: Recommendation
    direction: Direction | None
    execution_zone_id: str | None
    tight_stop: float | None
    structural_invalidation: float | None
    emergency_10pct_stop: float | None
    target: float | None
    reward_to_risk: float | None
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LevelSource:
    zone_id: str
    timeframe: str
    direction: Direction
    layer: LevelLayer
    lower: float
    upper: float
    score: float


@dataclass(frozen=True, slots=True)
class SupportResistanceBand:
    role: LevelRole
    lower: float
    upper: float
    relation: LevelRelation
    distance_percent: float
    score: float
    strength: LevelStrength
    timeframes: tuple[str, ...]
    layers: tuple[LevelLayer, ...]
    sources: tuple[LevelSource, ...]


@dataclass(frozen=True, slots=True)
class TargetLevel:
    side: TargetSide
    price: float
    distance_percent: float
    score: float
    strength: LevelStrength
    timeframes: tuple[str, ...]
    zone_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SupportResistanceLadder:
    symbol: str | None
    current_price: float
    supports: tuple[SupportResistanceBand, ...]
    resistances: tuple[SupportResistanceBand, ...]
    downside_targets: tuple[TargetLevel, ...]
    upside_targets: tuple[TargetLevel, ...]


@dataclass(slots=True)
class _PendingLeg:
    bos: BreakOfStructure


@dataclass(slots=True)
class _ZoneRuntime:
    id: str
    symbol: str | None
    timeframe: str
    direction: Direction
    start: Pivot
    target_pivot: Pivot
    bos: BreakOfStructure
    confirmed_index: int
    confirmed_at: Hashable
    institutional_zone: tuple[float, float]
    smart_money_zone: tuple[float, float]
    suggested_entry: float
    tight_stop: float
    emergency_stop: float
    reward_to_risk: float
    structural_reward_to_risk: float
    smart_money_touched_at: Hashable | None = None
    institutional_touched_at: Hashable | None = None
    entry_touched_at: Hashable | None = None
    entry_touched_index: int | None = None
    tight_stop_breached_at: Hashable | None = None
    target_reached_at: Hashable | None = None
    trend_changed_at: Hashable | None = None
    structurally_invalidated_at: Hashable | None = None
    superseded_at: Hashable | None = None
    last_evaluated_index: int = -1
    last_evaluated_at: Hashable | None = None
    recommendation: Recommendation = "no-trade"
    current_reason_codes: tuple[str, ...] = ()


def fib_price(start: float, target: float, ratio: float) -> float:
    """Return the chart price for one Fibonacci retracement ratio."""

    return target + ratio * (start - target)


def wilder_atr(bars: Sequence[OHLCVBar], length: int = 14) -> tuple[float | None, ...]:
    """Calculate TradingView-style true range with Wilder RMA warm-up."""

    if length < 1:
        raise ValueError("length must be positive")
    if not bars:
        return ()

    true_ranges: list[float] = []
    for index, bar in enumerate(bars):
        _validate_bar(bar, index)
        if index == 0:
            true_range = bar.high - bar.low
        else:
            previous_close = bars[index - 1].close
            true_range = max(
                bar.high - bar.low,
                abs(bar.high - previous_close),
                abs(bar.low - previous_close),
            )
        true_ranges.append(true_range)

    values: list[float | None] = [None] * len(bars)
    if len(true_ranges) < length:
        return tuple(values)
    current = sum(true_ranges[:length]) / length
    values[length - 1] = current
    for index in range(length, len(true_ranges)):
        current = (current * (length - 1) + true_ranges[index]) / length
        values[index] = current
    return tuple(values)


def detect_fib_zones(
    bars: Sequence[OHLCVBar],
    *,
    timeframe: str,
    symbol: str | None = None,
    config: FibZoneConfig | None = None,
) -> DetectionResult:
    """Detect confirmed BOS legs and evaluate their Fibonacci zones.

    Bars must be chronological. The returned objects are full-history snapshots;
    rerunning on any historical prefix yields the same pivots, BOS events, and
    already-confirmed setup anchors for that prefix.
    """

    resolved_config = config or FibZoneConfig()
    if not timeframe.strip():
        raise ValueError("timeframe cannot be empty")
    _validate_chronology(bars)
    atr = wilder_atr(bars, resolved_config.atr_length)
    pivots: list[Pivot] = []
    breaks: list[BreakOfStructure] = []
    broken_highs: set[int] = set()
    broken_lows: set[int] = set()
    pending: dict[Direction, _PendingLeg] = {}
    runtimes: list[_ZoneRuntime] = []
    current_trend: Direction | None = None
    trend_anchor: Pivot | None = None

    for current_index, bar in enumerate(bars):
        new_pivots = _confirmed_pivots(
            bars,
            atr,
            current_index,
            resolved_config,
            pivots,
        )
        pivots.extend(new_pivots)

        current_atr = atr[current_index]
        if current_atr is not None:
            bos = _detect_bos(
                bars,
                current_index,
                current_atr,
                pivots,
                broken_highs,
                broken_lows,
                resolved_config,
            )
            if bos is not None and _accept_bos_reversal(
                bos, current_trend, trend_anchor, resolved_config
            ):
                breaks.append(bos)
                current_trend = bos.direction
                trend_anchor = bos.anchor_pivot
                pending[bos.direction] = _PendingLeg(bos=bos)
                opposite: Direction = (
                    "bearish" if bos.direction == "bullish" else "bullish"
                )
                pending.pop(opposite, None)
                for runtime in runtimes:
                    if (
                        runtime.direction == opposite
                        and not _is_terminal(runtime)
                        and runtime.trend_changed_at is None
                    ):
                        crossed_start = (
                            runtime.direction == "bullish"
                            and bar.close < runtime.start.price
                        ) or (
                            runtime.direction == "bearish"
                            and bar.close > runtime.start.price
                        )
                        if crossed_start:
                            runtime.structurally_invalidated_at = bar.timestamp
                        else:
                            runtime.trend_changed_at = bar.timestamp

        for pivot in new_pivots:
            direction: Direction = "bullish" if pivot.kind == "high" else "bearish"
            candidate = pending.get(direction)
            if candidate is None or pivot.index < candidate.bos.index:
                continue
            if not _valid_target(pivot, candidate.bos, resolved_config):
                continue
            runtime = _make_zone(
                symbol,
                timeframe,
                candidate.bos,
                pivot,
                current_index,
                bar.timestamp,
                resolved_config,
                len(runtimes) + 1,
            )
            for previous in runtimes:
                if previous.direction == direction and not _is_terminal(previous):
                    previous.superseded_at = bar.timestamp
            runtimes.append(runtime)
            pending.pop(direction, None)

        for runtime in runtimes:
            if runtime.confirmed_index <= current_index:
                _evaluate_zone(runtime, bar, current_index)

    zones = tuple(_freeze_zone(runtime) for runtime in runtimes)
    swing_legs = _build_swing_legs(
        bars,
        pivots,
        atr,
        symbol,
        timeframe,
        resolved_config,
    )
    structural_legs = _build_structural_legs(
        zones,
        pivots,
        atr,
        symbol,
        timeframe,
        resolved_config,
    )
    structural_legs = (
        *structural_legs,
        *_build_developing_structural_extensions(
            bars,
            swing_legs,
            atr,
            symbol,
            timeframe,
            resolved_config,
        ),
    )
    return DetectionResult(
        symbol=symbol,
        timeframe=timeframe,
        config=resolved_config,
        atr=atr,
        pivots=tuple(pivots),
        breaks_of_structure=tuple(breaks),
        swing_legs=swing_legs,
        structural_legs=structural_legs,
        zones=zones,
        current_trend=current_trend,
    )


def _build_swing_legs(
    bars: Sequence[OHLCVBar],
    pivots: Sequence[Pivot],
    atr: Sequence[float | None],
    symbol: str | None,
    timeframe: str,
    config: FibZoneConfig,
) -> tuple[FibSwingLeg, ...]:
    normalized = _normalize_pivots(pivots)
    legs: list[FibSwingLeg] = []
    for start, end in zip(normalized, normalized[1:]):
        directional = (
            start.kind == "low" and end.price > start.price
        ) or (
            start.kind == "high" and end.price < start.price
        )
        if end.index <= start.index or not directional:
            continue
        legs.append(
            _make_swing_leg(
                symbol=symbol,
                timeframe=timeframe,
                start=start,
                end_index=end.index,
                end_at=end.timestamp,
                end_price=end.price,
                end_confirmed_at=end.confirmed_at,
                end_atr=end.atr,
                status="confirmed",
                hierarchy="tactical",
                component_count=1,
                confirmed_index=end.confirmed_index,
                config=config,
            )
        )

    if normalized:
        start = normalized[-1]
        candidates = tuple(enumerate(bars[start.index + 1 :], start.index + 1))
        if candidates:
            if start.kind == "low":
                end_index, end_bar = max(candidates, key=lambda item: item[1].high)
                end_price = end_bar.high
                directional = end_price > start.price
            else:
                end_index, end_bar = min(candidates, key=lambda item: item[1].low)
                end_price = end_bar.low
                directional = end_price < start.price
            end_atr = atr[end_index]
            minimum_atr = end_atr or start.atr
            enough_excursion = (
                minimum_atr is None
                or abs(end_price - start.price)
                >= config.minimum_swing_atr * minimum_atr
            )
            if directional and enough_excursion:
                legs.append(
                    _make_swing_leg(
                        symbol=symbol,
                        timeframe=timeframe,
                        start=start,
                        end_index=end_index,
                        end_at=end_bar.timestamp,
                        end_price=end_price,
                        end_confirmed_at=None,
                        end_atr=end_atr,
                        status="developing",
                        hierarchy="tactical",
                        component_count=1,
                        confirmed_index=None,
                        config=config,
                    )
                )
    return tuple(legs)


def _build_structural_legs(
    zones: Sequence[FibZone],
    pivots: Sequence[Pivot],
    atr: Sequence[float | None],
    symbol: str | None,
    timeframe: str,
    config: FibZoneConfig,
) -> tuple[FibSwingLeg, ...]:
    """Build BOS-backed primary legs and same-direction regime composites.

    Every accepted BOS setup remains available as a primary leg. Consecutive
    same-direction setups also produce one macro composite that retains the
    run's protected origin and furthest confirmed target. Keeping both layers
    avoids forcing a choice between the latest meaningful impulse and the
    higher-picture move that contains it.
    """

    if not zones:
        return ()

    groups: list[list[FibZone]] = []
    for zone in sorted(zones, key=lambda item: item.confirmed_index):
        if not groups or groups[-1][-1].direction != zone.direction:
            groups.append([zone])
        else:
            groups[-1].append(zone)

    pivot_by_index_and_kind = {
        (pivot.index, pivot.kind): pivot for pivot in pivots
    }
    legs: list[FibSwingLeg] = []
    for group in groups:
        for zone in group:
            start_kind: PivotKind = (
                "low" if zone.direction == "bullish" else "high"
            )
            start_pivot = pivot_by_index_and_kind.get(
                (zone.start_index, start_kind)
            )
            if start_pivot is None:
                continue
            legs.append(
                _make_swing_leg(
                    symbol=symbol,
                    timeframe=timeframe,
                    start=start_pivot,
                    end_index=zone.target_index,
                    end_at=zone.target_at,
                    end_price=zone.target_price,
                    end_confirmed_at=zone.confirmed_at,
                    end_atr=atr[zone.target_index],
                    status="confirmed",
                    hierarchy="primary",
                    component_count=1,
                    confirmed_index=zone.confirmed_index,
                    config=config,
                )
            )

        if len(group) < 2:
            continue
        direction = group[0].direction
        valid_pairs = [
            (start_zone, end_zone)
            for start_zone in group
            for end_zone in group
            if start_zone.start_index < end_zone.target_index
            and (
                end_zone.target_price > start_zone.start_price
                if direction == "bullish"
                else end_zone.target_price < start_zone.start_price
            )
        ]
        if not valid_pairs:
            continue
        start_zone, end_zone = max(
            valid_pairs,
            key=lambda pair: abs(pair[1].target_price - pair[0].start_price),
        )

        start_kind = "low" if direction == "bullish" else "high"
        start_pivot = pivot_by_index_and_kind.get(
            (start_zone.start_index, start_kind)
        )
        if start_pivot is None:
            continue
        end_atr = atr[end_zone.target_index]
        legs.append(
            _make_swing_leg(
                symbol=symbol,
                timeframe=timeframe,
                start=start_pivot,
                end_index=end_zone.target_index,
                end_at=end_zone.target_at,
                end_price=end_zone.target_price,
                end_confirmed_at=end_zone.confirmed_at,
                end_atr=end_atr,
                status="confirmed",
                hierarchy="macro",
                component_count=len(group),
                confirmed_index=max(zone.confirmed_index for zone in group),
                config=config,
            )
        )
    return tuple(legs)


def _build_developing_structural_extensions(
    bars: Sequence[OHLCVBar],
    swing_legs: Sequence[FibSwingLeg],
    atr: Sequence[float | None],
    symbol: str | None,
    timeframe: str,
    config: FibZoneConfig,
) -> tuple[FibSwingLeg, ...]:
    extensions: list[FibSwingLeg] = []
    for direction in ("bullish", "bearish"):
        confirmed = [
            leg
            for leg in swing_legs
            if leg.direction == direction
            and leg.status == "confirmed"
            and leg.hierarchy == "tactical"
        ]
        if not confirmed:
            continue
        source = confirmed[-1]
        candidates = tuple(
            enumerate(bars[source.end_index + 1 :], source.end_index + 1)
        )
        if not candidates:
            continue
        if direction == "bullish":
            end_index, end_bar = max(candidates, key=lambda item: item[1].high)
            end_price = end_bar.high
            extends = end_price > source.end_price
            start_kind: PivotKind = "low"
        else:
            end_index, end_bar = min(candidates, key=lambda item: item[1].low)
            end_price = end_bar.low
            extends = end_price < source.end_price
            start_kind = "high"
        if not extends:
            continue
        start = Pivot(
            kind=start_kind,
            index=source.start_index,
            timestamp=source.start_at,
            price=source.start_price,
            confirmed_index=source.start_index,
            confirmed_at=source.start_confirmed_at,
            atr=atr[source.start_index],
        )
        extensions.append(
            _make_swing_leg(
                symbol=symbol,
                timeframe=timeframe,
                start=start,
                end_index=end_index,
                end_at=end_bar.timestamp,
                end_price=end_price,
                end_confirmed_at=None,
                end_atr=atr[end_index],
                status="developing",
                hierarchy="primary",
                component_count=source.component_count,
                confirmed_index=None,
                config=config,
            )
        )
    return tuple(extensions)


def _normalize_pivots(pivots: Sequence[Pivot]) -> tuple[Pivot, ...]:
    normalized: list[Pivot] = []
    for pivot in pivots:
        if not normalized or normalized[-1].kind != pivot.kind:
            normalized.append(pivot)
            continue
        previous = normalized[-1]
        more_extreme = (
            pivot.kind == "high" and pivot.price >= previous.price
        ) or (
            pivot.kind == "low" and pivot.price <= previous.price
        )
        if more_extreme:
            normalized[-1] = pivot
    return tuple(normalized)


def _make_swing_leg(
    *,
    symbol: str | None,
    timeframe: str,
    start: Pivot,
    end_index: int,
    end_at: Hashable,
    end_price: float,
    end_confirmed_at: Hashable | None,
    end_atr: float | None,
    status: SwingLegStatus,
    hierarchy: SwingLegHierarchy,
    component_count: int,
    confirmed_index: int | None,
    config: FibZoneConfig,
) -> FibSwingLeg:
    direction: Direction = "bullish" if start.kind == "low" else "bearish"
    if end_index <= start.index:
        raise ValueError("swing leg target must occur after its starting anchor")
    if direction == "bullish" and end_price <= start.price:
        raise ValueError("bullish swing leg target must be above its starting anchor")
    if direction == "bearish" and end_price >= start.price:
        raise ValueError("bearish swing leg target must be below its starting anchor")
    p618 = fib_price(start.price, end_price, config.smart_money_start)
    p786 = fib_price(start.price, end_price, config.institutional_start)
    p826 = fib_price(start.price, end_price, config.institutional_end)
    distance = abs(end_price - start.price)
    reference_atr = end_atr or start.atr
    leg_prefix = (
        f"{timeframe}-{direction}"
        if hierarchy == "tactical"
        else f"{timeframe}-{hierarchy}-{direction}"
    )
    return FibSwingLeg(
        id=f"{leg_prefix}-{start.index}-{end_index}-{status}",
        symbol=symbol,
        timeframe=timeframe,
        direction=direction,
        status=status,
        hierarchy=hierarchy,
        component_count=component_count,
        confirmed_index=confirmed_index,
        start_index=start.index,
        start_at=start.timestamp,
        start_price=start.price,
        start_confirmed_at=start.confirmed_at,
        end_index=end_index,
        end_at=end_at,
        end_price=end_price,
        end_confirmed_at=end_confirmed_at,
        distance=distance,
        distance_percent=(distance / start.price * 100.0 if start.price else float("inf")),
        distance_atr=(None if reference_atr is None else distance / reference_atr),
        institutional_zone=tuple(sorted((p786, p826))),
        smart_money_zone=tuple(sorted((p618, p786))),
        structural_invalidation=start.price,
        continuation_level=end_price,
    )


def combine_timeframes(
    execution: DetectionResult,
    contexts: Sequence[DetectionResult],
    *,
    require_context_alignment: bool = True,
) -> MultiTimeframeDecision:
    """Combine one execution timeframe with higher-timeframe context.

    Context does not change anchor prices or stops. It only vetoes a trade when
    a higher timeframe points the other way, and (by default) requires at least
    one aligned higher-timeframe trend or live zone before emitting long/short.
    """

    mismatched_symbols = [
        result.symbol
        for result in contexts
        if execution.symbol is not None
        and result.symbol is not None
        and result.symbol != execution.symbol
    ]
    if mismatched_symbols:
        raise ValueError("all timeframe results must describe the same symbol")

    live_execution = sorted(
        execution.actionable_zones, key=lambda zone: zone.confirmed_index, reverse=True
    )
    entry_zone = next(
        (
            zone
            for zone in live_execution
            if zone.recommendation in {"long", "short"}
        ),
        None,
    )
    watch_zone = next(
        (zone for zone in live_execution if zone.recommendation == "watch"), None
    )
    context_timeframes = tuple(result.timeframe for result in contexts)
    if entry_zone is None:
        reasons = (
            ("EXECUTION_TIMEFRAME_WATCH_ONLY",)
            if watch_zone is not None
            else ("NO_EXECUTION_ZONE",)
        )
        return MultiTimeframeDecision(
            symbol=execution.symbol,
            execution_timeframe=execution.timeframe,
            context_timeframes=context_timeframes,
            recommendation="watch" if watch_zone is not None else "no-trade",
            direction=None if watch_zone is None else watch_zone.direction,
            execution_zone_id=None if watch_zone is None else watch_zone.id,
            tight_stop=None if watch_zone is None else watch_zone.tight_stop,
            structural_invalidation=(
                None if watch_zone is None else watch_zone.structural_invalidation
            ),
            emergency_10pct_stop=(
                None if watch_zone is None else watch_zone.emergency_10pct_stop
            ),
            target=None if watch_zone is None else watch_zone.target,
            reward_to_risk=None if watch_zone is None else watch_zone.reward_to_risk,
            reason_codes=reasons,
        )

    direction = entry_zone.direction
    aligned: list[str] = []
    conflicts: list[str] = []
    for context in contexts:
        live_context = context.actionable_zones
        context_signals = [
            zone
            for zone in live_context
            if zone.recommendation in {"long", "short", "watch"}
        ]
        if any(zone.direction != direction for zone in context_signals):
            conflicts.append(f"{context.timeframe}_ZONE_CONFLICT")
        elif any(zone.direction == direction for zone in context_signals):
            aligned.append(f"{context.timeframe}_ZONE_ALIGNED")
        elif context.current_trend is not None and context.current_trend != direction:
            conflicts.append(f"{context.timeframe}_TREND_CONFLICT")
        elif context.current_trend == direction:
            aligned.append(f"{context.timeframe}_TREND_ALIGNED")

    if conflicts:
        recommendation: Recommendation = "no-trade"
        reasons = ("HIGHER_TIMEFRAME_VETO", *conflicts)
    elif require_context_alignment and contexts and not aligned:
        recommendation = "no-trade"
        reasons = ("NO_HIGHER_TIMEFRAME_ALIGNMENT",)
    else:
        recommendation = "long" if direction == "bullish" else "short"
        reasons = ("EXECUTION_ZONE_READY", *aligned)

    return MultiTimeframeDecision(
        symbol=execution.symbol,
        execution_timeframe=execution.timeframe,
        context_timeframes=context_timeframes,
        recommendation=recommendation,
        direction=direction,
        execution_zone_id=entry_zone.id,
        tight_stop=entry_zone.tight_stop,
        structural_invalidation=entry_zone.structural_invalidation,
        emergency_10pct_stop=entry_zone.emergency_10pct_stop,
        target=entry_zone.target,
        reward_to_risk=entry_zone.reward_to_risk,
        reason_codes=reasons,
    )


def build_support_resistance_ladder(
    results: Sequence[DetectionResult],
    current_price: float,
    *,
    timeframe_weights: Mapping[str, float] | None = None,
) -> SupportResistanceLadder:
    """Rank live Fibonacci support, resistance, and active swing targets.

    Bullish retracement zones are support and bearish retracement zones are
    resistance. Only ``active`` and ``entry-ready`` setups participate. Zone
    overlaps are split into exact confluence bands so a broad monthly zone does
    not hide a narrower weekly/daily overlap.
    """

    if current_price <= 0:
        raise ValueError("current_price must be positive")
    if not results:
        raise ValueError("at least one detection result is required")

    symbols = {result.symbol for result in results if result.symbol is not None}
    if len(symbols) > 1:
        raise ValueError("all timeframe results must describe the same symbol")

    weights = dict(DEFAULT_TIMEFRAME_WEIGHTS)
    if timeframe_weights is not None:
        invalid = {
            timeframe: weight
            for timeframe, weight in timeframe_weights.items()
            if weight <= 0
        }
        if invalid:
            raise ValueError("timeframe weights must be positive")
        weights.update(timeframe_weights)

    live_zones = tuple(
        zone
        for result in results
        for zone in result.actionable_zones
    )
    sources: dict[LevelRole, list[LevelSource]] = {
        "support": [],
        "resistance": [],
    }
    for zone in live_zones:
        role: LevelRole = "support" if zone.direction == "bullish" else "resistance"
        timeframe_weight = weights.get(zone.timeframe, 1.0)
        for layer, interval in (
            ("institutional", zone.institutional_zone),
            ("smart-money", zone.smart_money_zone),
        ):
            layer_name: LevelLayer = layer
            sources[role].append(
                LevelSource(
                    zone_id=zone.id,
                    timeframe=zone.timeframe,
                    direction=zone.direction,
                    layer=layer_name,
                    lower=interval[0],
                    upper=interval[1],
                    score=timeframe_weight * DEFAULT_LAYER_WEIGHTS[layer_name],
                )
            )

    supports = tuple(
        band
        for band in _rank_bands(sources["support"], "support", current_price, weights)
        if band.relation in {"below", "at-price"}
    )
    resistances = tuple(
        band
        for band in _rank_bands(
            sources["resistance"], "resistance", current_price, weights
        )
        if band.relation in {"above", "at-price"}
    )
    targets = _rank_targets(live_zones, current_price, weights)
    symbol = next(iter(symbols), None)
    return SupportResistanceLadder(
        symbol=symbol,
        current_price=current_price,
        supports=supports,
        resistances=resistances,
        downside_targets=tuple(
            target for target in targets if target.side == "downside"
        ),
        upside_targets=tuple(target for target in targets if target.side == "upside"),
    )


def _rank_bands(
    sources: Sequence[LevelSource],
    role: LevelRole,
    current_price: float,
    timeframe_weights: Mapping[str, float],
) -> list[SupportResistanceBand]:
    boundaries = sorted({value for source in sources for value in (source.lower, source.upper)})
    bands: list[SupportResistanceBand] = []
    for lower, upper in zip(boundaries, boundaries[1:]):
        if upper <= lower:
            continue
        midpoint = (lower + upper) / 2.0
        contributors = tuple(
            sorted(
                (
                    source
                    for source in sources
                    if source.lower <= midpoint <= source.upper
                ),
                key=lambda source: (
                    -timeframe_weights.get(source.timeframe, 1.0),
                    source.layer,
                    source.zone_id,
                ),
            )
        )
        if not contributors:
            continue
        score = sum(source.score for source in contributors)
        relation, distance = _level_relation(lower, upper, current_price)
        bands.append(
            SupportResistanceBand(
                role=role,
                lower=lower,
                upper=upper,
                relation=relation,
                distance_percent=distance,
                score=score,
                strength=_strength(score),
                timeframes=tuple(
                    sorted(
                        {source.timeframe for source in contributors},
                        key=lambda timeframe: (
                            -timeframe_weights.get(timeframe, 1.0), timeframe
                        ),
                    )
                ),
                layers=tuple(
                    layer
                    for layer in ("institutional", "smart-money")
                    if any(source.layer == layer for source in contributors)
                ),
                sources=contributors,
            )
        )
    if role == "support":
        return sorted(
            bands,
            key=lambda band: (
                band.relation != "at-price",
                -band.upper,
                -band.score,
            ),
        )
    return sorted(
        bands,
        key=lambda band: (
            band.relation != "at-price",
            band.lower,
            -band.score,
        ),
    )


def _rank_targets(
    zones: Sequence[FibZone],
    current_price: float,
    timeframe_weights: Mapping[str, float],
) -> tuple[TargetLevel, ...]:
    grouped: dict[tuple[TargetSide, float], list[FibZone]] = {}
    for zone in zones:
        if zone.direction == "bearish" and zone.target < current_price:
            side: TargetSide = "downside"
        elif zone.direction == "bullish" and zone.target > current_price:
            side = "upside"
        else:
            continue
        grouped.setdefault((side, round(zone.target, 8)), []).append(zone)

    targets: list[TargetLevel] = []
    for (side, rounded_price), target_zones in grouped.items():
        score = sum(timeframe_weights.get(zone.timeframe, 1.0) for zone in target_zones)
        targets.append(
            TargetLevel(
                side=side,
                price=rounded_price,
                distance_percent=abs(rounded_price - current_price) / current_price * 100.0,
                score=score,
                strength=_strength(score),
                timeframes=tuple(
                    sorted(
                        {zone.timeframe for zone in target_zones},
                        key=lambda timeframe: (
                            -timeframe_weights.get(timeframe, 1.0), timeframe
                        ),
                    )
                ),
                zone_ids=tuple(sorted(zone.id for zone in target_zones)),
            )
        )
    return tuple(
        sorted(
            targets,
            key=lambda target: (
                target.side,
                target.distance_percent,
                -target.score,
            ),
        )
    )


def _level_relation(
    lower: float, upper: float, current_price: float
) -> tuple[LevelRelation, float]:
    if current_price < lower:
        return "above", (lower - current_price) / current_price * 100.0
    if current_price > upper:
        return "below", (current_price - upper) / current_price * 100.0
    return "at-price", 0.0


def _strength(score: float) -> LevelStrength:
    if score >= 7.0:
        return "critical"
    if score >= 4.0:
        return "high"
    if score >= 2.0:
        return "medium"
    return "low"


def _accept_bos_reversal(
    bos: BreakOfStructure,
    current_trend: Direction | None,
    trend_anchor: Pivot | None,
    config: FibZoneConfig,
) -> bool:
    """Keep minor countertrend BOS events from flipping structural trend.

    Once a direction exists, a reversal must close through the opposing anchor
    of the active structural leg. Same-direction continuation BOS events remain
    eligible and move that anchor forward.
    """

    if current_trend is None or current_trend == bos.direction or trend_anchor is None:
        return True
    buffer = config.bos_atr_buffer * bos.atr
    if current_trend == "bullish":
        return bos.price < trend_anchor.price - buffer
    return bos.price > trend_anchor.price + buffer


def _validate_bar(bar: OHLCVBar, index: int) -> None:
    values = (bar.open, bar.high, bar.low, bar.close, bar.volume)
    if any(not isinstance(value, (int, float)) for value in values):
        raise TypeError(f"bar {index} contains a non-numeric OHLCV value")
    if bar.high < max(bar.open, bar.low, bar.close):
        raise ValueError(f"bar {index} high is below another OHLC value")
    if bar.low > min(bar.open, bar.high, bar.close):
        raise ValueError(f"bar {index} low is above another OHLC value")


def _validate_chronology(bars: Sequence[OHLCVBar]) -> None:
    for index, bar in enumerate(bars):
        _validate_bar(bar, index)
        if index and not bars[index - 1].timestamp < bar.timestamp:
            raise ValueError("bars must have unique, strictly increasing timestamps")


def _confirmed_pivots(
    bars: Sequence[OHLCVBar],
    atr: Sequence[float | None],
    current_index: int,
    config: FibZoneConfig,
    accepted: Sequence[Pivot],
) -> list[Pivot]:
    candidate_index = current_index - config.pivot_right
    if candidate_index < config.pivot_left:
        return []
    window_start = candidate_index - config.pivot_left
    window_end = candidate_index + config.pivot_right
    if window_end >= len(bars):
        return []
    candidate = bars[candidate_index]
    left = bars[window_start:candidate_index]
    right = bars[candidate_index + 1 : window_end + 1]
    raw: list[tuple[PivotKind, float]] = []
    if all(candidate.high > bar.high for bar in left) and all(
        candidate.high >= bar.high for bar in right
    ):
        raw.append(("high", candidate.high))
    if all(candidate.low < bar.low for bar in left) and all(
        candidate.low <= bar.low for bar in right
    ):
        raw.append(("low", candidate.low))

    result: list[Pivot] = []
    for kind, price in raw:
        pivot = Pivot(
            kind=kind,
            index=candidate_index,
            timestamp=candidate.timestamp,
            price=price,
            confirmed_index=current_index,
            confirmed_at=bars[current_index].timestamp,
            atr=atr[candidate_index],
        )
        if _is_meaningful(pivot, (*accepted, *result), config.minimum_swing_atr):
            result.append(pivot)
    return result


def _is_meaningful(
    pivot: Pivot,
    accepted: Sequence[Pivot],
    minimum_swing_atr: float,
) -> bool:
    opposite_kind: PivotKind = "low" if pivot.kind == "high" else "high"
    opposite = next(
        (candidate for candidate in reversed(accepted) if candidate.kind == opposite_kind),
        None,
    )
    if opposite is None or pivot.atr is None:
        return True
    return abs(pivot.price - opposite.price) >= minimum_swing_atr * pivot.atr


def _detect_bos(
    bars: Sequence[OHLCVBar],
    index: int,
    current_atr: float,
    pivots: Sequence[Pivot],
    broken_highs: set[int],
    broken_lows: set[int],
    config: FibZoneConfig,
) -> BreakOfStructure | None:
    bar = bars[index]
    high_candidates = [
        pivot
        for pivot in pivots
        if pivot.kind == "high" and pivot.index < index and pivot.index not in broken_highs
    ]
    low_candidates = [
        pivot
        for pivot in pivots
        if pivot.kind == "low" and pivot.index < index and pivot.index not in broken_lows
    ]
    high_breaks = [
        pivot
        for pivot in high_candidates
        if bar.close > pivot.price + config.bos_atr_buffer * current_atr
    ]
    low_breaks = [
        pivot
        for pivot in low_candidates
        if bar.close < pivot.price - config.bos_atr_buffer * current_atr
    ]
    for pivot in high_breaks:
        broken_highs.add(pivot.index)
    for pivot in low_breaks:
        broken_lows.add(pivot.index)

    if high_breaks and low_breaks:
        latest_high = max(high_breaks, key=lambda pivot: pivot.index)
        latest_low = max(low_breaks, key=lambda pivot: pivot.index)
        if latest_high.index > latest_low.index:
            low_breaks = []
        else:
            high_breaks = []
    if high_breaks:
        broken = max(high_breaks, key=lambda pivot: pivot.index)
        anchor = _latest_pivot(pivots, "low", index)
        if anchor is None:
            return None
        return BreakOfStructure(
            direction="bullish",
            index=index,
            timestamp=bar.timestamp,
            price=bar.close,
            broken_pivot=broken,
            anchor_pivot=anchor,
            threshold=broken.price + config.bos_atr_buffer * current_atr,
            atr=current_atr,
        )
    if low_breaks:
        broken = max(low_breaks, key=lambda pivot: pivot.index)
        anchor = _latest_pivot(pivots, "high", index)
        if anchor is None:
            return None
        return BreakOfStructure(
            direction="bearish",
            index=index,
            timestamp=bar.timestamp,
            price=bar.close,
            broken_pivot=broken,
            anchor_pivot=anchor,
            threshold=broken.price - config.bos_atr_buffer * current_atr,
            atr=current_atr,
        )
    return None


def _latest_pivot(
    pivots: Sequence[Pivot], kind: PivotKind, before_index: int
) -> Pivot | None:
    return next(
        (
            pivot
            for pivot in reversed(pivots)
            if pivot.kind == kind and pivot.index < before_index
        ),
        None,
    )


def _valid_target(
    target: Pivot, bos: BreakOfStructure, config: FibZoneConfig
) -> bool:
    start = bos.anchor_pivot
    if bos.direction == "bullish":
        directional = (
            target.kind == "high"
            and target.index > start.index
            and target.price > bos.broken_pivot.price
            and target.price > start.price
        )
    else:
        directional = (
            target.kind == "low"
            and target.index > start.index
            and target.price < bos.broken_pivot.price
            and target.price < start.price
        )
    minimum_atr = target.atr or bos.atr
    enough_excursion = (
        abs(target.price - start.price) >= config.minimum_swing_atr * minimum_atr
    )
    return directional and enough_excursion


def _make_zone(
    symbol: str | None,
    timeframe: str,
    bos: BreakOfStructure,
    target: Pivot,
    confirmed_index: int,
    confirmed_at: Hashable,
    config: FibZoneConfig,
    sequence: int,
) -> _ZoneRuntime:
    start_price = bos.anchor_pivot.price
    target_price = target.price
    p618 = fib_price(start_price, target_price, config.smart_money_start)
    p786 = fib_price(start_price, target_price, config.institutional_start)
    p826 = fib_price(start_price, target_price, config.institutional_end)
    smart_money = tuple(sorted((p618, p786)))
    institutional = tuple(sorted((p786, p826)))
    entry = (p786 + p826) / 2.0
    tight_risk = abs(entry - p826)
    structural_risk = abs(entry - start_price)
    reward = abs(target_price - entry)
    emergency = (
        entry * (1.0 - config.emergency_stop_percent)
        if bos.direction == "bullish"
        else entry * (1.0 + config.emergency_stop_percent)
    )
    return _ZoneRuntime(
        id=f"{timeframe}-{bos.direction}-{bos.index}-{target.index}-{sequence}",
        symbol=symbol,
        timeframe=timeframe,
        direction=bos.direction,
        start=bos.anchor_pivot,
        target_pivot=target,
        bos=bos,
        confirmed_index=confirmed_index,
        confirmed_at=confirmed_at,
        institutional_zone=(institutional[0], institutional[1]),
        smart_money_zone=(smart_money[0], smart_money[1]),
        suggested_entry=entry,
        tight_stop=p826,
        emergency_stop=emergency,
        reward_to_risk=float("inf") if tight_risk == 0 else reward / tight_risk,
        structural_reward_to_risk=(
            float("inf") if structural_risk == 0 else reward / structural_risk
        ),
    )


def _is_terminal(runtime: _ZoneRuntime) -> bool:
    return any(
        value is not None
        for value in (
            runtime.target_reached_at,
            runtime.trend_changed_at,
            runtime.structurally_invalidated_at,
            runtime.superseded_at,
        )
    )


def _evaluate_zone(runtime: _ZoneRuntime, bar: OHLCVBar, index: int) -> None:
    runtime.last_evaluated_index = index
    runtime.last_evaluated_at = bar.timestamp
    runtime.recommendation = "no-trade"
    reasons: list[str] = []

    if runtime.target_reached_at is not None:
        runtime.current_reason_codes = ("TARGET_REACHED",)
        return
    if runtime.structurally_invalidated_at is not None:
        runtime.current_reason_codes = ("STRUCTURAL_INVALIDATION",)
        return
    if runtime.trend_changed_at is not None:
        runtime.current_reason_codes = ("OPPOSING_BOS",)
        return
    if runtime.superseded_at is not None:
        runtime.current_reason_codes = ("NEWER_SAME_DIRECTION_SETUP",)
        return

    if runtime.direction == "bullish":
        structurally_broken = bar.close < runtime.start.price
        tight_broken = bar.close < runtime.tight_stop
        target_reached = bar.high >= runtime.target_pivot.price
    else:
        structurally_broken = bar.close > runtime.start.price
        tight_broken = bar.close > runtime.tight_stop
        target_reached = bar.low <= runtime.target_pivot.price

    if structurally_broken and runtime.structurally_invalidated_at is None:
        runtime.structurally_invalidated_at = bar.timestamp
    if runtime.structurally_invalidated_at is not None:
        runtime.current_reason_codes = ("STRUCTURAL_INVALIDATION",)
        return
    if runtime.trend_changed_at is not None:
        runtime.current_reason_codes = ("OPPOSING_BOS",)
        return
    if runtime.superseded_at is not None:
        runtime.current_reason_codes = ("NEWER_SAME_DIRECTION_SETUP",)
        return
    if runtime.tight_stop_breached_at is not None:
        runtime.current_reason_codes = ("CLOSE_BEYOND_0826",)
        return

    institutional_overlap = _overlaps(
        bar.low, bar.high, runtime.institutional_zone
    )
    smart_overlap = _overlaps(bar.low, bar.high, runtime.smart_money_zone)
    if smart_overlap and runtime.smart_money_touched_at is None:
        runtime.smart_money_touched_at = bar.timestamp
    if institutional_overlap and runtime.institutional_touched_at is None:
        runtime.institutional_touched_at = bar.timestamp
    if institutional_overlap and runtime.entry_touched_at is None:
        runtime.entry_touched_at = bar.timestamp
        runtime.entry_touched_index = index

    if runtime.entry_touched_at is not None and tight_broken:
        if runtime.tight_stop_breached_at is None:
            runtime.tight_stop_breached_at = bar.timestamp
        runtime.current_reason_codes = ("CLOSE_BEYOND_0826",)
        return

    if (
        runtime.entry_touched_index is not None
        and index > runtime.entry_touched_index
        and target_reached
        and runtime.target_reached_at is None
    ):
        runtime.target_reached_at = bar.timestamp
    if runtime.target_reached_at is not None:
        runtime.current_reason_codes = ("TARGET_REACHED",)
        return

    if institutional_overlap:
        runtime.recommendation = "long" if runtime.direction == "bullish" else "short"
        reasons.append("PRICE_IN_INSTITUTIONAL_ZONE")
    elif smart_overlap:
        runtime.recommendation = "watch"
        reasons.append("PRICE_IN_SMART_MONEY_ZONE")
    else:
        reasons.append("PRICE_OUTSIDE_ENTRY_ZONES")
    runtime.current_reason_codes = tuple(reasons)


def _overlaps(low: float, high: float, zone: tuple[float, float]) -> bool:
    return low <= zone[1] and high >= zone[0]


def _status(runtime: _ZoneRuntime) -> ZoneStatus:
    if runtime.structurally_invalidated_at is not None:
        return "structurally-invalidated"
    if runtime.trend_changed_at is not None:
        return "trend-changed"
    if runtime.target_reached_at is not None:
        return "target-reached"
    if runtime.superseded_at is not None:
        return "superseded"
    if runtime.tight_stop_breached_at is not None:
        return "tight-stop-breached"
    if runtime.recommendation in {"long", "short"}:
        return "entry-ready"
    return "active"


def _trade_outcome(runtime: _ZoneRuntime) -> TradeOutcome:
    if runtime.target_reached_at is not None:
        return "target-reached"
    if runtime.tight_stop_breached_at is not None:
        return "stopped"
    if runtime.entry_touched_at is not None:
        return "open"
    return "not-entered"


def _freeze_zone(runtime: _ZoneRuntime) -> FibZone:
    assert runtime.last_evaluated_at is not None
    return FibZone(
        id=runtime.id,
        symbol=runtime.symbol,
        timeframe=runtime.timeframe,
        direction=runtime.direction,
        start_index=runtime.start.index,
        start_at=runtime.start.timestamp,
        start_price=runtime.start.price,
        target_index=runtime.target_pivot.index,
        target_at=runtime.target_pivot.timestamp,
        target_price=runtime.target_pivot.price,
        bos_index=runtime.bos.index,
        bos_at=runtime.bos.timestamp,
        bos_price=runtime.bos.price,
        confirmed_index=runtime.confirmed_index,
        confirmed_at=runtime.confirmed_at,
        institutional_zone=runtime.institutional_zone,
        smart_money_zone=runtime.smart_money_zone,
        suggested_entry=runtime.suggested_entry,
        tight_stop=runtime.tight_stop,
        structural_invalidation=runtime.start.price,
        emergency_10pct_stop=runtime.emergency_stop,
        target=runtime.target_pivot.price,
        reward_to_risk=runtime.reward_to_risk,
        structural_reward_to_risk=runtime.structural_reward_to_risk,
        recommendation=runtime.recommendation,
        trade_outcome=_trade_outcome(runtime),
        status=_status(runtime),
        reason_codes=runtime.current_reason_codes,
        last_evaluated_index=runtime.last_evaluated_index,
        last_evaluated_at=runtime.last_evaluated_at,
        smart_money_touched_at=runtime.smart_money_touched_at,
        institutional_touched_at=runtime.institutional_touched_at,
        entry_touched_at=runtime.entry_touched_at,
        tight_stop_breached_at=runtime.tight_stop_breached_at,
        target_reached_at=runtime.target_reached_at,
        trend_changed_at=runtime.trend_changed_at,
        structurally_invalidated_at=runtime.structurally_invalidated_at,
        superseded_at=runtime.superseded_at,
    )
