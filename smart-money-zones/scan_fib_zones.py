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
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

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
    values["ib_is_start"] = values.pop("institutional_start")
    values["smz_start"] = values.pop("smart_money_start")
    values["smz_end"] = values.pop("smart_money_end")
    return values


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
    if _bar_overlaps_zone(current_bar, zone.smart_money_zone):
        return "current-bar-overlaps-smz"
    if _bar_overlaps_zone(current_bar, zone.institutional_zone):
        return "current-bar-overlaps-institutional"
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
            (config.institutional_start, "ib_is_outer_boundary"),
            (config.smart_money_start, "ib_is_smz_boundary"),
            (config.smart_money_end, "smz_outer_boundary_optimal_trade_entry"),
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
                "ratios": [config.institutional_start, config.smart_money_start],
                "lower": zone.institutional_zone[0],
                "upper": zone.institutional_zone[1],
            },
            "smart_money": {
                "code": "SMZ",
                "ratios": [config.smart_money_start, config.smart_money_end],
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
            "institutional_touched_at": zone.institutional_touched_at,
            "smz_touched_at": zone.entry_touched_at,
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
    p618 = fib_price(leg.start_price, leg.end_price, config.institutional_start)
    p826 = fib_price(leg.start_price, leg.end_price, config.smart_money_end)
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

    invalidated_at = None
    first_deep_breached_at = None
    latest_deep_breached_at = None
    first_reclaimed_at = None
    latest_reclaimed_at = None
    continuation_at = None
    touched_at = None
    touch_count = 0
    overlap_bar_count = 0
    prior_bar_overlapped = False
    breach_is_unreclaimed = False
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
            reclaimed = bar.close > p618
        else:
            invalidated = bar.close > leg.start_price
            deep_breached = bar.close > p826
            continued = bar.close < leg.end_price
            reclaimed = bar.close < p618
        if invalidated and invalidated_at is None:
            invalidated_at = bar.timestamp
        if deep_breached and not breach_is_unreclaimed:
            if first_deep_breached_at is None:
                first_deep_breached_at = bar.timestamp
            latest_deep_breached_at = bar.timestamp
            breach_is_unreclaimed = True
        elif breach_is_unreclaimed and reclaimed:
            if first_reclaimed_at is None:
                first_reclaimed_at = bar.timestamp
            latest_reclaimed_at = bar.timestamp
            breach_is_unreclaimed = False
        if continued and continuation_at is None:
            continuation_at = bar.timestamp

    if invalidated_at is not None:
        structural_status = "invalidated"
    else:
        structural_status = "active"
    if invalidated_at is not None:
        zone_status = "invalidated"
    elif breach_is_unreclaimed:
        zone_status = "deep-breached"
    elif latest_reclaimed_at is not None:
        zone_status = "reclaimed"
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
    return {
        "structural_status": structural_status,
        "zone_status": zone_status,
        "anchor_status": anchor_status,
        "entry_area_first_touched_at": touched_at,
        "entry_area_touch_count": touch_count,
        "entry_area_overlap_bar_count": overlap_bar_count,
        "fib_0_826_breached_at": first_deep_breached_at,
        "latest_fib_0_826_breach_at": latest_deep_breached_at,
        "reclaimed_0_618_at": first_reclaimed_at,
        "latest_reclaim_0_618_at": latest_reclaimed_at,
        "continuation_T_reached_at": continuation_at,
        "structure_invalidated_S_at": invalidated_at,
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
            (config.institutional_start, "ib_is_outer_boundary"),
            (config.smart_money_start, "ib_is_smz_boundary"),
            (config.smart_money_end, "smz_outer_boundary_optimal_trade_entry"),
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
                "timestamp": leg.start_at,
                "price": leg.start_price,
                "role": "swing_low" if leg.direction == "bullish" else "swing_high",
                "confirmed_at": leg.start_confirmed_at,
            },
            "T": {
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
                "ratios": [config.smart_money_start, config.smart_money_end],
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
                "ratios": [config.institutional_start, config.smart_money_start],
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
                leg.start_price, leg.end_price, config.smart_money_end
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
    "reclaimed": 1.0,
    "deep-breached": 0.5,
    "invalidated": -100.0,
}
_ANCHOR_STATUS_WEIGHT = {
    "confirmed": 2.0,
    "provisional-confirmation": 1.0,
    "developing": 0.0,
}
_TIMEFRAME_WEIGHT = {"4H": 1.0, "1D": 2.0, "1W": 3.0, "1M": 4.0}


def _leg_priority(leg: dict[str, Any]) -> float:
    lifecycle = leg["lifecycle"]
    return (
        _HIERARCHY_WEIGHT[leg["hierarchy"]]
        + _ZONE_STATUS_WEIGHT[lifecycle["zone_status"]]
        + _ANCHOR_STATUS_WEIGHT[lifecycle["anchor_status"]]
    )


def _active_source(leg: dict[str, Any], current_price: float) -> dict[str, Any]:
    institutional = leg["zones"]["institutional"]
    smart_money = leg["zones"]["smart_money"]
    lower = min(institutional["lower"], smart_money["lower"])
    upper = max(institutional["upper"], smart_money["upper"])
    if current_price < lower:
        distance = lower - current_price
    elif current_price > upper:
        distance = current_price - upper
    else:
        distance = 0.0
    expected_role = "support" if leg["direction"] == "bullish" else "resistance"
    zone_failed = leg["lifecycle"]["zone_status"] == "deep-breached"
    if leg["direction"] == "bullish" and zone_failed:
        current_role = "failed-support-overhead"
    elif leg["direction"] == "bearish" and zone_failed:
        current_role = "reclaimed-resistance-below"
    else:
        current_role = expected_role
    return {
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
    return {
        "supports": _cluster_sources(support_sources, current_price, "support"),
        "resistances": _cluster_sources(
            resistance_sources, current_price, "resistance"
        ),
        "role_transitions": sorted(
            transitions,
            key=lambda item: (item["distance_from_price"], -item["priority"]),
        ),
        "conflicts": _conflicts(support_sources, resistance_sources),
    }


def _build_active_map(
    timeframe: str,
    current_price: float,
    tactical_legs: list[dict[str, Any]],
    structural_legs: list[dict[str, Any]],
) -> dict[str, Any]:
    selected = [*_latest_active_by_direction(tactical_legs)]
    for hierarchy in ("primary", "macro"):
        selected.extend(
            _latest_active_by_direction(structural_legs, hierarchy=hierarchy)
        )
    active_legs = _deduplicate_legs(selected)
    sources = [_active_source(leg, current_price) for leg in active_legs]
    mapped = _map_sources(sources, current_price)

    preview_legs = [
        leg
        for leg in [*tactical_legs, *structural_legs]
        if leg["lifecycle"]["structural_status"] == "active"
        and leg["lifecycle"]["anchor_status"] != "confirmed"
    ]
    selected_previews = [
        item
        for hierarchy in ("tactical", "primary", "macro")
        for direction in ("bullish", "bearish")
        for item in [
            max(
                [
                    leg
                    for leg in preview_legs
                    if leg["direction"] == direction
                    and leg["hierarchy"] == hierarchy
                ],
                key=lambda leg: leg["anchors"]["T"]["timestamp"],
                default=None,
            )
        ]
        if item is not None
    ]
    developing_preview = [
        _active_source(leg, current_price)
        for leg in _deduplicate_legs(selected_previews)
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
            "keeps": "latest confirmed active tactical, primary, and macro leg per direction",
            "hard_excludes": "completed source-timeframe close beyond S",
            "role_transitions": ".826-breached zones stay outside support/resistance until a completed .618 reclaim",
            "retains_with_warning": "reclaimed and repeatedly tested zones",
            "separates": "developing or provisionally confirmed anchors from the confirmed map",
        },
        "selected_source_ids": [source["source_id"] for source in sources],
        "sources": sources,
        **mapped,
        "developing_preview": developing_preview,
        "excluded_counts": {
            "structurally_invalidated": invalidated,
            "developing_or_provisional": provisional,
            "valid_but_superseded_or_lower_priority": eligible_confirmed
            - len(active_legs),
        },
    }


def build_cross_timeframe_active_map(
    datasets: list[dict[str, Any]],
    current_price: float,
) -> dict[str, Any]:
    confirmed_sources = [
        source
        for dataset in datasets
        for source in dataset["active_map"]["sources"]
    ]
    sources = _deduplicate_sources_across_timeframes(confirmed_sources)
    mapped = _map_sources(sources, current_price)
    return {
        "current_price": current_price,
        "timeframes": sorted({source["timeframe"] for source in sources}),
        "policy": {
            "input": "confirmed per-timeframe active-map sources only",
            "deduplication": "identical direction and S/T anchors count once; retain the highest timeframe",
            "strength": "major requires at least three overlapping sources across at least two timeframes",
            "display": "use strongest overlap ranges instead of the full transitive union when sources overlap",
        },
        "sources": sources,
        **mapped,
        "developing_preview": [
            source
            for dataset in datasets
            for source in dataset["active_map"]["developing_preview"]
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
    active_map = _build_active_map(
        timeframe,
        current.close,
        all_tactical_data,
        structural_data,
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
            "hierarchical_structural_legs": len(result.structural_legs),
        },
        "configuration": _config_data(result.config),
        "legs": tactical_data,
        "structural_legs": structural_data,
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
    anchor_lines = [
        "| Symbol | TF | As of | Close | Structure | Leg | Dir. | Status | State | S anchor | T anchor |",
        "|---|---:|---|---:|---|---|---|---|---|---|---|",
    ]
    level_lines = [
        "| Symbol | TF | Leg | Fib 0 | .618 | .786 | .826 OTE | Fib 1 | IB/IS .618–.786 | SMZ .786–.826 | Close vs SMZ |",
        "|---|---:|---|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for dataset in datasets:
        current = dataset["current_bar"]
        legs = dataset["legs"]
        if not legs:
            anchor_lines.append(
                f"| {dataset['symbol']} | {dataset['timeframe']} | "
                f"{_format_date(current['timestamp'])} | {current['close']:.2f} | "
                f"{dataset['detected_structure']['trend'] or '—'} | — | — | — | — | — | — |"
            )
            continue
        for leg in legs:
            start_data = leg["anchors"]["S"]
            target_data = leg["anchors"]["T"]
            start = f"{_format_date(start_data['timestamp'])} @ {start_data['price']:.4f}"
            target = f"{_format_date(target_data['timestamp'])} @ {target_data['price']:.4f}"
            levels = {level["ratio"]: level["price"] for level in leg["fib_levels"]}
            fib0 = f"{levels[0.0]:.4f}"
            p618 = f"{levels[0.618]:.4f}"
            p786 = f"{levels[0.786]:.4f}"
            p826 = f"{levels[0.826]:.4f}"
            fib1 = f"{levels[1.0]:.4f}"
            institutional_data = leg["zones"]["institutional"]
            institutional = (
                f"{institutional_data['code']} "
                f"{institutional_data['lower']:.4f}–{institutional_data['upper']:.4f}"
            )
            smz_data = leg["zones"]["smart_money"]
            smz = f"{smz_data['lower']:.4f}–{smz_data['upper']:.4f}"
            anchor_lines.append(
                "| "
                + " | ".join(
                    (
                        dataset["symbol"],
                        dataset["timeframe"],
                        _format_date(current["timestamp"]),
                        f"{current['close']:.2f}",
                        dataset["detected_structure"]["trend"] or "—",
                        leg["leg_id"],
                        leg["direction"],
                        leg["status"],
                        leg["state"],
                        start,
                        target,
                    )
                )
                + " |"
            )
            level_lines.append(
                "| "
                + " | ".join(
                    (
                        dataset["symbol"],
                        dataset["timeframe"],
                        leg["leg_id"],
                        str(fib0),
                        str(p618),
                        str(p786),
                        str(p826),
                        str(fib1),
                        str(institutional),
                        str(smz),
                        leg["current_observation"]["close_vs_smz"],
                    )
                )
                + " |"
            )
    return "\n".join((*anchor_lines, "", *level_lines))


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
                    last_bar_may_be_open=args.as_of is None,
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
