"""Fetch raw TradingView OHLCV and scan Fibonacci zones.

Examples:

    python3 scan_fib_zones.py TSLA NVDA --timeframes 1D 1W
    python3 scan_fib_zones.py TSLA --timeframes 1D --as-of 2023-10-31 --json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict, replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fib_zones import (
    DetectionResult,
    FibSwingLeg,
    FibZone,
    FibZoneConfig,
    MultiTimeframeDecision,
    SupportResistanceLadder,
    build_support_resistance_ladder,
    combine_timeframes,
    detect_fib_zones,
    fib_price,
)


DEFAULT_CLIENT_DIR = Path(__file__).resolve().parents[1] / "indicator-decoder"
MARKET_TIMEZONE = ZoneInfo("America/New_York")
MARKET_FINALIZATION_DELAY = timedelta(minutes=15)


def _load_fetch_history(client_dir: Path):
    if not (client_dir / "tradingview_bats_data.py").exists():
        raise FileNotFoundError(f"TradingView client not found in {client_dir}")
    sys.path.insert(0, str(client_dir))
    from tradingview_bats_data import fetch_history

    return fetch_history


def _date_value(timestamp: object) -> date | None:
    if isinstance(timestamp, datetime):
        return timestamp.date()
    if isinstance(timestamp, date):
        return timestamp
    return None


def _zone_dict(zone: FibZone) -> dict[str, Any]:
    return asdict(zone)


def _config_data(config: FibZoneConfig) -> dict[str, Any]:
    values = asdict(config)
    values["smz_start"] = values.pop("smart_money_start")
    values["smz_end"] = values["institutional_start"]
    values["ib_is_start"] = values.pop("institutional_start")
    values["ib_is_end"] = values.pop("institutional_end")
    return values


def last_bar_may_be_open(
    timestamp: object,
    timeframe: str,
    *,
    now: datetime | None = None,
) -> bool:
    """Return whether a regular-session US equity bar is still provisional."""

    if not isinstance(timestamp, datetime):
        return True
    observed_at = now or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=timezone.utc)
    bar_at = timestamp
    if bar_at.tzinfo is None:
        bar_at = bar_at.replace(tzinfo=timezone.utc)
    market_now = observed_at.astimezone(MARKET_TIMEZONE)
    market_bar = bar_at.astimezone(MARKET_TIMEZONE)
    normalized_timeframe = timeframe.upper()

    if normalized_timeframe == "1D":
        close_date = market_bar.date()
    elif normalized_timeframe == "1W":
        close_date = market_bar.date() + timedelta(
            days=(4 - market_bar.weekday()) % 7
        )
    elif normalized_timeframe == "1M":
        next_month = (
            date(market_bar.year + 1, 1, 1)
            if market_bar.month == 12
            else date(market_bar.year, market_bar.month + 1, 1)
        )
        close_date = next_month - timedelta(days=1)
        while close_date.weekday() >= 5:
            close_date -= timedelta(days=1)
    elif normalized_timeframe == "4H":
        regular_close = datetime.combine(
            market_bar.date(),
            time(16, 0),
            tzinfo=MARKET_TIMEZONE,
        )
        period_close = min(market_bar + timedelta(hours=4), regular_close)
        return market_now < period_close + MARKET_FINALIZATION_DELAY
    else:
        raise ValueError("timeframe must be 4H, 1D, 1W, or 1M")

    session_close = datetime.combine(
        close_date,
        time(16, 0),
        tzinfo=MARKET_TIMEZONE,
    )
    return market_now < session_close + MARKET_FINALIZATION_DELAY


def _price_relation(price: float, zone: tuple[float, float]) -> str:
    if price < zone[0]:
        return "below"
    if price > zone[1]:
        return "above"
    return "inside"


def _bar_overlaps_zone(bar: Any, zone: tuple[float, float]) -> bool:
    return bar.low <= zone[1] and bar.high >= zone[0]


def _datasource_state(zone: FibZone, current_bar: Any) -> str:
    if zone.structurally_invalidated_at is not None:
        return "structure-invalidated"
    if zone.trend_changed_at is not None:
        return "trend-changed"
    if zone.target_reached_at is not None:
        return "target-reached"
    if zone.superseded_at is not None:
        return "superseded"
    if zone.tight_stop_breached_at is not None:
        return "fib-0.826-breached"
    if _bar_overlaps_zone(current_bar, zone.institutional_zone):
        return "current-bar-overlaps-institutional"
    if _bar_overlaps_zone(current_bar, zone.smart_money_zone):
        return "current-bar-overlaps-smz"
    return "active-outside-zones"


def _setup_data(
    zone: FibZone,
    result: DetectionResult,
    current_bar: Any,
    *,
    is_latest: bool,
    is_active_reference: bool,
) -> dict[str, Any]:
    config = result.config
    institutional_code = "IB" if zone.direction == "bullish" else "IS"
    fib_levels = [
        {
            "ratio": ratio,
            "price": fib_price(zone.start_price, zone.target_price, ratio),
            "role": role,
        }
        for ratio, role in (
            (0.0, "target_anchor_T"),
            (config.smart_money_start, "smz_outer_boundary"),
            (config.institutional_start, "smz_ib_is_boundary"),
            (config.institutional_end, "ib_is_deep_boundary_optimal_trade_entry"),
            (1.0, "starting_anchor_S"),
        )
    ]
    return {
        "setup_id": zone.id,
        "direction": zone.direction,
        "is_latest": is_latest,
        "is_active_reference": is_active_reference,
        "state": _datasource_state(zone, current_bar),
        "anchors": {
            "S": {
                "timestamp": zone.start_at,
                "price": zone.start_price,
                "role": "swing_low" if zone.direction == "bullish" else "swing_high",
            },
            "T": {
                "timestamp": zone.target_at,
                "price": zone.target_price,
                "role": "swing_high" if zone.direction == "bullish" else "swing_low",
            },
        },
        "break_of_structure": {
            "timestamp": zone.bos_at,
            "close": zone.bos_price,
        },
        "confirmed_at": zone.confirmed_at,
        "fib_levels": fib_levels,
        "zones": {
            "institutional": {
                "code": institutional_code,
                "name": (
                    "institutional_buying"
                    if institutional_code == "IB"
                    else "institutional_selling"
                ),
                "ratios": [config.institutional_start, config.institutional_end],
                "lower": zone.institutional_zone[0],
                "upper": zone.institutional_zone[1],
            },
            "smart_money": {
                "code": "SMZ",
                "ratios": [config.smart_money_start, config.institutional_start],
                "lower": zone.smart_money_zone[0],
                "upper": zone.smart_money_zone[1],
            },
        },
        "current_observation": {
            "close": current_bar.close,
            "close_vs_institutional": _price_relation(
                current_bar.close, zone.institutional_zone
            ),
            "close_vs_smz": _price_relation(current_bar.close, zone.smart_money_zone),
            "bar_overlaps_institutional": _bar_overlaps_zone(
                current_bar, zone.institutional_zone
            ),
            "bar_overlaps_smz": _bar_overlaps_zone(current_bar, zone.smart_money_zone),
        },
        "reference_levels": {
            "target_T": zone.target,
            "fib_0_826": zone.tight_stop,
            "structural_anchor_S": zone.structural_invalidation,
        },
        "lifecycle": {
            "smz_touched_at": zone.smart_money_touched_at,
            "institutional_touched_at": zone.institutional_touched_at,
            "entry_touched_at": zone.entry_touched_at,
            "fib_0_826_breached_at": zone.tight_stop_breached_at,
            "target_reached_at": zone.target_reached_at,
            "trend_changed_at": zone.trend_changed_at,
            "structure_invalidated_at": zone.structurally_invalidated_at,
            "superseded_at": zone.superseded_at,
        },
    }


def _leg_state(leg: FibSwingLeg, current_close: float) -> str:
    if leg.direction == "bullish":
        if current_close < leg.start_price:
            return "structure-invalidated"
        if current_close > leg.end_price:
            return "continuation-confirmed"
    else:
        if current_close > leg.start_price:
            return "structure-invalidated"
        if current_close < leg.end_price:
            return "continuation-confirmed"
    if _price_relation(current_close, leg.institutional_zone) == "inside":
        return "inside-ib" if leg.direction == "bullish" else "inside-is"
    if _price_relation(current_close, leg.smart_money_zone) == "inside":
        return "inside-smz"
    return "between-structural-boundaries"


def _leg_lifecycle(
    leg: FibSwingLeg,
    bars: list[Any],
    config: FibZoneConfig,
    *,
    last_bar_may_be_open: bool | None,
) -> dict[str, Any]:
    """Evaluate path-dependent leg facts using completed source-timeframe bars."""

    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    p618 = fib_price(leg.start_price, leg.end_price, config.smart_money_start)
    p786 = fib_price(leg.start_price, leg.end_price, config.institutional_start)
    p826 = fib_price(leg.start_price, leg.end_price, config.institutional_end)
    entry_area = tuple(sorted((p618, p826)))
    lifecycle_start_index = leg.end_index + 1
    if leg.confirmed_index is not None:
        lifecycle_start_index = leg.confirmed_index
    if leg.confirmed_index is None and leg.end_confirmed_at is not None:
        lifecycle_start_index = next(
            (
                index
                for index, bar in enumerate(bars)
                if bar.timestamp == leg.end_confirmed_at
            ),
            lifecycle_start_index - 1,
        )
    later = list(
        enumerate(
            bars[lifecycle_start_index:completed_limit],
            lifecycle_start_index,
        )
    )

    # A confirmed endpoint becomes usable at the close of its confirmation
    # bar.  Wick-based reactions begin with the next source-timeframe bar so a
    # zone is never credited with causing price action that preceded its own
    # confirmation.
    causal_start_index = min(lifecycle_start_index + 1, completed_limit)
    causal_later = list(
        enumerate(
            bars[causal_start_index:completed_limit],
            causal_start_index,
        )
    )

    invalidated_at = None
    first_deep_breached_at = None
    latest_deep_breached_at = None
    reclaim_events = {
        "ib-reclaimed": {"first": None, "latest": None},
        "smz-reclaimed": {"first": None, "latest": None},
        "fully-reclaimed": {"first": None, "latest": None},
    }
    continuation_at = None
    touched_at = None
    touch_count = 0
    overlap_bar_count = 0
    prior_bar_overlapped = False
    post_breach_reclaim_stage = None
    reclaim_rank = {
        "ib-reclaimed": 1,
        "smz-reclaimed": 2,
        "fully-reclaimed": 3,
    }
    for _, bar in later:
        overlaps = _bar_overlaps_zone(bar, entry_area)
        if overlaps:
            overlap_bar_count += 1
            if not prior_bar_overlapped:
                touch_count += 1
                if touched_at is None:
                    touched_at = bar.timestamp
        prior_bar_overlapped = overlaps
        if leg.direction == "bullish":
            invalidated = bar.close < leg.start_price
            deep_breached = bar.close < p826
            continued = bar.close > leg.end_price
            if bar.close > p618:
                observed_reclaim_stage = "fully-reclaimed"
            elif bar.close > p786:
                observed_reclaim_stage = "smz-reclaimed"
            elif bar.close > p826:
                observed_reclaim_stage = "ib-reclaimed"
            else:
                observed_reclaim_stage = None
        else:
            invalidated = bar.close > leg.start_price
            deep_breached = bar.close > p826
            continued = bar.close < leg.end_price
            if bar.close < p618:
                observed_reclaim_stage = "fully-reclaimed"
            elif bar.close < p786:
                observed_reclaim_stage = "smz-reclaimed"
            elif bar.close < p826:
                observed_reclaim_stage = "ib-reclaimed"
            else:
                observed_reclaim_stage = None
        if invalidated and invalidated_at is None:
            invalidated_at = bar.timestamp
        if deep_breached:
            if first_deep_breached_at is None:
                first_deep_breached_at = bar.timestamp
            latest_deep_breached_at = bar.timestamp
            post_breach_reclaim_stage = None
        elif latest_deep_breached_at is not None and observed_reclaim_stage is not None:
            event = reclaim_events[observed_reclaim_stage]
            if event["first"] is None:
                event["first"] = bar.timestamp
            event["latest"] = bar.timestamp
            if (
                post_breach_reclaim_stage is None
                or reclaim_rank[observed_reclaim_stage]
                > reclaim_rank[post_breach_reclaim_stage]
            ):
                post_breach_reclaim_stage = observed_reclaim_stage
        if continued and continuation_at is None:
            continuation_at = bar.timestamp

    causal_first_touch_at = None
    causal_latest_touch_at = None
    causal_touch_count = 0
    causal_prior_overlapped = False
    causal_touch_open = False
    first_expected_exit_at = None
    latest_expected_exit_at = None
    latest_expected_exit_index = None
    expected_exit_count = 0
    post_touch_continuation_at = None
    deepest_retracement_ratio = None
    for index, bar in causal_later:
        adverse_price = bar.low if leg.direction == "bullish" else bar.high
        denominator = leg.start_price - leg.end_price
        retracement_ratio = (
            None
            if denominator == 0
            else (adverse_price - leg.end_price) / denominator
        )
        if retracement_ratio is not None:
            deepest_retracement_ratio = (
                retracement_ratio
                if deepest_retracement_ratio is None
                else max(deepest_retracement_ratio, retracement_ratio)
            )

        overlaps = _bar_overlaps_zone(bar, entry_area)
        if overlaps:
            causal_latest_touch_at = bar.timestamp
            causal_touch_open = True
            if not causal_prior_overlapped:
                causal_touch_count += 1
                if causal_first_touch_at is None:
                    causal_first_touch_at = bar.timestamp
        causal_prior_overlapped = overlaps

        expected_exit = (
            bar.close > p618
            if leg.direction == "bullish"
            else bar.close < p618
        )
        if causal_touch_open and expected_exit:
            if first_expected_exit_at is None:
                first_expected_exit_at = bar.timestamp
            latest_expected_exit_at = bar.timestamp
            latest_expected_exit_index = index
            expected_exit_count += 1
            causal_touch_open = False

        continued = (
            bar.close > leg.end_price
            if leg.direction == "bullish"
            else bar.close < leg.end_price
        )
        if (
            first_expected_exit_at is not None
            and continued
            and post_touch_continuation_at is None
        ):
            post_touch_continuation_at = bar.timestamp

    if invalidated_at is not None:
        structural_status = "invalidated"
    else:
        structural_status = "active"
    if invalidated_at is not None:
        zone_status = "invalidated"
    elif latest_deep_breached_at is not None and post_breach_reclaim_stage is None:
        zone_status = "deep-breached"
    elif post_breach_reclaim_stage is not None:
        zone_status = post_breach_reclaim_stage
    elif touch_count > 1:
        zone_status = "tested-multiple"
    elif touch_count == 1:
        zone_status = "tested"
    else:
        zone_status = "pristine"

    if leg.status == "developing":
        anchor_status = "developing"
    elif (
        last_bar_may_be_open
        and leg.confirmed_index is not None
        and leg.confirmed_index >= completed_limit
    ):
        anchor_status = "provisional-confirmation"
    else:
        anchor_status = "confirmed"

    if invalidated_at is not None:
        reaction_status = "failed"
    elif latest_deep_breached_at is not None and post_breach_reclaim_stage is None:
        reaction_status = "deep-zone-failed"
    elif post_breach_reclaim_stage is not None:
        reaction_status = post_breach_reclaim_stage
    elif latest_expected_exit_at is not None:
        reaction_status = "defended" if leg.direction == "bullish" else "rejected"
    elif causal_first_touch_at is not None:
        reaction_status = "testing"
    else:
        reaction_status = "unreacted"

    if deepest_retracement_ratio is None:
        deepest_level = None
    elif deepest_retracement_ratio >= 1.0:
        deepest_level = "beyond-S"
    elif deepest_retracement_ratio >= config.institutional_end:
        deepest_level = "beyond-0.826"
    elif deepest_retracement_ratio >= config.institutional_start:
        deepest_level = "IB" if leg.direction == "bullish" else "IS"
    elif deepest_retracement_ratio >= config.smart_money_start:
        deepest_level = "SMZ"
    else:
        deepest_level = "shallow"

    return {
        "structural_status": structural_status,
        "zone_status": zone_status,
        "anchor_status": anchor_status,
        "entry_area_first_touched_at": touched_at,
        "entry_area_touch_count": touch_count,
        "entry_area_overlap_bar_count": overlap_bar_count,
        "fib_0_826_breached_at": first_deep_breached_at,
        "latest_fib_0_826_breach_at": latest_deep_breached_at,
        "reclaim_stage": post_breach_reclaim_stage,
        "reclaimed_0_826_at": reclaim_events["ib-reclaimed"]["first"],
        "latest_reclaim_0_826_at": reclaim_events["ib-reclaimed"]["latest"],
        "reclaimed_0_786_at": reclaim_events["smz-reclaimed"]["first"],
        "latest_reclaim_0_786_at": reclaim_events["smz-reclaimed"]["latest"],
        "reclaimed_0_618_at": reclaim_events["fully-reclaimed"]["first"],
        "latest_reclaim_0_618_at": reclaim_events["fully-reclaimed"]["latest"],
        "continuation_T_reached_at": continuation_at,
        "structure_invalidated_S_at": invalidated_at,
        "causal_reaction": {
            "zone_available_at": (
                bars[lifecycle_start_index].timestamp
                if lifecycle_start_index < completed_limit
                else leg.end_confirmed_at
            ),
            "first_touch_at": causal_first_touch_at,
            "latest_touch_at": causal_latest_touch_at,
            "touch_count": causal_touch_count,
            "deepest_retracement_ratio": deepest_retracement_ratio,
            "deepest_level": deepest_level,
            "first_expected_direction_exit_at": first_expected_exit_at,
            "latest_expected_direction_exit_at": latest_expected_exit_at,
            "expected_direction_exit_count": expected_exit_count,
            "post_touch_continuation_T_reached_at": post_touch_continuation_at,
            "bars_since_expected_direction_exit": (
                None
                if latest_expected_exit_index is None
                else completed_limit - 1 - latest_expected_exit_index
            ),
            "status": reaction_status,
        },
    }


def _leg_data(
    leg: FibSwingLeg,
    result: DetectionResult,
    current_bar: Any,
    *,
    is_latest_confirmed_for_direction: bool,
    is_current_developing: bool,
    lifecycle: dict[str, Any],
) -> dict[str, Any]:
    config = result.config
    institutional_code = "IB" if leg.direction == "bullish" else "IS"
    fib_levels = [
        {
            "ratio": ratio,
            "price": fib_price(leg.start_price, leg.end_price, ratio),
            "role": role,
        }
        for ratio, role in (
            (0.0, "ending_anchor_T"),
            (config.smart_money_start, "smz_outer_boundary"),
            (config.institutional_start, "smz_ib_is_boundary"),
            (config.institutional_end, "ib_is_deep_boundary_optimal_trade_entry"),
            (1.0, "starting_anchor_S"),
        )
    ]
    return {
        "leg_id": leg.id,
        "timeframe": leg.timeframe,
        "direction": leg.direction,
        "status": leg.status,
        "hierarchy": leg.hierarchy,
        "component_count": leg.component_count,
        "confirmed_index": leg.confirmed_index,
        "is_latest_confirmed_for_direction": is_latest_confirmed_for_direction,
        "is_current_developing": is_current_developing,
        "state": (
            "structure-invalidated"
            if lifecycle["structural_status"] == "invalidated"
            else _leg_state(leg, current_bar.close)
        ),
        "lifecycle": lifecycle,
        "anchors": {
            "S": {
                "index": leg.start_index,
                "timestamp": leg.start_at,
                "price": leg.start_price,
                "role": "swing_low" if leg.direction == "bullish" else "swing_high",
                "confirmed_at": leg.start_confirmed_at,
            },
            "T": {
                "index": leg.end_index,
                "timestamp": leg.end_at,
                "price": leg.end_price,
                "role": "swing_high" if leg.direction == "bullish" else "swing_low",
                "confirmed_at": leg.end_confirmed_at,
            },
        },
        "distance": {
            "price": leg.distance,
            "percent_of_S": leg.distance_percent,
            "atr_multiple": leg.distance_atr,
        },
        "fib_levels": fib_levels,
        "zones": {
            "smart_money": {
                "code": "SMZ",
                "ratios": [config.smart_money_start, config.institutional_start],
                "lower": leg.smart_money_zone[0],
                "upper": leg.smart_money_zone[1],
            },
            "institutional": {
                "code": institutional_code,
                "name": (
                    "institutional_buying"
                    if institutional_code == "IB"
                    else "institutional_selling"
                ),
                "ratios": [config.institutional_start, config.institutional_end],
                "lower": leg.institutional_zone[0],
                "upper": leg.institutional_zone[1],
            },
        },
        "current_observation": {
            "close": current_bar.close,
            "close_vs_smz": _price_relation(current_bar.close, leg.smart_money_zone),
            "close_vs_ib_is": _price_relation(
                current_bar.close, leg.institutional_zone
            ),
            "bar_overlaps_smz": _bar_overlaps_zone(
                current_bar, leg.smart_money_zone
            ),
            "bar_overlaps_ib_is": _bar_overlaps_zone(
                current_bar, leg.institutional_zone
            ),
        },
        "reference_levels": {
            "optimal_trade_entry_and_deep_zone_failure_0_826": fib_price(
                leg.start_price, leg.end_price, config.institutional_end
            ),
            "structural_invalidation_S": leg.structural_invalidation,
            "continuation_confirmation_T": leg.continuation_level,
        },
    }


_HIERARCHY_WEIGHT = {"tactical": 1.0, "primary": 2.0, "macro": 3.0}
_ZONE_STATUS_WEIGHT = {
    "pristine": 3.0,
    "tested": 2.0,
    "tested-multiple": 1.5,
    "fully-reclaimed": 1.25,
    "smz-reclaimed": 1.0,
    "ib-reclaimed": 0.75,
    "deep-breached": 0.5,
    "invalidated": -100.0,
}
_ANCHOR_STATUS_WEIGHT = {
    "confirmed": 2.0,
    "provisional-confirmation": 1.0,
    "developing": 0.0,
}
_TIMEFRAME_WEIGHT = {"4H": 1.0, "1D": 2.0, "1W": 3.0, "1M": 4.0}
_ANCHOR_AMBIGUITY_MARGIN = 8.0
_ANCHOR_ROLE_RETENTION_MARGIN = 25.0
_MAX_RETAINED_CANDIDATES_PER_DIRECTION = 6
_PRIMARY_ANCHOR_LOOKBACK_BARS = {"4H": 300, "1D": 260, "1W": 104, "1M": 60}
_WEEKLY_INTERNAL_LOOKBACK_BARS = 104
_WEEKLY_INTERNAL_CLOSE_LEFT = 1
_WEEKLY_INTERNAL_CLOSE_RIGHT = 1
_WEEKLY_INTERNAL_ANCHOR_METHOD = "weekly-close-confirmed-wick-extremes"
_WEEKLY_TREND_LEFT = 2
_WEEKLY_TREND_RIGHT = 2
_WEEKLY_TREND_ANCHOR_METHOD = "weekly-two-left-two-right-wick-fractal"
_WEEKLY_EXTERNAL_FALLBACK_LOOKBACK_BARS = 156
_WEEKLY_EXTERNAL_TURN_CLUSTER_BARS = 26
_FRESHNESS_SCORE = {
    "pristine": 1.0,
    "tested": 0.8,
    "tested-multiple": 0.5,
    "fully-reclaimed": 0.45,
    "smz-reclaimed": 0.35,
    "ib-reclaimed": 0.25,
    "deep-breached": 0.1,
    "invalidated": 0.0,
}


def _leg_priority(leg: dict[str, Any]) -> float:
    lifecycle = leg["lifecycle"]
    return (
        _HIERARCHY_WEIGHT[leg["hierarchy"]]
        + _ZONE_STATUS_WEIGHT[lifecycle["zone_status"]]
        + _ANCHOR_STATUS_WEIGHT[lifecycle["anchor_status"]]
    )


def _active_source(
    leg: dict[str, Any],
    current_price: float,
    anchor_candidate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    institutional = leg["zones"]["institutional"]
    smart_money = leg["zones"]["smart_money"]
    current_observation = leg.get("current_observation")
    if current_observation is None:
        current_observation = {
            "close": current_price,
            "close_vs_smz": _price_relation(
                current_price,
                (smart_money["lower"], smart_money["upper"]),
            ),
            "close_vs_ib_is": _price_relation(
                current_price,
                (institutional["lower"], institutional["upper"]),
            ),
            "bar_overlaps_smz": smart_money["lower"]
            <= current_price
            <= smart_money["upper"],
            "bar_overlaps_ib_is": institutional["lower"]
            <= current_price
            <= institutional["upper"],
        }
    lower = min(institutional["lower"], smart_money["lower"])
    upper = max(institutional["upper"], smart_money["upper"])
    if current_price < lower:
        distance = lower - current_price
    elif current_price > upper:
        distance = current_price - upper
    else:
        distance = 0.0
    expected_role = "support" if leg["direction"] == "bullish" else "resistance"
    zone_failure = leg["reference_levels"].get(
        "optimal_trade_entry_and_deep_zone_failure_0_826",
        (
            institutional["lower"]
            if leg["direction"] == "bullish"
            else institutional["upper"]
        ),
    )
    structural_invalidation = leg["reference_levels"].get(
        "structural_invalidation_S", leg["anchors"]["S"]["price"]
    )
    zone_failed = leg["lifecycle"]["zone_status"] == "deep-breached"
    if leg["direction"] == "bullish" and zone_failed:
        current_role = "failed-support-overhead"
    elif leg["direction"] == "bearish" and zone_failed:
        current_role = "reclaimed-resistance-below"
    else:
        current_role = expected_role
    source = {
        "source_id": leg["leg_id"],
        "timeframe": leg["timeframe"],
        "direction": leg["direction"],
        "hierarchy": leg["hierarchy"],
        "status": leg["status"],
        "priority": _leg_priority(leg),
        "distance_from_price": distance,
        "expected_role": expected_role,
        "current_role": current_role,
        "anchors": leg["anchors"],
        "lifecycle": leg["lifecycle"],
        "entry_area": {"lower": lower, "upper": upper},
        "institutional": institutional,
        "smart_money": smart_money,
        "reference_levels": leg["reference_levels"],
        "current_observation": current_observation,
        "risk_levels": {
            "tactical_stop": None,
            "zone_failure": {
                "price": zone_failure,
                "timeframe": leg["timeframe"],
                "requires_completed_close": True,
            },
            "structural_invalidation": {
                "price": structural_invalidation,
                "timeframe": leg["timeframe"],
                "requires_completed_close": True,
            },
        },
    }
    if leg.get("anchor_method") is not None:
        source["anchor_method"] = leg["anchor_method"]
    if leg.get("validation") is not None:
        source["validation"] = leg["validation"]
    source["signal"] = _source_signal(source)
    if anchor_candidate is not None:
        source["anchor_candidate"] = {
            "candidate_id": anchor_candidate["candidate_id"],
            "rank": anchor_candidate["rank"],
            "selection": anchor_candidate["selection"],
            "candidate_class": anchor_candidate["candidate_class"],
            "roles": anchor_candidate["roles"],
            "scopes": anchor_candidate["scopes"],
            "scope_ranks": anchor_candidate["scope_ranks"],
            "scope_selection": anchor_candidate["scope_selection"],
            "structural_score_0_100": anchor_candidate[
                "structural_score_0_100"
            ],
            "decision_relevance": anchor_candidate["decision_relevance"],
            "reason_codes": anchor_candidate["reason_codes"],
            "execution_quality_0_100": anchor_candidate[
                "execution_quality_0_100"
            ],
            "contains_strict_source": anchor_candidate[
                "contains_strict_source"
            ],
            "contains_nested_source": anchor_candidate[
                "contains_nested_source"
            ],
            "contains_weekly_trend_source": anchor_candidate[
                "contains_weekly_trend_source"
            ],
            "weekly_trend_endpoint_pair": anchor_candidate[
                "weekly_trend_endpoint_pair"
            ],
            "weekly_trend_validation": anchor_candidate[
                "weekly_trend_validation"
            ],
            "strict_endpoint_pair": anchor_candidate["strict_endpoint_pair"],
            "weekly_scope_roles": anchor_candidate["weekly_scope_roles"],
            "role_evidence": anchor_candidate["role_evidence"],
        }
    return source


def _source_signal(
    source: dict[str, Any],
    entry_confirmation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    direction = source["direction"]
    lifecycle = source["lifecycle"]
    observation = source["current_observation"]
    if lifecycle["structural_status"] == "invalidated":
        label = (
            "BULL_STRUCTURE_INVALIDATED"
            if direction == "bullish"
            else "BEAR_STRUCTURE_INVALIDATED"
        )
    elif lifecycle["zone_status"] == "deep-breached":
        label = (
            "SUPPORT_ZONE_FAILED"
            if direction == "bullish"
            else "RESISTANCE_ZONE_FAILED"
        )
    elif (
        entry_confirmation is not None
        and entry_confirmation["confirmed"]
        and entry_confirmation.get("is_current_trigger", False)
    ):
        label = (
            "BUY_CONFIRMED"
            if direction == "bullish"
            else "TRIM_OR_SHORT_CONFIRMED"
        )
    elif observation["bar_overlaps_ib_is"]:
        label = "IB_ENTRY_WATCH" if direction == "bullish" else "IS_ENTRY_WATCH"
    elif observation["bar_overlaps_smz"]:
        label = (
            "STRONG_SUPPORT_REACHED"
            if direction == "bullish"
            else "STRONG_RESISTANCE_REACHED"
        )
    else:
        label = "NO_ACTIVE_TRIGGER"
    return {
        "label": label,
        "provisional": bool(observation.get("bar_may_be_open"))
        and label
        in {
            "STRONG_SUPPORT_REACHED",
            "IB_ENTRY_WATCH",
            "STRONG_RESISTANCE_REACHED",
            "IS_ENTRY_WATCH",
        },
        "confirmation_required": label
        in {
            "STRONG_SUPPORT_REACHED",
            "IB_ENTRY_WATCH",
            "STRONG_RESISTANCE_REACHED",
            "IS_ENTRY_WATCH",
        },
        "trade_confirmed": label
        in {"BUY_CONFIRMED", "TRIM_OR_SHORT_CONFIRMED"},
    }


def _candidate_pair_key(leg: dict[str, Any]) -> tuple[str, float, float]:
    return (
        leg["direction"],
        round(leg["anchors"]["S"]["price"], 6),
        round(leg["anchors"]["T"]["price"], 6),
    )


def _candidate_role_evidence(
    leg: dict[str, Any] | None,
    *,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if leg is None:
        return None
    return {
        "leg_id": leg["leg_id"],
        "timeframe": leg["timeframe"],
        "direction": leg["direction"],
        "status": leg["status"],
        "hierarchy": leg["hierarchy"],
        "component_count": leg["component_count"],
        "anchors": leg["anchors"],
        "zones": leg["zones"],
        "reference_levels": leg["reference_levels"],
        "current_observation": leg["current_observation"],
        "lifecycle": leg["lifecycle"],
        "anchor_method": leg.get("anchor_method"),
        "validation": validation if validation is not None else leg.get("validation"),
    }


def _weekly_trend_pair_validation(
    direction: str,
    anchors: dict[str, Any],
    pivots: list[dict[str, Any]],
) -> dict[str, Any] | None:
    start_kind = "low" if direction == "bullish" else "high"
    target_kind = "high" if direction == "bullish" else "low"

    def matching(kind: str, anchor: dict[str, Any]) -> dict[str, Any] | None:
        return next(
            (
                pivot
                for pivot in pivots
                if pivot["kind"] == kind
                and pivot["index"] == anchor["index"]
                and round(pivot["price"], 6) == round(anchor["price"], 6)
            ),
            None,
        )

    start = matching(start_kind, anchors["S"])
    target = matching(target_kind, anchors["T"])
    if start is None or target is None:
        return None
    return {
        "method": _WEEKLY_TREND_ANCHOR_METHOD,
        "pivot_basis": "weekly-wick-fractal",
        "fib_geometry": "weekly-wick-low-high",
        "left_bars": _WEEKLY_TREND_LEFT,
        "right_bars": _WEEKLY_TREND_RIGHT,
        "invalidation_rule": "completed-weekly-close-beyond-S-wick",
        "S": dict(start),
        "T": dict(target),
    }


def _candidate_origin_key(leg: dict[str, Any]) -> tuple[str, int, float]:
    start = leg["anchors"]["S"]
    return (
        leg["direction"],
        start["index"],
        round(start["price"], 6),
    )


def _retain_farthest_target_per_origin(
    legs: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Keep only the farthest confirmed endpoint for one protected origin."""

    groups: dict[tuple[str, int, float], list[dict[str, Any]]] = {}
    for leg in legs:
        groups.setdefault(_candidate_origin_key(leg), []).append(leg)

    retained: list[dict[str, Any]] = []
    consumed_ids: list[str] = []
    for (direction, _, _), group in groups.items():
        if direction == "bullish":
            selected = max(
                group,
                key=lambda item: (
                    item["anchors"]["T"]["price"],
                    item["anchors"]["T"]["index"],
                    _leg_priority(item),
                ),
            )
        else:
            selected = min(
                group,
                key=lambda item: (
                    item["anchors"]["T"]["price"],
                    -item["anchors"]["T"]["index"],
                    -_leg_priority(item),
                ),
            )
        selected_target = selected["anchors"]["T"]
        same_endpoint = [
            leg
            for leg in group
            if round(leg["anchors"]["T"]["price"], 6)
            == round(selected_target["price"], 6)
            and leg["anchors"]["T"]["index"] == selected_target["index"]
        ]
        retained.extend(same_endpoint)
        consumed_ids.extend(
            leg["leg_id"] for leg in group if leg not in same_endpoint
        )
    return retained, sorted(set(consumed_ids))


def _candidate_efficiency(leg: dict[str, Any], bars: list[Any]) -> float:
    start = leg["anchors"]["S"]["index"]
    end = leg["anchors"]["T"]["index"]
    closes = [bar.close for bar in bars[start : end + 1]]
    if len(closes) < 2:
        return 0.0
    path = sum(abs(current - previous) for previous, current in zip(closes, closes[1:]))
    net = abs(leg["anchors"]["T"]["price"] - leg["anchors"]["S"]["price"])
    path_efficiency = min(1.0, net / path) if path > 0 else 0.0
    expected_up = leg["direction"] == "bullish"
    directional_steps = sum(
        (current > previous) if expected_up else (current < previous)
        for previous, current in zip(closes, closes[1:])
    )
    directional_ratio = directional_steps / (len(closes) - 1)
    return 0.7 * path_efficiency + 0.3 * directional_ratio


def _candidate_prominence(leg: dict[str, Any], bars: list[Any]) -> float:
    start = leg["anchors"]["S"]["index"]
    surrounding = bars[max(0, start - 10) : min(len(bars), start + 4)]
    if len(surrounding) < 2:
        return 0.0
    start_price = leg["anchors"]["S"]["price"]
    if leg["direction"] == "bullish":
        reference = sum(bar.low for bar in surrounding) / len(surrounding)
        prominence = reference - start_price
    else:
        reference = sum(bar.high for bar in surrounding) / len(surrounding)
        prominence = start_price - reference
    atr_multiple = leg["distance"]["atr_multiple"]
    distance = leg["distance"]["price"]
    atr_proxy = (
        distance / atr_multiple
        if atr_multiple is not None and atr_multiple > 0
        else max(abs(start_price) * 0.02, 1e-9)
    )
    return min(1.0, max(0.0, prominence / atr_proxy) / 2.0)


def _candidate_displacement(leg: dict[str, Any]) -> float:
    atr_multiple = leg["distance"]["atr_multiple"]
    if atr_multiple is not None:
        return min(1.0, max(0.0, atr_multiple) / 6.0)
    return min(1.0, abs(leg["distance"]["percent_of_S"]) / 20.0)


def _candidate_class(roles: list[str]) -> str:
    if "close_confirmed_internal" in roles:
        return "protected_internal"
    if "regime_origin" in roles:
        return "regime_origin"
    if "recent_continuation" in roles:
        return "recent_continuation"
    if "bos_origin" in roles:
        return "bos_origin"
    return "structural_alternate"


def _candidate_score(
    representative: dict[str, Any],
    roles: list[str],
    hierarchies: list[str],
    bars: list[Any],
) -> tuple[float, dict[str, float], list[str]]:
    causal = (
        1.0
        if "bos_origin" in roles or "regime_origin" in roles
        else 0.9 if "close_confirmed_internal" in roles else 0.55
    )
    prominence = _candidate_prominence(representative, bars)
    displacement = _candidate_displacement(representative)
    efficiency = _candidate_efficiency(representative, bars)
    hierarchy = max(
        {"tactical": 0.5, "primary": 0.85, "macro": 1.0}[item]
        for item in hierarchies
    )
    bars_since_end = max(
        0,
        len(bars) - 1 - representative["anchors"]["T"]["index"],
    )
    recency = 1.0 / (1.0 + bars_since_end / 25.0)
    span = max(
        0,
        representative["anchors"]["T"]["index"]
        - representative["anchors"]["S"]["index"],
    )
    persistence = min(1.0, span / 30.0)
    breakdown = {
        "confirmed_lifecycle": 10.0,
        "bos_causality": round(25.0 * causal, 4),
        "pivot_prominence": round(15.0 * prominence, 4),
        "displacement": round(15.0 * displacement, 4),
        "directional_efficiency": round(10.0 * efficiency, 4),
        "structural_hierarchy": round(10.0 * hierarchy, 4),
        "recency": round(10.0 * recency, 4),
        "leg_persistence": round(5.0 * persistence, 4),
    }
    reasons = ["ACTIVE_S_PROTECTED"]
    if "bos_origin" in roles:
        reasons.append("CAUSED_BOS")
    if "regime_origin" in roles:
        reasons.append("REGIME_ORIGIN")
    if "recent_continuation" in roles:
        reasons.append("LATEST_CONFIRMED_SWING")
    if "close_confirmed_internal" in roles:
        reasons.extend(("CLOSE_CONFIRMED_INTERNAL", "WICK_BASED_FIB_GEOMETRY"))
    if prominence >= 0.6:
        reasons.append("PROMINENT_START_PIVOT")
    if efficiency >= 0.6:
        reasons.append("EFFICIENT_DISPLACEMENT")
    if representative["lifecycle"]["zone_status"] == "pristine":
        reasons.append("PRISTINE_ZONE")
    return round(sum(breakdown.values()), 4), breakdown, reasons


def _candidate_scopes(roles: list[str], hierarchies: list[str]) -> list[str]:
    scopes: list[str] = []
    if "recent_continuation" in roles or "tactical" in hierarchies:
        scopes.append("tactical")
    if "bos_origin" in roles or "primary" in hierarchies:
        scopes.append("structural")
    if "regime_origin" in roles or "macro" in hierarchies:
        scopes.append("macro")
    return scopes


def _scope_rank_key(candidate: dict[str, Any], scope: str) -> tuple[Any, ...]:
    roles = candidate["roles"]
    hierarchies = candidate["hierarchies"]
    if scope == "tactical":
        fit = "recent_continuation" in roles
        hierarchy_fit = "tactical" in hierarchies
        recency = candidate["anchors"]["T"]["index"]
        start_recency = candidate["anchors"]["S"]["index"]
        internal_fit = "close_confirmed_internal" in roles
    elif scope == "structural":
        fit = "bos_origin" in roles
        hierarchy_fit = "primary" in hierarchies
        recency = candidate["anchors"]["T"]["index"]
    elif scope == "macro":
        fit = "regime_origin" in roles
        hierarchy_fit = "macro" in hierarchies
        recency = -candidate["anchors"]["S"]["index"]
    else:
        raise ValueError(f"unsupported candidate scope: {scope}")
    if scope == "tactical":
        return (
            not hierarchy_fit,
            -recency,
            -start_recency,
            not internal_fit,
            -candidate["structural_score_0_100"],
            candidate["candidate_id"],
        )
    return (
        not fit,
        not hierarchy_fit,
        -candidate["structural_score_0_100"],
        -recency,
        candidate["candidate_id"],
    )


def _decision_relevance(
    candidate: dict[str, Any], current_price: float
) -> dict[str, Any]:
    institutional = candidate["zones"]["institutional"]
    smart_money = candidate["zones"]["smart_money"]
    lower = min(institutional["lower"], smart_money["lower"])
    upper = max(institutional["upper"], smart_money["upper"])
    if current_price < lower:
        relation = "above-price"
        distance = lower - current_price
    elif current_price > upper:
        relation = "below-price"
        distance = current_price - upper
    else:
        relation = "at-price"
        distance = 0.0
    expected_role = "support" if candidate["direction"] == "bullish" else "resistance"
    zone_failed = candidate["lifecycle"]["zone_status"] == "deep-breached"
    if zone_failed and expected_role == "support":
        current_role = "failed-support-overhead"
    elif zone_failed:
        current_role = "reclaimed-resistance-below"
    else:
        current_role = expected_role
    correctly_positioned = (
        current_role == expected_role
        and (
            relation == "at-price"
            or (expected_role == "support" and relation == "below-price")
            or (expected_role == "resistance" and relation == "above-price")
        )
    )
    return {
        "expected_role": expected_role,
        "current_role": current_role,
        "relation_to_price": relation,
        "correctly_positioned": correctly_positioned,
        "entry_area": {"lower": lower, "upper": upper},
        "distance": distance,
        "distance_percent": (
            None if current_price == 0 else distance / abs(current_price) * 100.0
        ),
        "rank": None,
    }


def _skips_confirmed_directional_extreme(
    result: DetectionResult,
    *,
    direction: str,
    start_index: int,
    end_index: int,
    end_price: float,
) -> bool:
    if direction == "bullish":
        return any(
            pivot.kind == "high"
            and start_index < pivot.index < end_index
            and pivot.price > end_price
            for pivot in result.pivots
        )
    return any(
        pivot.kind == "low"
        and start_index < pivot.index < end_index
        and pivot.price < end_price
        for pivot in result.pivots
    )


def _extend_anchor_to_latest_target(
    source: dict[str, Any],
    target: dict[str, Any],
    result: DetectionResult,
    bars: list[Any],
    *,
    last_bar_may_be_open: bool | None,
) -> dict[str, Any] | None:
    start = source["anchors"]["S"]
    end = target["anchors"]["T"]
    if start["index"] >= end["index"]:
        return None
    if source["direction"] == "bullish" and start["price"] >= end["price"]:
        return None
    if source["direction"] == "bearish" and start["price"] <= end["price"]:
        return None
    if _skips_confirmed_directional_extreme(
        result,
        direction=source["direction"],
        start_index=start["index"],
        end_index=end["index"],
        end_price=end["price"],
    ):
        return None
    if (
        start["index"] == target["anchors"]["S"]["index"]
        and end["index"] == target["anchors"]["T"]["index"]
    ):
        return None
    distance = abs(end["price"] - start["price"])
    end_atr = result.atr[end["index"]]
    leg = FibSwingLeg(
        id=(
            f"{result.symbol or 'symbol'}-{result.timeframe}-"
            f"candidate-extension-{source['direction']}-"
            f"{start['index']}-{end['index']}"
        ),
        symbol=result.symbol,
        timeframe=result.timeframe,
        direction=source["direction"],
        status="confirmed",
        hierarchy=source["hierarchy"],
        component_count=source["component_count"],
        confirmed_index=target["confirmed_index"],
        start_index=start["index"],
        start_at=start["timestamp"],
        start_price=start["price"],
        start_confirmed_at=start["confirmed_at"],
        end_index=end["index"],
        end_at=end["timestamp"],
        end_price=end["price"],
        end_confirmed_at=end["confirmed_at"],
        distance=distance,
        distance_percent=(distance / abs(start["price"])) * 100.0,
        distance_atr=(distance / end_atr if end_atr is not None and end_atr > 0 else None),
        institutional_zone=tuple(
            sorted(
                (
                    fib_price(
                        start["price"],
                        end["price"],
                        result.config.institutional_start,
                    ),
                    fib_price(
                        start["price"],
                        end["price"],
                        result.config.institutional_end,
                    ),
                )
            )
        ),
        smart_money_zone=tuple(
            sorted(
                (
                    fib_price(
                        start["price"],
                        end["price"],
                        result.config.smart_money_start,
                    ),
                    fib_price(
                        start["price"],
                        end["price"],
                        result.config.institutional_start,
                    ),
                )
            )
        ),
        structural_invalidation=start["price"],
        continuation_level=end["price"],
    )
    lifecycle = _leg_lifecycle(
        leg,
        bars,
        result.config,
        last_bar_may_be_open=last_bar_may_be_open,
    )
    data = _leg_data(
        leg,
        result,
        bars[-1],
        is_latest_confirmed_for_direction=False,
        is_current_developing=False,
        lifecycle=lifecycle,
    )
    data["is_latest_target_extension"] = True
    data["origin_leg_id"] = source["leg_id"]
    return data


def _weekly_trend_leg_data(
    result: DetectionResult,
    bars: list[Any],
    *,
    last_bar_may_be_open: bool | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build the independent two-left/two-right weekly trend layer."""

    if result.timeframe != "1W" or len(bars) < 6:
        return [], []
    trend_config = replace(
        result.config,
        pivot_left=_WEEKLY_TREND_LEFT,
        pivot_right=_WEEKLY_TREND_RIGHT,
    )
    trend_result = detect_fib_zones(
        bars,
        timeframe=result.timeframe,
        symbol=result.symbol,
        config=trend_config,
    )
    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    minimum_start_index = max(0, completed_limit - _WEEKLY_INTERNAL_LOOKBACK_BARS)
    pivots = [
        {
            "kind": pivot.kind,
            "index": pivot.index,
            "timestamp": pivot.timestamp,
            "price": pivot.price,
            "confirmed_index": pivot.confirmed_index,
            "confirmed_at": pivot.confirmed_at,
            "left_bars": _WEEKLY_TREND_LEFT,
            "right_bars": _WEEKLY_TREND_RIGHT,
        }
        for pivot in trend_result.pivots
        if pivot.index >= minimum_start_index
        and pivot.confirmed_index < completed_limit
    ]

    data: list[dict[str, Any]] = []
    for leg in [*trend_result.swing_legs, *trend_result.structural_legs]:
        if leg.status != "confirmed" or leg.start_index < minimum_start_index:
            continue
        item = _leg_data(
            leg,
            trend_result,
            bars[-1],
            is_latest_confirmed_for_direction=False,
            is_current_developing=False,
            lifecycle=_leg_lifecycle(
                leg,
                bars,
                trend_config,
                last_bar_may_be_open=last_bar_may_be_open,
            ),
        )
        item["anchor_method"] = _WEEKLY_TREND_ANCHOR_METHOD
        item["validation"] = {
            "method": _WEEKLY_TREND_ANCHOR_METHOD,
            "pivot_basis": "weekly-wick-fractal",
            "fib_geometry": "weekly-wick-low-high",
            "left_bars": _WEEKLY_TREND_LEFT,
            "right_bars": _WEEKLY_TREND_RIGHT,
            "invalidation_rule": "completed-weekly-close-beyond-S-wick",
            "S": {
                "fib_extreme_index": leg.start_index,
                "fib_extreme_timestamp": leg.start_at,
                "fib_extreme_price": leg.start_price,
                "confirmed_at": leg.start_confirmed_at,
            },
            "T": {
                "fib_extreme_index": leg.end_index,
                "fib_extreme_timestamp": leg.end_at,
                "fib_extreme_price": leg.end_price,
                "confirmed_at": leg.end_confirmed_at,
            },
        }
        data.append(item)
    return data, pivots


def _weekly_internal_close_pivots(
    bars: list[Any],
    *,
    last_bar_may_be_open: bool | None,
) -> list[dict[str, Any]]:
    """Confirm internal turns with closes and retain wick Fib coordinates."""

    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    pivots: list[dict[str, Any]] = []
    for index in range(
        _WEEKLY_INTERNAL_CLOSE_LEFT,
        completed_limit - _WEEKLY_INTERNAL_CLOSE_RIGHT,
    ):
        candidate = bars[index]
        left = bars[index - 1]
        right = bars[index + 1]
        confirmed_index = index + _WEEKLY_INTERNAL_CLOSE_RIGHT
        confirmation_window = bars[index : confirmed_index + 1]
        raw: list[tuple[str, Any]] = []
        if candidate.close < left.close and candidate.close <= right.close:
            raw.append(("low", min(confirmation_window, key=lambda bar: bar.low)))
        if candidate.close > left.close and candidate.close >= right.close:
            raw.append(("high", max(confirmation_window, key=lambda bar: bar.high)))
        for kind, extreme_bar in raw:
            extreme_index = next(
                position
                for position in range(index, confirmed_index + 1)
                if bars[position] is extreme_bar
            )
            pivots.append(
                {
                    "kind": kind,
                    "validation_index": index,
                    "validation_timestamp": candidate.timestamp,
                    "validation_close": candidate.close,
                    "confirmed_index": confirmed_index,
                    "confirmed_at": bars[confirmed_index].timestamp,
                    "price_index": extreme_index,
                    "price_timestamp": extreme_bar.timestamp,
                    "price": extreme_bar.low if kind == "low" else extreme_bar.high,
                }
            )
    return pivots


def _weekly_internal_leg_data(
    result: DetectionResult,
    bars: list[Any],
    *,
    last_bar_may_be_open: bool | None,
) -> list[dict[str, Any]]:
    """Build relaxed weekly internal legs without changing external pivots."""

    if result.timeframe != "1W" or len(bars) < 4:
        return []
    pivots = _weekly_internal_close_pivots(
        bars,
        last_bar_may_be_open=last_bar_may_be_open,
    )
    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    minimum_start_index = max(0, completed_limit - _WEEKLY_INTERNAL_LOOKBACK_BARS)
    definitions: list[tuple[FibSwingLeg, dict[str, Any]]] = []
    for start in pivots:
        if start["validation_index"] < minimum_start_index:
            continue
        direction = "bullish" if start["kind"] == "low" else "bearish"
        target_kind = "high" if direction == "bullish" else "low"
        targets = [
            pivot
            for pivot in pivots
            if pivot["kind"] == target_kind
            and pivot["validation_index"] > start["confirmed_index"]
        ]
        if not targets:
            continue
        if direction == "bullish":
            target = max(
                targets,
                key=lambda pivot: (
                    pivot["price"],
                    pivot["validation_index"],
                ),
            )
            invalidated_before_confirmation = any(
                bar.close < start["validation_close"]
                for bar in bars[
                    start["confirmed_index"] + 1 : target["confirmed_index"] + 1
                ]
            )
        else:
            target = min(
                targets,
                key=lambda pivot: (
                    pivot["price"],
                    -pivot["validation_index"],
                ),
            )
            invalidated_before_confirmation = any(
                bar.close > start["validation_close"]
                for bar in bars[
                    start["confirmed_index"] + 1 : target["confirmed_index"] + 1
                ]
            )
        if invalidated_before_confirmation:
            continue
        start_price = start["price"]
        target_price = target["price"]
        directional = (
            start_price < target_price
            if direction == "bullish"
            else start_price > target_price
        )
        if not directional or start["price_index"] >= target["price_index"]:
            continue
        distance = abs(target_price - start_price)
        reference_atr = (
            result.atr[target["price_index"]]
            or result.atr[target["confirmed_index"]]
        )
        if (
            reference_atr is not None
            and distance < result.config.minimum_swing_atr * reference_atr
        ):
            continue
        p618 = fib_price(
            start_price,
            target_price,
            result.config.smart_money_start,
        )
        p786 = fib_price(
            start_price,
            target_price,
            result.config.institutional_start,
        )
        p826 = fib_price(
            start_price,
            target_price,
            result.config.institutional_end,
        )
        leg = FibSwingLeg(
            id=(
                f"{result.timeframe}-internal-close-{direction}-"
                f"{start['validation_index']}-{target['validation_index']}-"
                f"{start['price_index']}-{target['price_index']}"
            ),
            symbol=result.symbol,
            timeframe=result.timeframe,
            direction=direction,
            status="confirmed",
            hierarchy="tactical",
            component_count=1,
            confirmed_index=target["confirmed_index"],
            start_index=start["price_index"],
            start_at=start["price_timestamp"],
            start_price=start_price,
            start_confirmed_at=start["confirmed_at"],
            end_index=target["price_index"],
            end_at=target["price_timestamp"],
            end_price=target_price,
            end_confirmed_at=target["confirmed_at"],
            distance=distance,
            distance_percent=(
                distance / abs(start_price) * 100.0
                if start_price
                else float("inf")
            ),
            distance_atr=(
                distance / reference_atr
                if reference_atr is not None and reference_atr > 0
                else None
            ),
            institutional_zone=tuple(sorted((p786, p826))),
            smart_money_zone=tuple(sorted((p618, p786))),
            structural_invalidation=start_price,
            continuation_level=target_price,
        )
        definitions.append(
            (
                leg,
                {
                    "method": _WEEKLY_INTERNAL_ANCHOR_METHOD,
                    "pivot_basis": "completed-weekly-close",
                    "fib_geometry": "weekly-wick-low-high",
                    "left_bars": _WEEKLY_INTERNAL_CLOSE_LEFT,
                    "right_bars": _WEEKLY_INTERNAL_CLOSE_RIGHT,
                    "invalidation_rule": (
                        "completed-weekly-close-beyond-S-validation-close"
                    ),
                    "fib_origin_invalidation_rule": (
                        "completed-weekly-close-beyond-S-wick"
                    ),
                    "S": {
                        "validation_index": start["validation_index"],
                        "validation_timestamp": start["validation_timestamp"],
                        "validation_close": start["validation_close"],
                        "confirmed_at": start["confirmed_at"],
                        "fib_extreme_index": start["price_index"],
                        "fib_extreme_timestamp": start["price_timestamp"],
                        "fib_extreme_price": start_price,
                    },
                    "T": {
                        "validation_index": target["validation_index"],
                        "validation_timestamp": target["validation_timestamp"],
                        "validation_close": target["validation_close"],
                        "confirmed_at": target["confirmed_at"],
                        "fib_extreme_index": target["price_index"],
                        "fib_extreme_timestamp": target["price_timestamp"],
                        "fib_extreme_price": target_price,
                    },
                },
            )
        )

    latest_ids: set[str] = set()
    for direction in ("bullish", "bearish"):
        matching = [item for item in definitions if item[0].direction == direction]
        if matching:
            latest_ids.add(
                max(
                    matching,
                    key=lambda item: (
                        item[0].confirmed_index or -1,
                        item[0].start_confirmed_at,
                    ),
                )[0].id
            )

    data: list[dict[str, Any]] = []
    for leg, validation in definitions:
        item = _leg_data(
            leg,
            result,
            bars[-1],
            is_latest_confirmed_for_direction=leg.id in latest_ids,
            is_current_developing=False,
            lifecycle=_leg_lifecycle(
                leg,
                bars,
                result.config,
                last_bar_may_be_open=last_bar_may_be_open,
            ),
        )
        item["anchor_method"] = _WEEKLY_INTERNAL_ANCHOR_METHOD
        item["validation"] = validation
        data.append(item)
    return _mark_weekly_internal_market_structure(
        data,
        bars,
        last_bar_may_be_open=last_bar_may_be_open,
    )


def _mark_weekly_internal_market_structure(
    legs: list[dict[str, Any]],
    bars: list[Any],
    *,
    last_bar_may_be_open: bool | None,
) -> list[dict[str, Any]]:
    """Invalidate internal close structure independently from wick geometry."""

    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    for leg in legs:
        lifecycle = leg["lifecycle"]
        lifecycle["market_structure_status"] = "active"
        lifecycle["market_structure_invalidated_at"] = None
        lifecycle["market_structure_invalidation_close"] = None
        lifecycle["market_structure_invalidation_level"] = None
        lifecycle["market_structure_invalidation_rule"] = (
            "completed-weekly-close-beyond-S-validation-close"
        )
        lifecycle["market_structure_superseded_at"] = None
        lifecycle["market_structure_superseded_by"] = None

        validation = leg.get("validation")
        if validation is None:
            continue
        start_close = validation["S"]["validation_close"]
        lifecycle["market_structure_invalidation_level"] = start_close
        first_eligible_index = (leg.get("confirmed_index") or 0) + 1
        breaker = next(
            (
                bar
                for bar in bars[first_eligible_index:completed_limit]
                if (
                    bar.close < start_close
                    if leg["direction"] == "bullish"
                    else bar.close > start_close
                )
            ),
            None,
        )
        if breaker is None:
            continue
        lifecycle["market_structure_status"] = "close-invalidated"
        lifecycle["market_structure_invalidated_at"] = breaker.timestamp
        lifecycle["market_structure_invalidation_close"] = breaker.close
    return legs


def _weekly_external_fallback_leg_data(
    result: DetectionResult,
    bars: list[Any],
    structural_legs: list[dict[str, Any]],
    *,
    last_bar_may_be_open: bool | None,
) -> list[dict[str, Any]]:
    """Recover a missing external side from the prior confirmed major turn."""

    if result.timeframe != "1W":
        return []
    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    active_primary_directions = {
        leg["direction"]
        for leg in structural_legs
        if leg["hierarchy"] == "primary"
        and leg["lifecycle"]["structural_status"] == "active"
        and leg["lifecycle"]["anchor_status"] == "confirmed"
        and leg["lifecycle"].get("continuation_T_reached_at") is None
    }
    fallbacks: list[dict[str, Any]] = []
    for direction in ("bullish", "bearish"):
        if direction in active_primary_directions:
            continue
        opposite = "bearish" if direction == "bullish" else "bullish"
        opposite_legs = [
            leg
            for leg in structural_legs
            if leg["direction"] == opposite
            and leg["hierarchy"] == "primary"
            and leg["lifecycle"]["structural_status"] == "active"
            and leg["lifecycle"]["anchor_status"] == "confirmed"
            and leg["lifecycle"].get("continuation_T_reached_at") is None
        ]
        if not opposite_legs:
            continue
        opposite_leg = max(
            opposite_legs,
            key=lambda leg: (
                leg["anchors"]["T"]["index"],
                leg["distance"]["price"],
            ),
        )
        turn_index = opposite_leg["anchors"]["S"]["index"]
        target_kind = "high" if direction == "bullish" else "low"
        start_kind = "low" if direction == "bullish" else "high"
        target_candidates = [
            pivot
            for pivot in result.pivots
            if pivot.kind == target_kind
            and turn_index - _WEEKLY_EXTERNAL_TURN_CLUSTER_BARS
            <= pivot.index
            <= turn_index
        ]
        if not target_candidates:
            continue
        target = (
            max(target_candidates, key=lambda pivot: pivot.price)
            if direction == "bullish"
            else min(target_candidates, key=lambda pivot: pivot.price)
        )
        start_candidates = [
            pivot
            for pivot in result.pivots
            if pivot.kind == start_kind
            and target.index - _WEEKLY_EXTERNAL_FALLBACK_LOOKBACK_BARS
            <= pivot.index
            < target.index
        ]
        if not start_candidates:
            continue
        start = (
            min(start_candidates, key=lambda pivot: pivot.price)
            if direction == "bullish"
            else max(start_candidates, key=lambda pivot: pivot.price)
        )
        if start.confirmed_index >= target.index:
            continue
        leg = FibSwingLeg(
            id=(
                f"{result.timeframe}-external-ancestry-{direction}-"
                f"{start.index}-{target.index}"
            ),
            symbol=result.symbol,
            timeframe=result.timeframe,
            direction=direction,
            status="confirmed",
            hierarchy="primary",
            component_count=1,
            confirmed_index=target.confirmed_index,
            start_index=start.index,
            start_at=start.timestamp,
            start_price=start.price,
            start_confirmed_at=start.confirmed_at,
            end_index=target.index,
            end_at=target.timestamp,
            end_price=target.price,
            end_confirmed_at=target.confirmed_at,
            distance=abs(target.price - start.price),
            distance_percent=(
                abs(target.price - start.price) / abs(start.price) * 100.0
                if start.price
                else float("inf")
            ),
            distance_atr=(
                abs(target.price - start.price) / result.atr[target.index]
                if result.atr[target.index] is not None
                and result.atr[target.index] > 0
                else None
            ),
            institutional_zone=tuple(
                sorted(
                    (
                        fib_price(
                            start.price,
                            target.price,
                            result.config.institutional_start,
                        ),
                        fib_price(
                            start.price,
                            target.price,
                            result.config.institutional_end,
                        ),
                    )
                )
            ),
            smart_money_zone=tuple(
                sorted(
                    (
                        fib_price(
                            start.price,
                            target.price,
                            result.config.smart_money_start,
                        ),
                        fib_price(
                            start.price,
                            target.price,
                            result.config.institutional_start,
                        ),
                    )
                )
            ),
            structural_invalidation=start.price,
            continuation_level=target.price,
        )
        lifecycle = _leg_lifecycle(
            leg,
            bars,
            result.config,
            last_bar_may_be_open=last_bar_may_be_open,
        )
        if (
            lifecycle["structural_status"] != "active"
            or lifecycle["anchor_status"] != "confirmed"
            or lifecycle.get("continuation_T_reached_at") is not None
        ):
            continue
        item = _leg_data(
            leg,
            result,
            bars[-1],
            is_latest_confirmed_for_direction=False,
            is_current_developing=False,
            lifecycle=lifecycle,
        )
        item["external_ancestry_fallback"] = True
        item["current_observation"]["bar_may_be_open"] = bool(
            last_bar_may_be_open
        )
        fallbacks.append(item)
    return fallbacks


def _build_anchor_candidates(
    result: DetectionResult,
    bars: list[Any],
    tactical_legs: list[dict[str, Any]],
    structural_legs: list[dict[str, Any]],
    *,
    weekly_trend_legs: list[dict[str, Any]] | None = None,
    weekly_trend_pivots: list[dict[str, Any]] | None = None,
    last_bar_may_be_open: bool | None,
) -> dict[str, Any]:
    weekly_trend_legs = weekly_trend_legs or []
    weekly_trend_pivots = weekly_trend_pivots or []
    base_candidate_legs = [*tactical_legs, *structural_legs]
    all_candidate_legs = [*base_candidate_legs, *weekly_trend_legs]
    weekly_internal_controllers: dict[str, dict[str, Any] | None] = {
        "bullish": None,
        "bearish": None,
    }
    if result.timeframe == "1W":
        for direction in ("bullish", "bearish"):
            nested = [
                leg
                for leg in base_candidate_legs
                if leg["direction"] == direction
                and leg.get("anchor_method") == _WEEKLY_INTERNAL_ANCHOR_METHOD
                and leg["lifecycle"]["structural_status"] == "active"
                and leg["lifecycle"]["anchor_status"] == "confirmed"
            ]
            if nested:
                latest_target_index = max(
                    leg["anchors"]["T"]["index"] for leg in nested
                )
                same_target = [
                    leg
                    for leg in nested
                    if leg["anchors"]["T"]["index"] == latest_target_index
                ]
                weekly_internal_controllers[direction] = max(
                    same_target,
                    key=lambda leg: (
                        leg["anchors"]["S"]["index"],
                        leg["priority"] if "priority" in leg else _leg_priority(leg),
                    ),
                )
    inactive_internal_leg_ids = sorted(
        leg["leg_id"]
        for leg in all_candidate_legs
        if leg["lifecycle"].get("market_structure_status", "active") != "active"
    )
    structurally_active_confirmed = [
        leg
        for leg in all_candidate_legs
        if leg["lifecycle"]["structural_status"] == "active"
        and leg["lifecycle"]["anchor_status"] == "confirmed"
        and leg["lifecycle"].get("market_structure_status", "active") == "active"
    ]
    skipped_extreme_leg_ids = [
        leg["leg_id"]
        for leg in structurally_active_confirmed
        if _skips_confirmed_directional_extreme(
            result,
            direction=leg["direction"],
            start_index=leg["anchors"]["S"]["index"],
            end_index=leg["anchors"]["T"]["index"],
            end_price=leg["anchors"]["T"]["price"],
        )
    ]
    skipped_extreme_ids = set(skipped_extreme_leg_ids)
    active_confirmed = [
        leg
        for leg in structurally_active_confirmed
        if leg["leg_id"] not in skipped_extreme_ids
    ]
    active_base_confirmed = [
        leg
        for leg in active_confirmed
        if leg.get("anchor_method") != _WEEKLY_TREND_ANCHOR_METHOD
    ]
    active_weekly_trend_confirmed = [
        leg
        for leg in active_confirmed
        if leg.get("anchor_method") == _WEEKLY_TREND_ANCHOR_METHOD
    ]
    latest_tactical_targets: dict[str, dict[str, Any]] = {}
    for direction in ("bullish", "bearish"):
        matching = [
            leg
            for leg in active_base_confirmed
            if leg["direction"] == direction and leg["hierarchy"] == "tactical"
        ]
        if matching:
            strict_matching = [
                leg for leg in matching if leg.get("anchor_method") is None
            ]
            latest_tactical_targets[direction] = max(
                strict_matching or matching,
                key=lambda item: item["anchors"]["T"]["index"],
            )

    extensions: list[dict[str, Any]] = []
    for direction, target in latest_tactical_targets.items():
        target_index = target["anchors"]["T"]["index"]
        primary_lookback = _PRIMARY_ANCHOR_LOOKBACK_BARS.get(result.timeframe, 260)
        structural_sources = [
            leg
            for leg in active_base_confirmed
            if leg["direction"] == direction
            and leg["hierarchy"] in {"primary", "macro"}
            and leg["anchors"]["S"]["index"] < target["anchors"]["T"]["index"]
        ]
        latest_primary = sorted(
            (
                leg
                for leg in structural_sources
                if leg["hierarchy"] == "primary"
                and leg["anchors"]["S"]["index"]
                >= target_index - primary_lookback
            ),
            key=lambda item: item["anchors"]["T"]["index"],
            reverse=True,
        )[:3]
        latest_macro = max(
            (leg for leg in structural_sources if leg["hierarchy"] == "macro"),
            key=lambda item: item["anchors"]["T"]["index"],
            default=None,
        )
        for source in [*latest_primary, *([latest_macro] if latest_macro else [])]:
            extension = _extend_anchor_to_latest_target(
                source,
                target,
                result,
                bars,
                last_bar_may_be_open=last_bar_may_be_open,
            )
            if (
                extension is not None
                and extension["lifecycle"]["structural_status"] == "active"
            ):
                extensions.append(extension)

    endpoint_broken_leg_ids = sorted(
        leg["leg_id"]
        for leg in active_confirmed
        if leg["lifecycle"]["continuation_T_reached_at"] is not None
    )
    unconsumed_base = [
        leg
        for leg in [*active_base_confirmed, *extensions]
        if leg["lifecycle"]["continuation_T_reached_at"] is None
    ]
    confirmed_base, consumed_base_ids = _retain_farthest_target_per_origin(
        unconsumed_base
    )
    unconsumed_weekly_trend = [
        leg
        for leg in active_weekly_trend_confirmed
        if leg["lifecycle"]["continuation_T_reached_at"] is None
    ]
    confirmed_weekly_trend, consumed_weekly_trend_ids = (
        _retain_farthest_target_per_origin(unconsumed_weekly_trend)
    )
    confirmed_active = [*confirmed_base, *confirmed_weekly_trend]
    consumed_same_origin_leg_ids = sorted(
        [*consumed_base_ids, *consumed_weekly_trend_ids]
    )

    newest_tactical: dict[str, dict[str, Any]] = {}
    for direction in ("bullish", "bearish"):
        matching = [
            leg
            for leg in confirmed_base
            if leg["direction"] == direction and leg["hierarchy"] == "tactical"
        ]
        if matching:
            newest_tactical[direction] = max(
                matching,
                key=lambda item: item["anchors"]["T"]["index"],
            )

    grouped: dict[tuple[str, float, float], list[dict[str, Any]]] = {}
    for leg in confirmed_active:
        grouped.setdefault(_candidate_pair_key(leg), []).append(leg)

    newest_tactical_pair = {
        direction: _candidate_pair_key(leg)
        for direction, leg in newest_tactical.items()
    }

    candidates: list[dict[str, Any]] = []
    for key, group in grouped.items():
        direction = key[0]
        base_group = [
            item
            for item in group
            if item.get("anchor_method") != _WEEKLY_TREND_ANCHOR_METHOD
        ]
        classification_group = base_group or group
        representative = max(
            classification_group,
            key=lambda item: (
                _HIERARCHY_WEIGHT[item["hierarchy"]],
                _leg_priority(item),
                item["anchors"]["T"]["index"],
            ),
        )
        hierarchies = sorted(
            {item["hierarchy"] for item in classification_group},
            key=lambda item: _HIERARCHY_WEIGHT[item],
        )
        roles: list[str] = []
        strict_representative = max(
            (item for item in group if item.get("anchor_method") is None),
            key=lambda item: (
                _HIERARCHY_WEIGHT[item["hierarchy"]],
                _leg_priority(item),
                item["anchors"]["T"]["index"],
            ),
            default=None,
        )
        nested_representative = max(
            (
                item
                for item in group
                if item.get("anchor_method") == _WEEKLY_INTERNAL_ANCHOR_METHOD
            ),
            key=lambda item: (
                item["anchors"]["T"]["index"],
                item["anchors"]["S"]["index"],
                _leg_priority(item),
            ),
            default=None,
        )
        weekly_trend_representative = max(
            (
                item
                for item in group
                if item.get("anchor_method") == _WEEKLY_TREND_ANCHOR_METHOD
            ),
            key=lambda item: (
                _HIERARCHY_WEIGHT[item["hierarchy"]],
                item["anchors"]["T"]["index"],
                _leg_priority(item),
            ),
            default=None,
        )
        contains_strict_source = any(
            item.get("anchor_method") is None for item in group
        )
        contains_nested_source = any(
            item.get("anchor_method") == _WEEKLY_INTERNAL_ANCHOR_METHOD
            for item in group
        )
        contains_weekly_trend_source = any(
            item.get("anchor_method") == _WEEKLY_TREND_ANCHOR_METHOD
            for item in group
        )
        weekly_trend_validation = _weekly_trend_pair_validation(
            direction,
            representative["anchors"],
            weekly_trend_pivots,
        )
        trend_evidence = _candidate_role_evidence(
            weekly_trend_representative or representative,
            validation=weekly_trend_validation,
        )
        if weekly_trend_validation is None:
            trend_evidence = None
        elif trend_evidence is not None:
            trend_evidence["anchor_method"] = _WEEKLY_TREND_ANCHOR_METHOD
        role_evidence = {
            "macro": _candidate_role_evidence(strict_representative),
            "trend": trend_evidence,
            "internal": _candidate_role_evidence(nested_representative),
        }
        start_kind = "low" if direction == "bullish" else "high"
        target_kind = "high" if direction == "bullish" else "low"
        strict_endpoint_pair = contains_strict_source or (
            any(
                pivot.kind == start_kind
                and pivot.index == representative["anchors"]["S"]["index"]
                and round(pivot.price, 6)
                == round(representative["anchors"]["S"]["price"], 6)
                for pivot in result.pivots
            )
            and any(
                pivot.kind == target_kind
                and pivot.index == representative["anchors"]["T"]["index"]
                and round(pivot.price, 6)
                == round(representative["anchors"]["T"]["price"], 6)
                for pivot in result.pivots
            )
        )
        if key == newest_tactical_pair.get(direction):
            roles.append("recent_continuation")
        if nested_representative is not None:
            roles.append("close_confirmed_internal")
        if weekly_trend_validation is not None:
            roles.append("two_by_two_weekly_trend")
        if "primary" in hierarchies:
            roles.append("bos_origin")
        if "macro" in hierarchies:
            roles.append("regime_origin")
        if any(item.get("external_ancestry_fallback") for item in classification_group):
            roles.append("external_ancestry")
        if not roles or key != newest_tactical_pair.get(direction):
            roles.append("structural_alternate")
        score, breakdown, reasons = _candidate_score(
            representative,
            roles,
            hierarchies,
            bars,
        )
        candidate_id = (
            f"{result.timeframe}-{direction}-anchor-"
            f"{representative['anchors']['S']['index']}-"
            f"{representative['anchors']['T']['index']}"
        )
        candidates.append(
            {
                "candidate_id": candidate_id,
                "representative_leg_id": representative["leg_id"],
                "timeframe": result.timeframe,
                "direction": direction,
                "status": representative["status"],
                "hierarchy": representative["hierarchy"],
                "component_count": representative["component_count"],
                "candidate_class": _candidate_class(roles),
                "roles": roles,
                "hierarchies": hierarchies,
                "scopes": _candidate_scopes(roles, hierarchies),
                "scope_ranks": {
                    "tactical": None,
                    "structural": None,
                    "macro": None,
                },
                "scope_selection": {
                    "tactical": "not-applicable",
                    "structural": "not-applicable",
                    "macro": "not-applicable",
                },
                "rank": None,
                "selection": "eligible",
                "structural_score_0_100": score,
                "execution_quality_0_100": round(
                    100.0
                    * _FRESHNESS_SCORE[representative["lifecycle"]["zone_status"]],
                    4,
                ),
                "score_breakdown": breakdown,
                "reason_codes": reasons,
                "anchors": representative["anchors"],
                "zones": representative["zones"],
                "reference_levels": representative["reference_levels"],
                "current_observation": representative["current_observation"],
                "lifecycle": representative["lifecycle"],
                "source_leg_ids": sorted({item["leg_id"] for item in group}),
                "anchor_method": representative.get("anchor_method"),
                "validation": representative.get("validation"),
                "contains_strict_source": contains_strict_source,
                "contains_nested_source": contains_nested_source,
                "contains_base_source": bool(base_group),
                "contains_weekly_trend_source": contains_weekly_trend_source,
                "weekly_trend_endpoint_pair": weekly_trend_validation is not None,
                "weekly_trend_validation": weekly_trend_validation,
                "strict_endpoint_pair": strict_endpoint_pair,
                "weekly_scope_roles": [],
                "role_evidence": role_evidence,
            }
        )

    current_price = bars[-1].close
    for candidate in candidates:
        candidate["decision_relevance"] = _decision_relevance(
            candidate, current_price
        )

    direction_summaries: dict[str, Any] = {}
    for direction in ("bullish", "bearish"):
        ranked = sorted(
            (item for item in candidates if item["direction"] == direction),
            key=lambda item: (
                -item["structural_score_0_100"],
                -item["anchors"]["T"]["index"],
                item["candidate_id"],
            ),
        )
        if not ranked:
            direction_summaries[direction] = {
                "primary_candidate_id": None,
                "alternate_candidate_ids": [],
                "ambiguous": False,
                "top_score_gap": None,
                "structural_quality": {
                    "primary_candidate_id": None,
                    "ordered_candidate_ids": [],
                },
                "decision_relevance": {
                    "nearest_candidate_id": None,
                    "ordered_candidate_ids": [],
                },
                "scopes": {
                    scope: {
                        "primary_candidate_id": None,
                        "alternate_candidate_ids": [],
                    }
                    for scope in ("tactical", "structural", "macro")
                },
            }
            continue
        for rank, candidate in enumerate(ranked, 1):
            candidate["rank"] = rank
        decision_ranked = sorted(
            ranked,
            key=lambda item: (
                not item["decision_relevance"]["correctly_positioned"],
                item["decision_relevance"]["distance"],
                -item["structural_score_0_100"],
                item["candidate_id"],
            ),
        )
        for decision_rank, candidate in enumerate(decision_ranked, 1):
            candidate["decision_relevance"]["rank"] = decision_rank

        top_score = ranked[0]["structural_score_0_100"]
        nearest_active = next(
            (
                item
                for item in decision_ranked
                if item["decision_relevance"]["correctly_positioned"]
            ),
            None,
        )
        mandatory_ids = {ranked[0]["candidate_id"]}
        if nearest_active is not None:
            mandatory_ids.add(nearest_active["candidate_id"])
        scope_alternate_ids: set[str] = set()
        scope_summaries: dict[str, Any] = {}
        for scope in ("tactical", "structural", "macro"):
            scope_ranked = sorted(
                (
                    item
                    for item in ranked
                    if scope in item["scopes"] and item["contains_base_source"]
                ),
                key=lambda item: _scope_rank_key(item, scope),
            )
            for scope_rank, candidate in enumerate(scope_ranked, 1):
                candidate["scope_ranks"][scope] = scope_rank
                candidate["scope_selection"][scope] = "eligible"
            if not scope_ranked:
                scope_summaries[scope] = {
                    "primary_candidate_id": None,
                    "alternate_candidate_ids": [],
                }
                continue
            scope_primary = scope_ranked[0]
            scope_primary["scope_selection"][scope] = "primary"
            mandatory_ids.add(scope_primary["candidate_id"])
            if result.timeframe == "1W" and scope == "tactical":
                protected_internal = [
                    item
                    for item in scope_ranked[1:]
                    if item.get("anchor_method")
                    == _WEEKLY_INTERNAL_ANCHOR_METHOD
                    and item["structural_score_0_100"]
                    >= scope_primary["structural_score_0_100"]
                    - _ANCHOR_ROLE_RETENTION_MARGIN
                ][:2]
                strict_internal = next(
                    (
                        item
                        for item in scope_ranked[1:]
                        if item.get("anchor_method") is None
                        and item["structural_score_0_100"]
                        >= scope_primary["structural_score_0_100"]
                        - _ANCHOR_ROLE_RETENTION_MARGIN
                    ),
                    None,
                )
                scope_alternates = [
                    *protected_internal,
                    *([strict_internal] if strict_internal is not None else []),
                ]
            else:
                scope_alternates = [
                    item
                    for item in scope_ranked[1:]
                    if item["structural_score_0_100"]
                    >= scope_primary["structural_score_0_100"]
                    - _ANCHOR_AMBIGUITY_MARGIN
                ][:1]
            for candidate in scope_alternates:
                candidate["scope_selection"][scope] = "alternate"
                scope_alternate_ids.add(candidate["candidate_id"])
            scope_summaries[scope] = {
                "primary_candidate_id": scope_primary["candidate_id"],
                "alternate_candidate_ids": [
                    item["candidate_id"] for item in scope_alternates
                ],
            }

        if result.timeframe == "1W":
            macro_candidate_id = scope_summaries["structural"][
                "primary_candidate_id"
            ]
            macro_candidate = next(
                (
                    candidate
                    for candidate in ranked
                    if candidate["candidate_id"] == macro_candidate_id
                ),
                None,
            )
            if (
                macro_candidate is not None
                and macro_candidate["role_evidence"]["macro"] is not None
            ):
                macro_candidate["weekly_scope_roles"].append("macro")
                mandatory_ids.add(macro_candidate["candidate_id"])

            internal_controller = weekly_internal_controllers[direction]

            def matches_internal_controller(candidate: dict[str, Any]) -> bool:
                if internal_controller is None:
                    return False
                return (
                    candidate["anchors"]["S"]["index"]
                    == internal_controller["anchors"]["S"]["index"]
                    and candidate["anchors"]["T"]["index"]
                    == internal_controller["anchors"]["T"]["index"]
                    and round(candidate["anchors"]["S"]["price"], 6)
                    == round(internal_controller["anchors"]["S"]["price"], 6)
                    and round(candidate["anchors"]["T"]["price"], 6)
                    == round(internal_controller["anchors"]["T"]["price"], 6)
                )

            trend_pool = [
                candidate
                for candidate in ranked
                if candidate["candidate_id"] != macro_candidate_id
                and candidate["weekly_trend_endpoint_pair"]
                and (
                    macro_candidate is None
                    or candidate["anchors"]["S"]["index"]
                    > macro_candidate["anchors"]["S"]["index"]
                )
            ]
            def select_weekly_trend(
                eligible: list[dict[str, Any]],
            ) -> dict[str, Any] | None:
                families: dict[tuple[int, float], list[dict[str, Any]]] = {}
                for candidate in eligible:
                    target = candidate["anchors"]["T"]
                    families.setdefault(
                        (target["index"], round(target["price"], 6)),
                        [],
                    ).append(candidate)
                governing = max(
                    families.values(),
                    key=lambda family: (
                        any(
                            hierarchy in {"primary", "macro"}
                            for candidate in family
                            for hierarchy in candidate["hierarchies"]
                        ),
                        family[0]["anchors"]["T"]["index"],
                        max(
                            candidate["structural_score_0_100"]
                            for candidate in family
                        ),
                        (
                            family[0]["anchors"]["T"]["price"]
                            if direction == "bullish"
                            else -family[0]["anchors"]["T"]["price"]
                        ),
                    ),
                    default=[],
                )
                return max(
                    governing,
                    key=lambda candidate: (
                        candidate["anchors"]["S"]["index"],
                        candidate["structural_score_0_100"],
                    ),
                    default=None,
                )

            trend_candidate = select_weekly_trend(trend_pool)
            distinct_trend_pool = [
                candidate
                for candidate in trend_pool
                if not matches_internal_controller(candidate)
            ]
            if (
                trend_candidate is not None
                and matches_internal_controller(trend_candidate)
                and distinct_trend_pool
            ):
                trend_candidate = select_weekly_trend(distinct_trend_pool)
            if trend_candidate is not None:
                trend_candidate["weekly_scope_roles"].append("trend")
                mandatory_ids.add(trend_candidate["candidate_id"])

            internal_candidate = None
            if (
                internal_controller is not None
                and internal_controller["lifecycle"].get(
                    "market_structure_status", "active"
                )
                == "active"
            ):
                internal_candidate = next(
                    (
                        candidate
                        for candidate in ranked
                        if candidate["role_evidence"]["internal"] is not None
                        and candidate["anchors"]["S"]["index"]
                        == internal_controller["anchors"]["S"]["index"]
                        and candidate["anchors"]["T"]["index"]
                        == internal_controller["anchors"]["T"]["index"]
                        and round(candidate["anchors"]["S"]["price"], 6)
                        == round(
                            internal_controller["anchors"]["S"]["price"], 6
                        )
                        and round(candidate["anchors"]["T"]["price"], 6)
                        == round(
                            internal_controller["anchors"]["T"]["price"], 6
                        )
                    ),
                    None,
                )
            if internal_candidate is not None:
                if (
                    trend_candidate is None
                    or internal_candidate["candidate_id"]
                    != trend_candidate["candidate_id"]
                ):
                    internal_candidate["weekly_scope_roles"].append("internal")
                    mandatory_ids.add(internal_candidate["candidate_id"])

        retained_ids = set(mandatory_ids)
        for candidate in ranked:
            if len(retained_ids) >= _MAX_RETAINED_CANDIDATES_PER_DIRECTION:
                break
            if candidate["candidate_id"] in scope_alternate_ids:
                retained_ids.add(candidate["candidate_id"])
        retained = [item for item in ranked if item["candidate_id"] in retained_ids]
        for candidate in ranked:
            if len(retained) >= _MAX_RETAINED_CANDIDATES_PER_DIRECTION:
                break
            if (
                candidate["candidate_id"] not in retained_ids
                and candidate["structural_score_0_100"]
                >= top_score - _ANCHOR_AMBIGUITY_MARGIN
            ):
                retained.append(candidate)
                retained_ids.add(candidate["candidate_id"])
        for summary in scope_summaries.values():
            summary["alternate_candidate_ids"] = [
                candidate_id
                for candidate_id in summary["alternate_candidate_ids"]
                if candidate_id in retained_ids
            ]
        for candidate in ranked:
            if candidate["candidate_id"] in retained_ids:
                continue
            for scope, selection in candidate["scope_selection"].items():
                if selection == "alternate":
                    candidate["scope_selection"][scope] = "eligible"
        retained.sort(key=lambda item: item["rank"])
        retained_ids = {item["candidate_id"] for item in retained}
        ranked[0]["selection"] = "primary"
        for candidate in ranked[1:]:
            if candidate["candidate_id"] in retained_ids:
                candidate["selection"] = "alternate"
        score_gap = (
            round(top_score - ranked[1]["structural_score_0_100"], 4)
            if len(ranked) > 1
            else None
        )
        direction_summaries[direction] = {
            "primary_candidate_id": ranked[0]["candidate_id"],
            "alternate_candidate_ids": [
                item["candidate_id"] for item in retained if item["rank"] != 1
            ],
            "ambiguous": score_gap is not None and score_gap <= _ANCHOR_AMBIGUITY_MARGIN,
            "top_score_gap": score_gap,
            "structural_quality": {
                "primary_candidate_id": ranked[0]["candidate_id"],
                "ordered_candidate_ids": [item["candidate_id"] for item in ranked],
            },
            "decision_relevance": {
                "nearest_candidate_id": (
                    None if nearest_active is None else nearest_active["candidate_id"]
                ),
                "ordered_candidate_ids": [
                    item["candidate_id"] for item in decision_ranked
                ],
            },
            "scopes": scope_summaries,
        }

    return {
        "timeframe": result.timeframe,
        "policy": {
            "hard_filters": (
                "confirmed anchors, valid directional geometry, and no "
                "completed source-timeframe close beyond S or skipped "
                "confirmed directional extreme"
            ),
            "ranking": (
                "BOS causality, pivot prominence, displacement, directional "
                "efficiency, hierarchy, freshness, recency, and persistence"
            ),
            "scope_ranking": (
                "tactical, structural, and macro candidates are ranked "
                "independently before active-map retention"
            ),
            "weekly_internal": (
                "one-left/one-right completed-close pivots validate internal "
                "turns; S/T prices remain wick extremes"
                if result.timeframe == "1W"
                else "not-applicable"
            ),
            "weekly_trend": (
                "two-left/two-right wick pivots qualify the trend family; "
                "the latest protected S is retained for its governing T"
                if result.timeframe == "1W"
                else "not-applicable"
            ),
            "decision_relevance": (
                "distance and correct support/resistance side are ranked "
                "separately from structural quality"
            ),
            "ambiguity_margin": _ANCHOR_AMBIGUITY_MARGIN,
            "role_retention_margin": _ANCHOR_ROLE_RETENTION_MARGIN,
            "indicator_boundary": "BX, FVB, and volume never select or move anchors",
        },
        "excluded": {
            "skipped_directional_extreme_leg_ids": sorted(
                skipped_extreme_leg_ids
            ),
            "endpoint_broken_leg_ids": endpoint_broken_leg_ids,
            "consumed_same_origin_leg_ids": consumed_same_origin_leg_ids,
            "market_structure_inactive_leg_ids": inactive_internal_leg_ids,
        },
        "directions": direction_summaries,
        "candidates": sorted(
            candidates,
            key=lambda item: (
                item["direction"],
                item["rank"] if item["rank"] is not None else 10**9,
            ),
        ),
    }


def _strongest_overlaps(group: list[dict[str, Any]]) -> list[dict[str, Any]]:
    endpoints = sorted(
        {
            boundary
            for source in group
            for boundary in (
                source["entry_area"]["lower"],
                source["entry_area"]["upper"],
            )
        }
    )
    segments: list[dict[str, Any]] = []
    peak_count = 1
    for lower, upper in zip(endpoints, endpoints[1:]):
        if upper <= lower:
            continue
        midpoint = (lower + upper) / 2.0
        active = [
            source
            for source in group
            if source["entry_area"]["lower"] <= midpoint
            <= source["entry_area"]["upper"]
        ]
        count = len(active)
        if count < 2:
            continue
        source_ids = tuple(sorted(source["source_id"] for source in active))
        if count > peak_count:
            segments = []
            peak_count = count
        if count == peak_count:
            if (
                segments
                and segments[-1]["source_ids"] == source_ids
                and segments[-1]["upper"] == lower
            ):
                segments[-1]["upper"] = upper
            else:
                segments.append(
                    {
                        "lower": lower,
                        "upper": upper,
                        "source_ids": source_ids,
                    }
                )
    return [
        {
            "range": {"lower": segment["lower"], "upper": segment["upper"]},
            "source_count": peak_count,
            "source_ids": list(segment["source_ids"]),
            "timeframes": sorted(
                {
                    source["timeframe"]
                    for source in group
                    if source["source_id"] in segment["source_ids"]
                }
            ),
        }
        for segment in segments
    ]


def _zone_overlap_segments(group: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not all(
        "smart_money" in source and "institutional" in source
        for source in group
    ):
        return []
    components = [
        {
            "source_id": source["source_id"],
            "zone": zone.get(
                "code",
                "SMZ"
                if zone is source["smart_money"]
                else ("IB" if source.get("direction") == "bullish" else "IS"),
            ),
            "lower": zone["lower"],
            "upper": zone["upper"],
        }
        for source in group
        for zone in (source["smart_money"], source["institutional"])
    ]
    boundaries = sorted(
        {boundary for component in components for boundary in (component["lower"], component["upper"])}
    )
    segments: list[dict[str, Any]] = []
    for lower, upper in zip(boundaries, boundaries[1:]):
        if upper <= lower:
            continue
        midpoint = (lower + upper) / 2.0
        active = [
            component
            for component in components
            if component["lower"] <= midpoint <= component["upper"]
        ]
        source_ids = sorted({component["source_id"] for component in active})
        if len(source_ids) < 2:
            continue
        source_zones = {
            source_id: sorted(
                component["zone"]
                for component in active
                if component["source_id"] == source_id
            )
            for source_id in source_ids
        }
        if (
            segments
            and segments[-1]["source_zones"] == source_zones
            and segments[-1]["range"]["upper"] == lower
        ):
            segments[-1]["range"]["upper"] = upper
        else:
            segments.append(
                {
                    "range": {"lower": lower, "upper": upper},
                    "source_count": len(source_ids),
                    "source_ids": source_ids,
                    "source_zones": source_zones,
                }
            )
    return segments


def _cluster_sources(
    sources: list[dict[str, Any]],
    current_price: float,
    role: str,
) -> list[dict[str, Any]]:
    ordered = sorted(
        sources,
        key=lambda item: (
            item["entry_area"]["lower"],
            item["entry_area"]["upper"],
        ),
    )
    groups: list[list[dict[str, Any]]] = []
    for source in ordered:
        if not groups:
            groups.append([source])
            continue
        group_upper = max(item["entry_area"]["upper"] for item in groups[-1])
        if source["entry_area"]["lower"] <= group_upper:
            groups[-1].append(source)
        else:
            groups.append([source])

    clusters: list[dict[str, Any]] = []
    for group in groups:
        lower = min(item["entry_area"]["lower"] for item in group)
        upper = max(item["entry_area"]["upper"] for item in group)
        overlap_lower = max(item["entry_area"]["lower"] for item in group)
        overlap_upper = min(item["entry_area"]["upper"] for item in group)
        strongest_overlaps = _strongest_overlaps(group)
        zone_overlaps = _zone_overlap_segments(group)
        representative = max(
            group,
            key=lambda item: (item["priority"], -item["distance_from_price"]),
        )
        if current_price < lower:
            relation = "above"
            distance = lower - current_price
        elif current_price > upper:
            relation = "below"
            distance = current_price - upper
        else:
            relation = "at-price"
            distance = 0.0
        source_count = len(group)
        peak_source_count = max(
            (item["source_count"] for item in strongest_overlaps),
            default=1,
        )
        peak_timeframes = {
            timeframe
            for item in strongest_overlaps
            if item["source_count"] == peak_source_count
            for timeframe in item["timeframes"]
        }
        if peak_source_count >= 3 and len(peak_timeframes) >= 2:
            strength = "major"
        elif peak_source_count >= 2:
            strength = "confluence"
        else:
            strength = "single"
        display_ranges = (
            [item["range"] for item in strongest_overlaps]
            if strongest_overlaps
            else [representative["entry_area"]]
        )
        decision_overlap = min(
            zone_overlaps,
            key=lambda item: (
                not (
                    item["range"]["lower"]
                    <= current_price
                    <= item["range"]["upper"]
                ),
                (
                    0.0
                    if item["range"]["lower"]
                    <= current_price
                    <= item["range"]["upper"]
                    else min(
                        abs(current_price - item["range"]["lower"]),
                        abs(current_price - item["range"]["upper"]),
                    )
                ),
                -item["source_count"],
                item["range"]["lower"],
            ),
            default=None,
        )
        clusters.append(
            {
                "role": role,
                "range": {"lower": lower, "upper": upper},
                "display_ranges": display_ranges,
                "exact_overlap": (
                    {"lower": overlap_lower, "upper": overlap_upper}
                    if source_count > 1 and overlap_lower <= overlap_upper
                    else None
                ),
                "strongest_overlaps": strongest_overlaps,
                "zone_overlaps": zone_overlaps,
                "decision_overlap": decision_overlap,
                "relation_to_price": relation,
                "distance_from_price": distance,
                "strength": strength,
                "source_count": source_count,
                "peak_source_count": peak_source_count,
                "timeframes": sorted({item["timeframe"] for item in group}),
                "representative_source_id": representative["source_id"],
                "sources": sorted(
                    group,
                    key=lambda item: (
                        -item["priority"],
                        item["distance_from_price"],
                    ),
                ),
            }
        )
    return sorted(
        clusters,
        key=lambda item: (item["distance_from_price"], item["range"]["lower"]),
    )


def _latest_active_by_direction(
    legs: list[dict[str, Any]],
    *,
    hierarchy: str | None = None,
    anchor_status: str = "confirmed",
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for direction in ("bullish", "bearish"):
        candidates = [
            leg
            for leg in legs
            if leg["direction"] == direction
            and leg["lifecycle"]["structural_status"] == "active"
            and (hierarchy is None or leg["hierarchy"] == hierarchy)
            and leg["lifecycle"]["anchor_status"] == anchor_status
        ]
        if candidates:
            selected.append(
                max(
                    candidates,
                    key=lambda item: (
                        item["anchors"]["T"]["timestamp"],
                        _leg_priority(item),
                    ),
                )
            )
    return selected


def _deduplicate_legs(legs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduplicated: dict[tuple[str, float, float], dict[str, Any]] = {}
    for leg in legs:
        key = (
            leg["direction"],
            round(leg["anchors"]["S"]["price"], 4),
            round(leg["anchors"]["T"]["price"], 4),
        )
        previous = deduplicated.get(key)
        if previous is None or _leg_priority(leg) > _leg_priority(previous):
            deduplicated[key] = leg
    return list(deduplicated.values())


def _deduplicate_sources_across_timeframes(
    sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    deduplicated: dict[tuple[str, float, float], dict[str, Any]] = {}
    for source in sources:
        key = (
            source["direction"],
            round(source["anchors"]["S"]["price"], 4),
            round(source["anchors"]["T"]["price"], 4),
        )
        previous = deduplicated.get(key)
        rank = (
            _TIMEFRAME_WEIGHT.get(source["timeframe"], 0.0),
            source["priority"],
        )
        previous_rank = (
            (
                _TIMEFRAME_WEIGHT.get(previous["timeframe"], 0.0),
                previous["priority"],
            )
            if previous is not None
            else None
        )
        if previous_rank is None or rank > previous_rank:
            deduplicated[key] = source
    return list(deduplicated.values())


_RECENT_REACTION_BARS = {"4H": 120, "1D": 80, "1W": 26, "1M": 12}


def _source_reference(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_id": source["source_id"],
        "timeframe": source["timeframe"],
        "direction": source["direction"],
        "hierarchy": source["hierarchy"],
        "anchors": source["anchors"],
        "entry_area": source["entry_area"],
        "smart_money": source["smart_money"],
        "institutional": source["institutional"],
        "reference_levels": source["reference_levels"],
        "lifecycle": source["lifecycle"],
        "current_observation": source["current_observation"],
        "signal": source["signal"],
        "entry_confirmation": source.get("entry_confirmation"),
        "risk_levels": source["risk_levels"],
    }


def _is_governing_source(source: dict[str, Any]) -> bool:
    return source["hierarchy"] == "macro" or (
        source["timeframe"] in {"1W", "1M"}
        and source["hierarchy"] == "primary"
    )


def _is_recent_expected_reaction(source: dict[str, Any]) -> bool:
    reaction = source["lifecycle"].get("causal_reaction", {})
    if reaction.get("status") not in {
        "defended",
        "rejected",
        "ib-reclaimed",
        "smz-reclaimed",
        "fully-reclaimed",
    }:
        return False
    bars_since = reaction.get("bars_since_expected_direction_exit")
    if bars_since is None:
        return False
    return bars_since <= _RECENT_REACTION_BARS.get(source["timeframe"], 26)


def _cluster_reference(cluster: dict[str, Any]) -> dict[str, Any]:
    governing_source_ids = [
        source["source_id"]
        for source in cluster["sources"]
        if _is_governing_source(source)
    ]
    reacted_sources = [
        _source_reference(source)
        for source in cluster["sources"]
        if _is_recent_expected_reaction(source)
    ]
    return {
        "role": cluster["role"],
        "range": cluster["range"],
        "display_ranges": cluster["display_ranges"],
        "relation_to_price": cluster["relation_to_price"],
        "distance_from_price": cluster["distance_from_price"],
        "strength": cluster["strength"],
        "source_count": cluster["source_count"],
        "peak_source_count": cluster["peak_source_count"],
        "timeframes": cluster["timeframes"],
        "source_ids": [source["source_id"] for source in cluster["sources"]],
        "governing_source_ids": governing_source_ids,
        "recent_reactions": reacted_sources,
    }


def _structure_surface(
    supports: list[dict[str, Any]],
    resistances: list[dict[str, Any]],
) -> dict[str, Any]:
    def references(clusters: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [_cluster_reference(cluster) for cluster in clusters]

    def governing(clusters: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            _cluster_reference(cluster)
            for cluster in clusters
            if cluster["strength"] == "major"
            or any(_is_governing_source(source) for source in cluster["sources"])
        ]

    def recent_reactions(
        clusters: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        reacted = [
            _source_reference(source)
            for cluster in clusters
            for source in cluster["sources"]
            if _is_recent_expected_reaction(source)
        ]
        return sorted(
            reacted,
            key=lambda source: (
                source["lifecycle"]["causal_reaction"][
                    "bars_since_expected_direction_exit"
                ],
                -_TIMEFRAME_WEIGHT.get(source["timeframe"], 0.0),
            ),
        )

    support_references = references(supports)
    resistance_references = references(resistances)
    governing_supports = governing(supports)
    governing_resistances = governing(resistances)
    defended_supports = recent_reactions(supports)
    rejected_resistances = recent_reactions(resistances)
    return {
        "support_ladder": support_references,
        "resistance_ladder": resistance_references,
        "governing_supports": governing_supports,
        "governing_resistances": governing_resistances,
        "recently_defended_supports": defended_supports,
        "recently_rejected_resistances": rejected_resistances,
        "nearest_governing_support": (
            governing_supports[0] if governing_supports else None
        ),
        "nearest_governing_resistance": (
            governing_resistances[0] if governing_resistances else None
        ),
        "most_recent_defended_support": (
            defended_supports[0] if defended_supports else None
        ),
        "most_recent_rejected_resistance": (
            rejected_resistances[0] if rejected_resistances else None
        ),
    }


def _conflicts(
    support_sources: list[dict[str, Any]],
    resistance_sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    for support in support_sources:
        for resistance in resistance_sources:
            lower = max(
                support["entry_area"]["lower"],
                resistance["entry_area"]["lower"],
            )
            upper = min(
                support["entry_area"]["upper"],
                resistance["entry_area"]["upper"],
            )
            if lower <= upper:
                conflicts.append(
                    {
                        "range": {"lower": lower, "upper": upper},
                        "support_source_ids": [support["source_id"]],
                        "resistance_source_ids": [resistance["source_id"]],
                    }
                )
    return conflicts


def _map_sources(
    sources: list[dict[str, Any]],
    current_price: float,
) -> dict[str, Any]:
    support_sources = [
        source for source in sources if source["current_role"] == "support"
    ]
    resistance_sources = [
        source for source in sources if source["current_role"] == "resistance"
    ]
    transitions = [
        source
        for source in sources
        if source["current_role"] not in ("support", "resistance")
    ]
    supports = _cluster_sources(support_sources, current_price, "support")
    resistances = _cluster_sources(
        resistance_sources, current_price, "resistance"
    )
    structure_surface = _structure_surface(supports, resistances)

    def nearest_source(items: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not items:
            return None
        selected = min(
            items,
            key=lambda item: (
                item["distance_from_price"],
                -item["priority"],
                item["source_id"],
            ),
        )
        return {
            "source_id": selected["source_id"],
            "timeframe": selected["timeframe"],
            "entry_area": selected["entry_area"],
            "distance_from_price": selected["distance_from_price"],
            "signal": selected["signal"],
            "risk_levels": selected["risk_levels"],
        }

    return {
        "supports": supports,
        "resistances": resistances,
        "decision_surface": {
            "nearest_support": nearest_source(support_sources),
            "nearest_resistance": nearest_source(resistance_sources),
            "nearest_governing_support": structure_surface[
                "nearest_governing_support"
            ],
            "nearest_governing_resistance": structure_surface[
                "nearest_governing_resistance"
            ],
            "most_recent_defended_support": structure_surface[
                "most_recent_defended_support"
            ],
            "most_recent_rejected_resistance": structure_surface[
                "most_recent_rejected_resistance"
            ],
        },
        "structure_surface": structure_surface,
        "role_transitions": sorted(
            transitions,
            key=lambda item: (item["distance_from_price"], -item["priority"]),
        ),
        "conflicts": _conflicts(support_sources, resistance_sources),
    }


def _structure_layers(
    ranked_candidates: dict[str, Any] | None,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    if ranked_candidates is None:
        return {}
    source_by_id = {source["source_id"]: source for source in sources}
    layers: dict[str, Any] = {}
    for direction in ("bullish", "bearish"):
        direction_summary = ranked_candidates["directions"][direction]
        layers[direction] = {}
        for scope in ("tactical", "structural", "macro"):
            summary = direction_summary["scopes"][scope]
            primary_id = summary["primary_candidate_id"]
            layers[direction][scope] = {
                "primary_source_id": primary_id,
                "primary": (
                    _source_reference(source_by_id[primary_id])
                    if primary_id in source_by_id
                    else None
                ),
                "alternate_source_ids": summary["alternate_candidate_ids"],
                "alternates": [
                    _source_reference(source_by_id[source_id])
                    for source_id in summary["alternate_candidate_ids"]
                    if source_id in source_by_id
                ],
            }
    return layers


def _extension_state(
    timeframe: str,
    tactical_legs: list[dict[str, Any]],
    structural_legs: list[dict[str, Any]],
    ranked_candidates: dict[str, Any] | None,
    *,
    confirmation_right_bars: int,
) -> list[dict[str, Any]]:
    all_legs = [*tactical_legs, *structural_legs]
    if ranked_candidates is None:
        broken_ids = {
            leg["leg_id"]
            for leg in all_legs
            if leg["lifecycle"]["structural_status"] == "active"
            and leg["lifecycle"]["anchor_status"] == "confirmed"
            and leg["lifecycle"].get("continuation_T_reached_at") is not None
        }
    else:
        broken_ids = set(
            ranked_candidates["excluded"].get("endpoint_broken_leg_ids", [])
        )

    states: list[dict[str, Any]] = []
    for direction in ("bullish", "bearish"):
        broken = [
            leg
            for leg in all_legs
            if leg["leg_id"] in broken_ids
            and leg["direction"] == direction
            and leg["hierarchy"] == "tactical"
        ]
        if not broken:
            continue
        developing_exists = any(
            leg["direction"] == direction
            and leg["lifecycle"]["structural_status"] == "active"
            and leg["lifecycle"]["anchor_status"] != "confirmed"
            for leg in all_legs
        )
        if not developing_exists:
            continue
        latest_break = max(
            broken,
            key=lambda leg: leg["lifecycle"]["continuation_T_reached_at"],
        )
        states.append(
            {
                "timeframe": timeframe,
                "direction": direction,
                "scope": "weekly_internal" if timeframe == "1W" else "daily_tactical",
                "state": "extending",
                "confirmed_endpoint_broken_at": latest_break["lifecycle"][
                    "continuation_T_reached_at"
                ],
                "replacement_endpoint": "unconfirmed",
                "replacement_candidate_present": developing_exists,
                "confirmation_right_bars": confirmation_right_bars,
                "numeric_anchor_hidden": True,
            }
        )
    return states


def _build_active_map(
    timeframe: str,
    current_price: float,
    tactical_legs: list[dict[str, Any]],
    structural_legs: list[dict[str, Any]],
    ranked_candidates: dict[str, Any] | None = None,
    *,
    confirmation_right_bars: int = 3,
) -> dict[str, Any]:
    candidate_by_leg_id: dict[str, dict[str, Any]] = {}
    if ranked_candidates is None:
        selected = [*_latest_active_by_direction(tactical_legs)]
        for hierarchy in ("primary", "macro"):
            selected.extend(
                _latest_active_by_direction(structural_legs, hierarchy=hierarchy)
            )
    else:
        retained_candidates = [
            candidate
            for candidate in ranked_candidates["candidates"]
            if candidate["selection"] in {"primary", "alternate"}
        ]
        candidate_by_leg_id = {
            candidate["candidate_id"]: candidate for candidate in retained_candidates
        }
        selected = [
            {
                "leg_id": candidate["candidate_id"],
                "timeframe": candidate["timeframe"],
                "direction": candidate["direction"],
                "status": candidate["status"],
                "hierarchy": candidate["hierarchy"],
                "anchors": candidate["anchors"],
                "zones": candidate["zones"],
                "reference_levels": candidate["reference_levels"],
                "current_observation": candidate["current_observation"],
                "lifecycle": candidate["lifecycle"],
                "anchor_method": candidate.get("anchor_method"),
                "validation": candidate.get("validation"),
            }
            for candidate in retained_candidates
        ]
    active_legs = _deduplicate_legs(selected)
    sources = [
        _active_source(
            leg,
            current_price,
            candidate_by_leg_id.get(leg["leg_id"]),
        )
        for leg in active_legs
    ]
    mapped = _map_sources(sources, current_price)
    structure_layers = _structure_layers(ranked_candidates, sources)

    extension_state = _extension_state(
        timeframe,
        tactical_legs,
        structural_legs,
        ranked_candidates,
        confirmation_right_bars=confirmation_right_bars,
    )
    active_directions = {
        direction
        for direction in ("bullish", "bearish")
        if structure_layers.get(direction, {})
        .get("tactical", {})
        .get("primary")
        is not None
    }
    extension_state = [
        state
        for state in extension_state
        if state["direction"] not in active_directions
    ]

    all_legs = [*tactical_legs, *structural_legs]
    invalidated = sum(
        leg["lifecycle"]["structural_status"] == "invalidated" for leg in all_legs
    )
    provisional = sum(
        leg["lifecycle"]["structural_status"] == "active"
        and leg["lifecycle"]["anchor_status"] != "confirmed"
        for leg in all_legs
    )
    eligible_confirmed = sum(
        leg["lifecycle"]["structural_status"] == "active"
        and leg["lifecycle"]["anchor_status"] == "confirmed"
        for leg in all_legs
    )
    return {
        "timeframe": timeframe,
        "policy": {
            "keeps": (
                "scope primaries, structural-quality primary, nearest decision-relevant candidate, and close alternates per direction"
                if ranked_candidates is not None
                else "latest confirmed active tactical, primary, and macro leg per direction"
            ),
            "hard_excludes": "S invalidation, a continued move beyond T, and a nearer T consumed by a farther confirmed T from the same S",
            "role_transitions": (
                ".826-breached zones stay outside support/resistance until a "
                "completed reclaim; restored zones expose IB, SMZ, and full "
                "reclaim stages separately"
            ),
            "retains_with_warning": "reclaimed and repeatedly tested zones",
            "separates": "unconfirmed endpoint extensions as state-only records without numeric anchors",
            "decision_surface": "nearest active support and resistance are selected by price distance after structural filtering",
        },
        "selected_source_ids": [source["source_id"] for source in sources],
        "selected_anchor_candidate_ids": [
            candidate["candidate_id"]
            for candidate in candidate_by_leg_id.values()
        ],
        "sources": sources,
        "structure_layers": structure_layers,
        **mapped,
        "extension_state": extension_state,
        "excluded_counts": {
            "structurally_invalidated": invalidated,
            "endpoint_broken": (
                0
                if ranked_candidates is None
                else len(
                    ranked_candidates["excluded"].get(
                        "endpoint_broken_leg_ids", []
                    )
                )
            ),
            "consumed_same_origin": (
                0
                if ranked_candidates is None
                else len(
                    ranked_candidates["excluded"].get(
                        "consumed_same_origin_leg_ids", []
                    )
                )
            ),
            "developing_or_provisional": provisional,
            "valid_but_superseded_or_lower_priority": eligible_confirmed
            - len(active_legs),
        },
    }


def _analysis_source_ids(dataset: dict[str, Any]) -> set[str]:
    timeframe = dataset["timeframe"]
    if timeframe == "1W":
        ancestry_ids = {
            source["source_id"]
            for source in dataset["active_map"]["sources"]
            if source.get("anchor_candidate", {}).get("weekly_scope_roles")
        }
        if ancestry_ids:
            return ancestry_ids
        scopes = ("structural", "tactical")
    elif timeframe == "1D":
        scopes = ("tactical",)
    else:
        return set()

    selected: set[str] = set()
    layers = dataset["active_map"]["structure_layers"]
    for direction in ("bullish", "bearish"):
        for scope in scopes:
            scope_layer = layers.get(direction, {}).get(scope, {})
            source_id = scope_layer.get("primary_source_id")
            if source_id is not None:
                selected.add(source_id)
            if timeframe == "1W" and scope == "tactical":
                selected.update(scope_layer.get("alternate_source_ids", []))
    return selected


def _weekly_internal_source_ids(dataset: dict[str, Any]) -> set[str]:
    if dataset["timeframe"] != "1W":
        return set()
    ancestry_ids = {
        source["source_id"]
        for source in dataset["active_map"]["sources"]
        if set(
            source.get("anchor_candidate", {}).get("weekly_scope_roles", [])
        ).intersection({"trend", "internal"})
    }
    if ancestry_ids:
        return ancestry_ids
    selected: set[str] = set()
    layers = dataset["active_map"]["structure_layers"]
    for direction in ("bullish", "bearish"):
        tactical = layers.get(direction, {}).get("tactical", {})
        source_id = tactical.get("primary_source_id")
        if source_id is not None:
            selected.add(source_id)
        selected.update(tactical.get("alternate_source_ids", []))
    return selected


def _same_endpoint_key(source: dict[str, Any]) -> tuple[str, str, int, float]:
    target = source["anchors"]["T"]
    roles = source.get("anchor_candidate", {}).get("weekly_scope_roles", [])
    structural_scope = roles[0] if roles else "legacy-internal"
    return (
        structural_scope,
        source["direction"],
        target["index"],
        round(target["price"], 6),
    )


def _suppress_superseded_internal_sources(
    sources: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Hide older protected starts that terminate at the same endpoint."""

    groups: dict[tuple[str, str, int, float], list[dict[str, Any]]] = {}
    for source in sources:
        groups.setdefault(_same_endpoint_key(source), []).append(source)

    retained_ids: set[str] = set()
    suppressed: list[dict[str, Any]] = []
    for group in groups.values():
        winner = max(
            group,
            key=lambda source: (
                source["anchors"]["S"]["index"],
                str(source["anchors"]["S"].get("confirmed_at", "")),
                source["priority"],
            ),
        )
        retained_ids.add(winner["source_id"])
        for source in group:
            if source["source_id"] == winner["source_id"]:
                continue
            record = _source_reference(source)
            record["weekly_internal_decision_status"] = "suppressed"
            record["suppression"] = {
                "scope": "weekly_internal",
                "reason": "later-protected-start-same-endpoint",
                "superseded_by": winner["source_id"],
                "reactivation_condition": {
                    "rule": "completed-source-timeframe-close-beyond-superseding-S",
                    "timeframe": winner["timeframe"],
                    "relation": (
                        "below" if winner["direction"] == "bullish" else "above"
                    ),
                    "price": winner["anchors"]["S"]["price"],
                },
            }
            suppressed.append(record)

    retained = [
        source for source in sources if source["source_id"] in retained_ids
    ]
    return retained, suppressed


def _macro_decision_usage(
    source: dict[str, Any],
    internal_sources: list[dict[str, Any]],
) -> dict[str, Any]:
    expected_role = "support" if source["direction"] == "bullish" else "resistance"
    intact_internal = any(
        internal["direction"] == source["direction"]
        and internal["current_role"] == expected_role
        for internal in internal_sources
    )
    observation = source["current_observation"]
    current_zone_test = bool(
        observation["bar_overlaps_smz"] or observation["bar_overlaps_ib_is"]
    )
    promoted = source["current_role"] == expected_role and (
        current_zone_test or not intact_internal
    )
    return {
        "tier": "macro_context",
        "decision_eligible": promoted,
        "confluence_eligible": promoted,
        "reason": (
            "current-external-zone-test"
            if current_zone_test
            else (
                "no-intact-same-direction-internal-zone"
                if promoted
                else "intact-internal-structure-governs"
            )
        ),
    }


def _entry_confirmation(
    source: dict[str, Any], daily_dataset: dict[str, Any] | None
) -> dict[str, Any]:
    if daily_dataset is None or source["current_role"] not in {
        "support",
        "resistance",
    }:
        return {"confirmed": False, "reason": "no-active-parent-zone"}

    reaction = source["lifecycle"].get("causal_reaction", {})
    touch_at = reaction.get("latest_touch_at")
    if touch_at is None:
        return {"confirmed": False, "reason": "parent-zone-not-touched"}

    def at_or_after(value: Any, reference: Any) -> bool:
        try:
            return value >= reference
        except TypeError:
            return str(value) >= str(reference)

    structure_events = daily_dataset["completed_structure_events"]
    events = [
        event
        for event in structure_events["breaks_of_structure"]
        if event["direction"] == source["direction"]
        and at_or_after(event["timestamp"], touch_at)
        and at_or_after(event["reaction_pivot"]["timestamp"], touch_at)
    ]
    if not events:
        return {
            "confirmed": False,
            "reason": (
                "waiting-for-confirmed-daily-low-and-break-above-lower-high"
                if source["direction"] == "bullish"
                else "waiting-for-confirmed-daily-high-and-break-below-higher-low"
            ),
            "parent_zone_latest_touch_at": touch_at,
        }

    event = max(events, key=lambda item: item["index"])
    latest_completed_bar = structure_events.get("latest_completed_bar")
    is_current_trigger = (
        latest_completed_bar is not None
        and event["index"] == latest_completed_bar["index"]
    )
    return {
        "confirmed": True,
        "status": (
            "current-trigger" if is_current_trigger else "historical-confirmation"
        ),
        "is_current_trigger": is_current_trigger,
        "signal": (
            "BUY_CONFIRMED"
            if source["direction"] == "bullish"
            else "TRIM_OR_SHORT_CONFIRMED"
        ),
        "triggered_at": event["timestamp"],
        "parent_zone_latest_touch_at": touch_at,
        "reaction_pivot": event["reaction_pivot"],
        "broken_pivot": event["broken_pivot"],
        "confirmation_close": event["close"],
        "confirmation_threshold": event["threshold"],
    }


def _decorate_cross_source(
    source: dict[str, Any], daily_dataset: dict[str, Any] | None
) -> dict[str, Any]:
    decorated = dict(source)
    confirmation = _entry_confirmation(decorated, daily_dataset)
    decorated["entry_confirmation"] = confirmation
    risk_levels = dict(decorated["risk_levels"])
    risk_levels["tactical_stop"] = (
        {
            "price": confirmation["reaction_pivot"]["price"],
            "timeframe": "1D",
            "formed_at": confirmation["reaction_pivot"]["timestamp"],
            "available_after": confirmation["triggered_at"],
        }
        if confirmation["confirmed"]
        else None
    )
    decorated["risk_levels"] = risk_levels
    decorated["signal"] = _source_signal(decorated, confirmation)
    return decorated


def _weekly_role_source_view(
    source: dict[str, Any],
    role: str,
) -> dict[str, Any] | None:
    evidence = (
        source.get("anchor_candidate", {})
        .get("role_evidence", {})
        .get(role)
    )
    if evidence is None:
        return None
    current_price = source.get("current_observation", {}).get(
        "close",
        source["anchors"]["T"]["price"],
    )
    view = _active_source(evidence, current_price)
    view["source_id"] = source["source_id"]
    view["role_evidence_leg_id"] = evidence["leg_id"]
    view["anchor_candidate"] = source["anchor_candidate"]
    return view


def _preferred_weekly_source_view(source: dict[str, Any]) -> dict[str, Any]:
    if source.get("timeframe") != "1W":
        return source
    roles = source.get("anchor_candidate", {}).get("weekly_scope_roles", [])
    for role in ("internal", "trend", "macro"):
        if role in roles:
            view = _weekly_role_source_view(source, role)
            if view is not None:
                return view
    return source


def _analysis_hierarchy(
    datasets: list[dict[str, Any]],
    selected_sources: list[dict[str, Any]],
    weekly_internal_active_ids: set[str] | None = None,
    weekly_internal_suppressed: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    datasets_by_timeframe = {dataset["timeframe"]: dataset for dataset in datasets}
    source_by_id = {source["source_id"]: source for source in selected_sources}
    daily_dataset = datasets_by_timeframe.get("1D")

    def slot(timeframe: str, scope: str) -> dict[str, Any]:
        dataset = datasets_by_timeframe.get(timeframe)
        layers = {} if dataset is None else dataset["active_map"]["structure_layers"]
        return {
            direction: source_by_id.get(
                layers.get(direction, {}).get(scope, {}).get("primary_source_id")
            )
            for direction in ("bullish", "bearish")
        }

    def active_slot(
        timeframe: str,
        scope: str,
        allowed_ids: set[str] | None = None,
    ) -> dict[str, list[dict[str, Any]]]:
        dataset = datasets_by_timeframe.get(timeframe)
        layers = {} if dataset is None else dataset["active_map"]["structure_layers"]
        active: dict[str, list[dict[str, Any]]] = {}
        for direction in ("bullish", "bearish"):
            scope_layer = layers.get(direction, {}).get(scope, {})
            source_ids = [
                scope_layer.get("primary_source_id"),
                *scope_layer.get("alternate_source_ids", []),
            ]
            active[direction] = [
                source_by_id[source_id]
                for source_id in source_ids
                if source_id in source_by_id
                and (allowed_ids is None or source_id in allowed_ids)
            ]
        return active

    weekly_internal_all = active_slot("1W", "tactical")
    weekly_internal_active = active_slot(
        "1W",
        "tactical",
        weekly_internal_active_ids,
    )
    weekly_internal_strict = {
        direction: next(
            (
                strict_view
                for source in weekly_internal_all[direction]
                for strict_view in [
                    _weekly_role_source_view(source, "macro")
                    if source.get("anchor_candidate", {}).get("role_evidence")
                    else source
                ]
                if strict_view is not None
                and strict_view.get("anchor_method") is None
            ),
            None,
        )
        for direction in ("bullish", "bearish")
    }
    weekly_internal_nested = {
        direction: [
            source
            for source in weekly_internal_active[direction]
            if source.get("anchor_method") == _WEEKLY_INTERNAL_ANCHOR_METHOD
        ]
        for direction in ("bullish", "bearish")
    }

    weekly_ancestry: dict[str, dict[str, dict[str, Any] | None]] = {}
    for direction in ("bullish", "bearish"):
        role_sources = {
            role: next(
                (
                    source
                    for source in selected_sources
                    if source.get("timeframe", "1W") == "1W"
                    and source.get("direction") == direction
                    and role
                    in source.get("anchor_candidate", {}).get(
                        "weekly_scope_roles", []
                    )
                ),
                None,
            )
            for role in ("macro", "trend", "internal")
        }
        records: dict[str, dict[str, Any] | None] = {}
        for role in ("macro", "trend", "internal"):
            selected_source = role_sources[role]
            if selected_source is None:
                records[role] = None
                continue
            role_view = _weekly_role_source_view(selected_source, role)
            source = (
                selected_source
                if role_view is None
                else _decorate_cross_source(role_view, daily_dataset)
            )
            parent_role = {
                "macro": None,
                "trend": "macro",
                "internal": "trend",
            }[role]
            parent = None if parent_role is None else role_sources[parent_role]
            record = dict(source)
            record["structure_scope"] = role
            record["parent_source_id"] = (
                None if parent is None else parent["source_id"]
            )
            record["structure_status"] = source["lifecycle"].get(
                "market_structure_status",
                source["lifecycle"]["structural_status"],
            )
            if role == "trend":
                record["role_confirmation"] = source.get("validation")
            record["invalidation_rules"] = {
                "market_structure_invalidation": (
                    "completed weekly close beyond the S validation close"
                    if role == "internal"
                    else "replacement confirmed weekly structure"
                ),
                "market_structure_supersession": (
                    "later confirmed controller in the same role"
                ),
                "fib_origin_invalidation": (
                    "completed weekly close beyond the S wick"
                ),
                "fib_origin_price": source["anchors"]["S"]["price"],
            }
            records[role] = record
        weekly_ancestry[direction] = records

    monthly = datasets_by_timeframe.get("1M")
    return {
        "weekly_structure_ancestry": {
            "definition": (
                "parallel weekly macro (strict), trend (two-left/two-right), "
                "and current internal (one-close-left/right) structures; "
                "wicks define all Fib geometry"
            ),
            **weekly_ancestry,
        },
        "weekly_external": {
            "definition": "confirmed weekly structural/BOS cycle",
            **slot("1W", "structural"),
        },
        "weekly_internal": {
            "definition": (
                "strict context plus a decision-active union retaining the "
                "latest protected start per same-direction endpoint; all Fib "
                "prices use wick extremes"
            ),
            **weekly_internal_strict,
            "nested": weekly_internal_nested,
            "active": weekly_internal_active,
            "suppressed": {
                direction: [
                    source
                    for source in (weekly_internal_suppressed or [])
                    if source["direction"] == direction
                ]
                for direction in ("bullish", "bearish")
            },
        },
        "daily_tactical": {
            "definition": "confirmed daily entry and rejection timing only",
            **slot("1D", "tactical"),
        },
        "monthly_context": {
            "detected_trend": (
                None
                if monthly is None
                else monthly["detected_structure"]["trend"]
            ),
            "fib_zones_actionable_by_default": False,
        },
    }


def build_cross_timeframe_active_map(
    datasets: list[dict[str, Any]],
    current_price: float,
) -> dict[str, Any]:
    daily_dataset = next(
        (dataset for dataset in datasets if dataset["timeframe"] == "1D"), None
    )
    analysis_sources = [
        source
        for dataset in datasets
        for source in dataset["active_map"]["sources"]
        if source["source_id"] in _analysis_source_ids(dataset)
    ]
    decorated_sources = [
        _decorate_cross_source(
            _preferred_weekly_source_view(source),
            daily_dataset,
        )
        for source in analysis_sources
    ]
    weekly_dataset = next(
        (dataset for dataset in datasets if dataset["timeframe"] == "1W"), None
    )
    weekly_internal_ids = (
        set()
        if weekly_dataset is None
        else _weekly_internal_source_ids(weekly_dataset)
    )
    weekly_internal_sources = [
        source
        for source in decorated_sources
        if source["source_id"] in weekly_internal_ids
    ]
    retained_internal, suppressed_internal = (
        _suppress_superseded_internal_sources(weekly_internal_sources)
    )
    retained_internal_ids = {
        source["source_id"] for source in retained_internal
    }
    suppressed_internal_ids = {
        source["source_id"] for source in weekly_internal_sources
        if source["source_id"] not in retained_internal_ids
    }
    hierarchy_sources = decorated_sources
    hierarchy = _analysis_hierarchy(
        datasets,
        hierarchy_sources,
        retained_internal_ids,
        suppressed_internal,
    )

    external_sources = [
        source
        for direction in ("bullish", "bearish")
        for source in [hierarchy["weekly_external"].get(direction)]
        if source is not None
    ]
    external_ids = {source["source_id"] for source in external_sources}
    promoted_external_ids: set[str] = set()
    macro_context: list[dict[str, Any]] = []
    for source in external_sources:
        source["decision_usage"] = _macro_decision_usage(
            source,
            retained_internal,
        )
        if source["decision_usage"]["decision_eligible"]:
            promoted_external_ids.add(source["source_id"])
        macro_context.append(
            _source_reference(source)
            | {"decision_usage": source["decision_usage"]}
        )

    decision_candidates = [
        source
        for source in hierarchy_sources
        if (
            source["source_id"] not in suppressed_internal_ids
            or source["source_id"] in promoted_external_ids
        )
        and (
            source["source_id"] not in external_ids
            or source["source_id"] in retained_internal_ids
            or source["source_id"] in promoted_external_ids
        )
    ]
    sources = _deduplicate_sources_across_timeframes(decision_candidates)
    mapped = _map_sources(sources, current_price)
    return {
        "current_price": current_price,
        "timeframes": sorted(
            {source["timeframe"] for source in hierarchy_sources}
        ),
        "policy": {
            "input": (
                "confirmed strict weekly external, two-left/two-right weekly "
                "trend, close-confirmed weekly internal, and daily tactical sources"
            ),
            "monthly": "direction context only; monthly Fib zones are not actionable by default",
            "weekly_external": (
                "macro context only while an intact same-direction weekly internal "
                "zone governs; promote on an external-zone test or when no intact "
                "internal zone remains"
            ),
            "same_endpoint_supersession": (
                "within weekly internal structure, retain the latest protected S "
                "for one direction and T; keep older starts in diagnostics"
            ),
            "deduplication": "identical direction and S/T anchors count once; retain the highest timeframe",
            "consumed": "a farther confirmed T with the same protected S removes the older leg from action and confluence",
            "extension": "a broken T with no confirmed replacement is state-only and has no numeric provisional anchor",
            "strength": "major requires at least three overlapping sources across at least two timeframes",
            "display": "use strongest overlap ranges instead of the full transitive union when sources overlap",
        },
        "sources": sources,
        "macro_context": {
            "weekly_external": macro_context,
        },
        "suppressed_sources": suppressed_internal,
        "analysis_hierarchy": hierarchy,
        "timeframe_structure_layers": {
            dataset["timeframe"]: dataset["active_map"]["structure_layers"]
            for dataset in datasets
        },
        **mapped,
        "extension_state": [
            state
            for dataset in datasets
            if dataset["timeframe"] in {"1D", "1W"}
            for state in dataset["active_map"]["extension_state"]
        ],
    }


def _completed_structure_events(
    result: DetectionResult,
    bars: list[Any],
    *,
    last_bar_may_be_open: bool | None,
) -> dict[str, Any]:
    completed_limit = len(bars) - 1 if last_bar_may_be_open else len(bars)
    latest_completed_index = completed_limit - 1
    latest_completed_bar = bars[latest_completed_index]
    return {
        "latest_completed_bar": {
            "index": latest_completed_index,
            "timestamp": latest_completed_bar.timestamp,
            "close": latest_completed_bar.close,
        },
        "pivots": [
            {
                "kind": pivot.kind,
                "index": pivot.index,
                "timestamp": pivot.timestamp,
                "price": pivot.price,
                "confirmed_index": pivot.confirmed_index,
                "confirmed_at": pivot.confirmed_at,
            }
            for pivot in result.pivots
            if pivot.confirmed_index < completed_limit
        ],
        "breaks_of_structure": [
            {
                "direction": event.direction,
                "index": event.index,
                "timestamp": event.timestamp,
                "close": event.price,
                "threshold": event.threshold,
                "broken_pivot": {
                    "kind": event.broken_pivot.kind,
                    "timestamp": event.broken_pivot.timestamp,
                    "price": event.broken_pivot.price,
                },
                "reaction_pivot": {
                    "kind": event.anchor_pivot.kind,
                    "timestamp": event.anchor_pivot.timestamp,
                    "price": event.anchor_pivot.price,
                    "confirmed_at": event.anchor_pivot.confirmed_at,
                },
            }
            for event in result.breaks_of_structure
            if event.index < completed_limit
        ],
    }


def build_timeframe_dataset(
    symbol: str,
    timeframe: str,
    bars: list[Any],
    result: DetectionResult,
    recent: int,
    last_bar_may_be_open: bool | None = None,
) -> dict[str, Any]:
    """Build a recommendation-free market-structure datasource record."""

    current = bars[-1]
    confirmed_legs = [leg for leg in result.swing_legs if leg.status == "confirmed"]
    developing_legs = [leg for leg in result.swing_legs if leg.status == "developing"]
    latest_confirmed_ids: set[str] = set()
    for direction in ("bullish", "bearish"):
        matching = [leg for leg in confirmed_legs if leg.direction == direction]
        if matching:
            latest_confirmed_ids.add(matching[-1].id)
    current_developing_id = developing_legs[-1].id if developing_legs else None
    included_legs = {leg.id: leg for leg in result.swing_legs[-recent:]}
    for leg in confirmed_legs:
        if leg.id in latest_confirmed_ids:
            included_legs[leg.id] = leg
    if developing_legs:
        included_legs[developing_legs[-1].id] = developing_legs[-1]
    selected_legs = sorted(
        included_legs.values(), key=lambda leg: (leg.end_index, leg.start_index)
    )
    structural_legs = sorted(
        result.structural_legs, key=lambda leg: (leg.end_index, leg.start_index)
    )

    all_tactical_data = [
        _leg_data(
            leg,
            result,
            current,
            is_latest_confirmed_for_direction=leg.id in latest_confirmed_ids,
            is_current_developing=leg.id == current_developing_id,
            lifecycle=_leg_lifecycle(
                leg,
                bars,
                result.config,
                last_bar_may_be_open=last_bar_may_be_open,
            ),
        )
        for leg in result.swing_legs
    ]
    weekly_internal_data = _weekly_internal_leg_data(
        result,
        bars,
        last_bar_may_be_open=last_bar_may_be_open,
    )
    weekly_trend_data, weekly_trend_pivots = _weekly_trend_leg_data(
        result,
        bars,
        last_bar_may_be_open=last_bar_may_be_open,
    )
    candidate_tactical_data = [*all_tactical_data, *weekly_internal_data]
    tactical_by_id = {item["leg_id"]: item for item in all_tactical_data}
    tactical_data = [tactical_by_id[leg.id] for leg in selected_legs]
    structural_data = [
        _leg_data(
            leg,
            result,
            current,
            is_latest_confirmed_for_direction=False,
            is_current_developing=False,
            lifecycle=_leg_lifecycle(
                leg,
                bars,
                result.config,
                last_bar_may_be_open=last_bar_may_be_open,
            ),
        )
        for leg in structural_legs
    ]
    structural_data.extend(
        _weekly_external_fallback_leg_data(
            result,
            bars,
            structural_data,
            last_bar_may_be_open=last_bar_may_be_open,
        )
    )
    for item in [*candidate_tactical_data, *weekly_trend_data, *structural_data]:
        item["current_observation"]["bar_may_be_open"] = bool(
            last_bar_may_be_open
        )
    anchor_candidates = _build_anchor_candidates(
        result,
        bars,
        candidate_tactical_data,
        structural_data,
        weekly_trend_legs=weekly_trend_data,
        weekly_trend_pivots=weekly_trend_pivots,
        last_bar_may_be_open=last_bar_may_be_open,
    )
    active_map = _build_active_map(
        timeframe,
        current.close,
        candidate_tactical_data,
        structural_data,
        anchor_candidates,
        confirmation_right_bars=result.config.pivot_right,
    )
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "source": {
            "feed": "TradingView",
            "bars": len(bars),
            "first_bar": bars[0].timestamp,
            "last_bar": current.timestamp,
            "last_bar_may_be_open": last_bar_may_be_open,
        },
        "current_bar": {
            "timestamp": current.timestamp,
            "open": current.open,
            "high": current.high,
            "low": current.low,
            "close": current.close,
            "volume": current.volume,
        },
        "detected_structure": {
            "trend": result.current_trend,
            "confirmed_pivots": len(result.pivots),
            "breaks_of_structure": len(result.breaks_of_structure),
            "confirmed_setups": len(result.zones),
            "normalized_swing_legs": len(result.swing_legs),
            "two_by_two_weekly_trend_legs": len(weekly_trend_data),
            "close_confirmed_weekly_internal_legs": len(weekly_internal_data),
            "hierarchical_structural_legs": len(result.structural_legs),
        },
        "completed_structure_events": _completed_structure_events(
            result,
            bars,
            last_bar_may_be_open=last_bar_may_be_open,
        ),
        "configuration": _config_data(result.config),
        "legs": tactical_data,
        "weekly_trend_legs": weekly_trend_data,
        "weekly_internal_legs": weekly_internal_data,
        "structural_legs": structural_data,
        "anchor_candidates": anchor_candidates,
        "active_map": active_map,
    }


def _record(
    symbol: str,
    timeframe: str,
    bars: list[Any],
    result: DetectionResult,
    recent: int,
) -> dict[str, Any]:
    current = bars[-1]
    zones = sorted(result.zones, key=lambda zone: zone.confirmed_index)
    actionable = sorted(
        result.actionable_zones, key=lambda zone: zone.confirmed_index, reverse=True
    )
    selected = actionable[0] if actionable else (zones[-1] if zones else None)
    status_counts = Counter(zone.status for zone in zones)
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "bars": len(bars),
        "first_bar": bars[0].timestamp,
        "last_bar": current.timestamp,
        "current_close": current.close,
        "current_high": current.high,
        "current_low": current.low,
        "current_trend": result.current_trend,
        "pivots": len(result.pivots),
        "breaks_of_structure": len(result.breaks_of_structure),
        "zones": len(zones),
        "actionable_zones": len(actionable),
        "lifecycle_counts": {
            "smart_entries": sum(zone.entry_touched_at is not None for zone in zones),
            "targets": sum(zone.target_reached_at is not None for zone in zones),
            "tight_stops": sum(
                zone.tight_stop_breached_at is not None for zone in zones
            ),
            "institutional_only": sum(
                zone.institutional_touched_at is not None
                and zone.entry_touched_at is None
                for zone in zones
            ),
            "no_smart_entry": sum(zone.entry_touched_at is None for zone in zones),
            "statuses": dict(sorted(status_counts.items())),
        },
        "selected_zone": None if selected is None else _zone_dict(selected),
        "recent_zones": [_zone_dict(zone) for zone in zones[-recent:]],
    }


def _format_number(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}"


def _format_date(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value)


def _datasource_markdown(datasets: list[dict[str, Any]]) -> str:
    lines = [
        "| Symbol | Layer | Direction | Anchor basis | S | T / Fib 0 | SMZ .618–.786 | "
        "IB/IS .786–.826 | Signal | 1D tactical stop | .826 failure | S invalidation |",
        "|---|---|---|---|---:|---:|---|---|---|---:|---:|---:|",
    ]
    extension_lines = [
        "| Symbol | TF | Direction | State | Endpoint | Confirmation |",
        "|---|---:|---|---|---|---|",
    ]
    for symbol in sorted({dataset["symbol"] for dataset in datasets}):
        symbol_datasets = [
            dataset for dataset in datasets if dataset["symbol"] == symbol
        ]
        active_map = build_cross_timeframe_active_map(
            symbol_datasets,
            symbol_datasets[0]["current_bar"]["close"],
        )
        hierarchy = active_map["analysis_hierarchy"]
        source_rows: list[tuple[str, str, dict[str, Any]]] = []
        for layer in ("weekly_external", "weekly_internal"):
            for direction in ("bullish", "bearish"):
                source = hierarchy[layer][direction]
                if source is None:
                    continue
                label = layer.replace("_", " ")
                if layer == "weekly_internal":
                    label += " strict"
                source_rows.append((label, direction, source))
        for direction in ("bullish", "bearish"):
            for index, source in enumerate(
                hierarchy["weekly_internal"]["nested"][direction],
                start=1,
            ):
                source_rows.append(
                    (f"weekly internal nested {index}", direction, source)
                )
        for direction in ("bullish", "bearish"):
            source = hierarchy["daily_tactical"][direction]
            if source is not None:
                source_rows.append(("daily tactical", direction, source))
        for layer, direction, source in source_rows:
            institutional = source["institutional"]
            smz = source["smart_money"]
            signal = source["signal"]["label"]
            if source["signal"]["provisional"]:
                signal += " (open bar)"
            anchor_basis = (
                "weekly close turn; wick S/T"
                if source.get("anchor_method") == _WEEKLY_INTERNAL_ANCHOR_METHOD
                else "strict wick fractal"
            )
            lines.append(
                "| "
                + " | ".join(
                    (
                        symbol,
                        layer,
                        direction,
                        anchor_basis,
                        f"{source['anchors']['S']['price']:.4f}",
                        f"{source['anchors']['T']['price']:.4f}",
                        f"{smz['lower']:.4f}–{smz['upper']:.4f}",
                        f"{institutional['code']} {institutional['lower']:.4f}–{institutional['upper']:.4f}",
                        signal,
                        _format_number(
                            None
                            if source["risk_levels"]["tactical_stop"] is None
                            else source["risk_levels"]["tactical_stop"]["price"]
                        ),
                        f"{source['risk_levels']['zone_failure']['price']:.4f}",
                        f"{source['risk_levels']['structural_invalidation']['price']:.4f}",
                    )
                )
                + " |"
            )
        for state in active_map["extension_state"]:
            extension_lines.append(
                "| "
                + " | ".join(
                    (
                        symbol,
                        state["timeframe"],
                        state["direction"],
                        state["state"],
                        "unconfirmed; numeric anchor hidden",
                        f"wait for {state['confirmation_right_bars']} completed right-side bars",
                    )
                )
                + " |"
            )
    if len(extension_lines) == 2:
        return "\n".join(lines)
    return "\n".join((*lines, "", "Unconfirmed extensions", "", *extension_lines))


def _markdown(records: list[dict[str, Any]]) -> str:
    lines = [
        "| Symbol | TF | As of | Close | Trend | Setup | S | T | Inst. zone | Smart zone | Rec. | Status |",
        "|---|---:|---|---:|---|---|---:|---:|---|---|---|---|",
    ]
    for record in records:
        zone = record["selected_zone"]
        if zone is None:
            setup = start = target = institutional = smart = recommendation = status = "—"
        else:
            setup = (
                f"{zone['direction']} {_format_date(zone['start_at'])}→"
                f"{_format_date(zone['target_at'])}"
            )
            start = _format_number(zone["start_price"])
            target = _format_number(zone["target_price"])
            institutional = "–".join(_format_number(value) for value in zone["institutional_zone"])
            smart = "–".join(_format_number(value) for value in zone["smart_money_zone"])
            recommendation = zone["recommendation"]
            status = zone["status"]
        lines.append(
            "| "
            + " | ".join(
                (
                    record["symbol"],
                    record["timeframe"],
                    _format_date(record["last_bar"]),
                    _format_number(record["current_close"]),
                    record["current_trend"] or "—",
                    setup,
                    str(start),
                    str(target),
                    str(institutional),
                    str(smart),
                    recommendation,
                    status,
                )
            )
            + " |"
        )
    return "\n".join(lines)


def _decision_markdown(decisions: list[MultiTimeframeDecision]) -> str:
    lines = [
        "| Symbol | Execution | Context | Decision | Direction | Tight stop | Structure | Target | Reasons |",
        "|---|---:|---|---|---|---:|---:|---:|---|",
    ]
    for decision in decisions:
        lines.append(
            "| "
            + " | ".join(
                (
                    decision.symbol or "—",
                    decision.execution_timeframe,
                    ", ".join(decision.context_timeframes) or "—",
                    decision.recommendation,
                    decision.direction or "—",
                    _format_number(decision.tight_stop),
                    _format_number(decision.structural_invalidation),
                    _format_number(decision.target),
                    ", ".join(decision.reason_codes),
                )
            )
            + " |"
        )
    return "\n".join(lines)


def _ladder_markdown(ladders: list[SupportResistanceLadder]) -> str:
    lines = [
        "| Symbol | Side | Relation | Range | Strength | Score | Distance | TFs | Layers |",
        "|---|---|---|---:|---|---:|---:|---|---|",
    ]
    for ladder in ladders:
        for band in (*ladder.resistances, *ladder.supports):
            lines.append(
                "| "
                + " | ".join(
                    (
                        ladder.symbol or "—",
                        band.role,
                        band.relation,
                        f"{band.lower:.2f}–{band.upper:.2f}",
                        band.strength,
                        f"{band.score:.2f}",
                        f"{band.distance_percent:.2f}%",
                        ", ".join(band.timeframes),
                        ", ".join(band.layers),
                    )
                )
                + " |"
            )
    return "\n".join(lines)


def _targets_markdown(ladders: list[SupportResistanceLadder]) -> str:
    lines = [
        "| Symbol | Side | Target | Strength | Score | Distance | TFs |",
        "|---|---|---:|---|---:|---:|---|",
    ]
    for ladder in ladders:
        for target in (*ladder.downside_targets, *ladder.upside_targets):
            lines.append(
                "| "
                + " | ".join(
                    (
                        ladder.symbol or "—",
                        target.side,
                        f"{target.price:.2f}",
                        target.strength,
                        f"{target.score:.2f}",
                        f"{target.distance_percent:.2f}%",
                        ", ".join(target.timeframes),
                    )
                )
                + " |"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbols", nargs="+", help="ticker or exchange-qualified ticker")
    parser.add_argument("--timeframes", nargs="+", default=["1D", "1W"])
    parser.add_argument("--count", type=int, default=2500)
    parser.add_argument("--exchange", default="BATS")
    parser.add_argument("--adjustment", choices=("splits", "dividends"), default="splits")
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--recent", type=int, default=5)
    parser.add_argument("--pivot-left", type=int, default=3)
    parser.add_argument("--pivot-right", type=int, default=3)
    parser.add_argument("--atr-length", type=int, default=14)
    parser.add_argument("--minimum-swing-atr", type=float, default=1.5)
    parser.add_argument("--bos-atr-buffer", type=float, default=0.1)
    parser.add_argument("--client-dir", type=Path, default=DEFAULT_CLIENT_DIR)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--include-analysis",
        action="store_true",
        help="append recommendation and ranked-ladder output to the datasource",
    )
    args = parser.parse_args()

    config = FibZoneConfig(
        pivot_left=args.pivot_left,
        pivot_right=args.pivot_right,
        atr_length=args.atr_length,
        minimum_swing_atr=args.minimum_swing_atr,
        bos_atr_buffer=args.bos_atr_buffer,
    )
    fetch_history = _load_fetch_history(args.client_dir)
    datasets: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    results_by_symbol: dict[str, dict[str, DetectionResult]] = {}
    prices_by_symbol: dict[str, dict[str, float]] = {}
    for symbol in args.symbols:
        for timeframe in args.timeframes:
            history = fetch_history(
                symbol,
                timeframe,
                count=args.count,
                exchange=args.exchange,
                adjustment=args.adjustment,
            )
            bars = list(history.bars)
            if args.as_of is not None:
                bars = [
                    bar
                    for bar in bars
                    if (_date_value(bar.timestamp) or date.max) <= args.as_of
                ]
            if not bars:
                raise RuntimeError(f"no {symbol} {timeframe} bars remain after --as-of")
            result = detect_fib_zones(
                bars,
                timeframe=timeframe,
                symbol=history.symbol,
                config=config,
            )
            datasets.append(
                build_timeframe_dataset(
                    history.symbol,
                    timeframe,
                    bars,
                    result,
                    args.recent,
                    last_bar_may_be_open=(
                        False
                        if args.as_of is not None
                        else last_bar_may_be_open(bars[-1].timestamp, timeframe)
                    ),
                )
            )
            if args.include_analysis:
                records.append(
                    _record(history.symbol, timeframe, bars, result, args.recent)
                )
            results_by_symbol.setdefault(history.symbol, {})[timeframe] = result
            prices_by_symbol.setdefault(history.symbol, {})[timeframe] = bars[-1].close

    decisions: list[MultiTimeframeDecision] = []
    if args.include_analysis and len(args.timeframes) > 1:
        execution_timeframe = args.timeframes[0]
        for symbol, timeframe_results in results_by_symbol.items():
            execution = timeframe_results.get(execution_timeframe)
            if execution is None:
                continue
            contexts = [
                timeframe_results[timeframe]
                for timeframe in args.timeframes[1:]
                if timeframe in timeframe_results
            ]
            decisions.append(combine_timeframes(execution, contexts))

    ladders: list[SupportResistanceLadder] = []
    if args.include_analysis:
        for symbol, timeframe_results in results_by_symbol.items():
            ordered_results = [
                timeframe_results[timeframe]
                for timeframe in args.timeframes
                if timeframe in timeframe_results
            ]
            price = prices_by_symbol[symbol][args.timeframes[0]]
            ladders.append(build_support_resistance_ladder(ordered_results, price))

    if args.json:
        output: dict[str, Any] = {
            "parameters": {
                "timeframes": args.timeframes,
                "count": args.count,
                "as_of": args.as_of,
                "adjustment": args.adjustment,
                "config": _config_data(config),
            },
            "timeframe_data": datasets,
        }
        for symbol in {dataset["symbol"] for dataset in datasets}:
            symbol_datasets = [
                dataset for dataset in datasets if dataset["symbol"] == symbol
            ]
            if symbol_datasets:
                output.setdefault("cross_timeframe_active_maps", {})[symbol] = (
                    build_cross_timeframe_active_map(
                        symbol_datasets,
                        symbol_datasets[0]["current_bar"]["close"],
                    )
                )
        if args.include_analysis:
            output["analysis"] = {
                "timeframes": records,
                "decisions": [asdict(decision) for decision in decisions],
                "support_resistance_ladders": [
                    asdict(ladder) for ladder in ladders
                ],
            }
        print(
            json.dumps(
                output,
                default=str,
                indent=2,
                allow_nan=False,
            )
        )
    else:
        print(_datasource_markdown(datasets))
        if args.include_analysis:
            print("\nOptional analysis\n")
            print(_markdown(records))
            if decisions:
                print("\nMulti-timeframe decisions\n")
                print(_decision_markdown(decisions))
            print("\nRanked support/resistance ladder\n")
            print(_ladder_markdown(ladders))
            print("\nActive-setup targets\n")
            print(_targets_markdown(ladders))


if __name__ == "__main__":
    main()
