#!/usr/bin/env python3
"""Collect confirmed Fibonacci market-structure facts for trend-check."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


LOCAL_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = (
    LOCAL_REPOSITORY_ROOT
    if (LOCAL_REPOSITORY_ROOT / "smart-money-zones").exists()
    else Path.home() / "Documents" / "ta-algo"
)
DEFAULT_FIB_DIR = REPOSITORY_ROOT / "smart-money-zones"
DEFAULT_INDICATOR_DIR = REPOSITORY_ROOT / "indicator-decoder"


def _load_modules(fib_dir: Path, indicator_dir: Path) -> dict[str, Any]:
    for directory, required in (
        (fib_dir, "fib_zones.py"),
        (indicator_dir, "tradingview_bats_data.py"),
    ):
        if not (directory / required).exists():
            raise FileNotFoundError(f"missing {required} in {directory}")

    sys.path.insert(0, str(indicator_dir))
    from tradingview_bats_data import fetch_history

    sys.path.insert(0, str(fib_dir))
    from fib_zones import FibZoneConfig, detect_fib_zones
    from scan_fib_zones import (
        build_cross_timeframe_active_map,
        build_timeframe_dataset,
        last_bar_may_be_open,
    )

    return {
        "fetch_history": fetch_history,
        "FibZoneConfig": FibZoneConfig,
        "detect_fib_zones": detect_fib_zones,
        "build_timeframe_dataset": build_timeframe_dataset,
        "build_cross_timeframe_active_map": build_cross_timeframe_active_map,
        "last_bar_may_be_open": last_bar_may_be_open,
    }


def _relation(price: float, lower: float | None, upper: float | None) -> str:
    if lower is None or upper is None:
        return "unavailable"
    if price < lower:
        return "below"
    if price > upper:
        return "above"
    return "inside"


def _fvb_point(point: Any, price: float, *, provisional: bool) -> dict[str, Any]:
    low = point.lower_threshold_boosted
    high = point.upper_threshold_boosted
    band_lower = None if low is None or high is None else min(low, high)
    band_upper = None if low is None or high is None else max(low, high)
    color = {1: "green", -1: "red", 0: "uninitialized"}[point.direction]
    return {
        "timestamp": point.timestamp,
        "provisional": provisional,
        "direction": point.direction,
        "color": color,
        "band": {
            "lower": band_lower,
            "basis": point.basis,
            "upper": band_upper,
            "price_relation": _relation(price, band_lower, band_upper),
        },
        "deviation_levels": {
            "lower_1": point.lower_1,
            "lower_2": point.lower_2,
            "lower_3": point.lower_3,
            "upper_1": point.upper_1,
            "upper_2": point.upper_2,
            "upper_3": point.upper_3,
        },
    }


def _confirmed_and_developing_points(
    points: Sequence[Any], *, last_bar_may_be_open: bool
) -> tuple[Any, Any | None]:
    valid = [point for point in points if point is not None]
    required = 2 if last_bar_may_be_open else 1
    if len(valid) < required:
        raise RuntimeError(f"FVB requires at least {required} populated points")
    if last_bar_may_be_open:
        return valid[-2], valid[-1]
    return valid[-1], None


def _fvb_data(
    modules: dict[str, Any],
    weekly_bars: Sequence[Any],
    monthly_bars: Sequence[Any],
    current_price: float,
    *,
    weekly_last_bar_may_be_open: bool,
    monthly_last_bar_may_be_open: bool,
) -> dict[str, Any]:
    config_type = modules["FairValueBandsConfig"]
    calculate = modules["calculate_tht_simplified"]

    weekly = calculate(
        weekly_bars,
        "1W",
        config_type(length=33, calculation_timeframe="1W"),
        calculation_bars=weekly_bars,
    )
    weekly_confirmed, weekly_developing = _confirmed_and_developing_points(
        weekly.points,
        last_bar_may_be_open=weekly_last_bar_may_be_open,
    )

    monthly_overlay = calculate(
        weekly_bars,
        "1W",
        config_type(length=33, calculation_timeframe="1M"),
        calculation_bars=monthly_bars,
    )
    monthly_overlay_point = next(
        point for point in reversed(monthly_overlay.points) if point is not None
    )

    monthly_native = calculate(
        monthly_bars,
        "1M",
        config_type(length=33, calculation_timeframe="1M"),
        calculation_bars=monthly_bars,
    )
    monthly_confirmed, monthly_developing = _confirmed_and_developing_points(
        monthly_native.points,
        last_bar_may_be_open=monthly_last_bar_may_be_open,
    )

    return {
        "configuration": {
            "basis_source": "OHLC4",
            "smoothing": "SMA",
            "length": 33,
            "threshold_width": 1.0,
            "deviation_width": 1.0,
            "trend_mode": "Cross",
            "up_source": "Low",
            "down_source": "High",
        },
        "weekly_native": {
            "confirmed": _fvb_point(
                weekly_confirmed, current_price, provisional=False
            ),
            "developing": (
                None
                if weekly_developing is None
                else _fvb_point(weekly_developing, current_price, provisional=True)
            ),
        },
        "monthly_configured_on_weekly": {
            "confirmed_monthly_input": True,
            "point": _fvb_point(
                monthly_overlay_point, current_price, provisional=False
            ),
        },
        "monthly_native": {
            "confirmed": _fvb_point(
                monthly_confirmed, current_price, provisional=False
            ),
            "developing": (
                None
                if monthly_developing is None
                else _fvb_point(monthly_developing, current_price, provisional=True)
            ),
        },
    }


def _pressure(state: str | None) -> str:
    return {
        "bright_green": "buyer-pressure-rising",
        "dark_green": "buyer-pressure-weakening",
        "light_red": "seller-pressure-weakening",
        "dark_red": "seller-pressure-rising",
    }.get(state, "unavailable")


def _bx_sample(
    index: int,
    monthly_bars: Sequence[Any],
    result: Any,
    states: Sequence[str | None],
    *,
    provisional: bool,
) -> dict[str, Any]:
    short = result.short[index]
    previous = result.short[index - 1]
    three_back = result.short[index - 3] if len(result.short) >= abs(index - 3) else None
    zero_cross = "none"
    if short is not None and previous is not None:
        if previous <= 0 < short:
            zero_cross = "negative-to-positive"
        elif previous > 0 >= short:
            zero_cross = "positive-to-negative"
    return {
        "timestamp": monthly_bars[index].timestamp,
        "provisional": provisional,
        "close": monthly_bars[index].close,
        "short": short,
        "long": result.long[index],
        "t3": result.t3[index],
        "histogram_state": states[index],
        "pressure": _pressure(states[index]),
        "one_period_change": (
            None if short is None or previous is None else short - previous
        ),
        "three_period_change": (
            None if short is None or three_back is None else short - three_back
        ),
        "zero_cross": zero_cross,
    }


def _bx_data(
    modules: dict[str, Any],
    monthly_bars: Sequence[Any],
    *,
    last_bar_may_be_open: bool,
) -> dict[str, Any]:
    result = modules["calculate_bx"]([bar.close for bar in monthly_bars])
    states = modules["histogram_state"](result.short)
    if len(monthly_bars) < 4:
        raise RuntimeError("BX requires at least four monthly bars")
    return {
        "timeframe": "1M",
        "configuration": {
            "short": [5, 20, 5],
            "long": [20, 5],
            "t3_length": 5,
            "t3_factor": 0.7,
        },
        "confirmed": _bx_sample(
            -2 if last_bar_may_be_open else -1,
            monthly_bars,
            result,
            states,
            provisional=False,
        ),
        "developing": (
            _bx_sample(-1, monthly_bars, result, states, provisional=True)
            if last_bar_may_be_open
            else None
        ),
    }


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _volume_condition(ratio: float) -> str:
    if ratio < 0.8:
        return "low"
    if ratio > 1.2:
        return "high"
    return "normal"


def _volume_data(
    daily_bars: Sequence[Any], *, last_bar_may_be_open: bool
) -> dict[str, Any]:
    if len(daily_bars) < 23:
        raise RuntimeError("volume context requires at least 23 daily bars")

    current = daily_bars[-1] if last_bar_may_be_open else None
    completed_index = -2 if last_bar_may_be_open else -1
    completed = daily_bars[completed_index]
    baseline_end = completed_index
    baseline_start = baseline_end - 20
    baseline = [bar.volume for bar in daily_bars[baseline_start:baseline_end]]
    baseline_mean = _mean(baseline)
    baseline_median = statistics.median(baseline)
    current_ratio = (
        current.volume / baseline_median
        if current is not None and baseline_median
        else None
    )
    completed_ratio = completed.volume / baseline_median if baseline_median else None
    recent_end = None if not last_bar_may_be_open else -1
    recent_start = -4 if recent_end is None else -5
    recent = list(daily_bars[recent_start:recent_end])
    price_change = (recent[-1].close / recent[0].close - 1.0) * 100.0
    volume_change = (recent[-1].volume / recent[0].volume - 1.0) * 100.0
    return {
        "timeframe": "1D",
        "heuristic_thresholds": {
            "low_below_median_ratio": 0.8,
            "high_above_median_ratio": 1.2,
        },
        "baseline_prior_20_completed_days": {
            "mean": baseline_mean,
            "median": baseline_median,
        },
        "latest_completed_day": {
            "timestamp": completed.timestamp,
            "close": completed.close,
            "volume": completed.volume,
            "volume_ratio_to_median": completed_ratio,
            "condition": (
                "unavailable"
                if completed_ratio is None
                else _volume_condition(completed_ratio)
            ),
        },
        "current_day_provisional": (
            None
            if current is None
            else {
                "timestamp": current.timestamp,
                "close": current.close,
                "volume": current.volume,
                "volume_ratio_to_median": current_ratio,
                "condition": (
                    "unavailable"
                    if current_ratio is None
                    else _volume_condition(current_ratio)
                ),
                "warning": "Do not compare an incomplete day without time normalization.",
            }
        ),
        "last_four_completed_days": {
            "price_change_percent": price_change,
            "volume_change_percent": volume_change,
            "price_direction": "rising" if price_change > 0 else "falling",
            "volume_direction": "rising" if volume_change > 0 else "falling",
        },
    }


def _dataset_by_timeframe(
    fib_data: Sequence[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    return {dataset["timeframe"]: dataset for dataset in fib_data}


def _scope_primary(
    dataset: dict[str, Any],
    direction: str | None,
    scopes: Sequence[str],
) -> dict[str, Any] | None:
    if direction is None:
        return None
    layers = dataset["active_map"].get("structure_layers", {}).get(direction, {})
    for scope in scopes:
        source = layers.get(scope, {}).get("primary")
        if source is not None:
            return source
    return None


def _regime_state(
    direction: str | None,
    fvb: dict[str, Any],
    governing_source: dict[str, Any] | None,
    *,
    monthly: bool,
) -> str:
    if direction not in {"bullish", "bearish"}:
        return "transition"
    color = fvb["color"]
    relation = fvb["band"]["price_relation"]
    zone_status = (
        None
        if governing_source is None
        else governing_source["lifecycle"]["zone_status"]
    )
    if direction == "bullish":
        under_pressure = (
            color == "red"
            or (color == "green" and relation == "below")
            or zone_status == "deep-breached"
        )
        if monthly:
            return "bull-under-pressure" if under_pressure else "bull"
        return "bullish-structure-under-pressure" if under_pressure else "bull-trend"
    in_recovery = (
        color == "green"
        or (color == "red" and relation == "above")
        or zone_status == "deep-breached"
    )
    if monthly:
        return "bear-in-recovery" if in_recovery else "bear"
    return "bearish-structure-in-recovery" if in_recovery else "bear-trend"


def _tactical_phase(weekly_direction: str | None, daily_direction: str | None) -> str:
    return {
        ("bullish", "bullish"): "bullish-expansion",
        ("bullish", "bearish"): "bearish-correction",
        ("bearish", "bearish"): "bearish-expansion",
        ("bearish", "bullish"): "relief-bounce",
    }.get((weekly_direction, daily_direction), "transition")


def _governing_reaction(
    sources: Sequence[dict[str, Any]],
) -> dict[str, Any] | None:
    return next(
        (
            source
            for source in sources
            if source["hierarchy"] == "macro"
            or (
                source["timeframe"] in {"1W", "1M"}
                and source["hierarchy"] == "primary"
            )
        ),
        None,
    )


def _premium_discount_location(
    source: dict[str, Any] | None,
    current_price: float,
) -> dict[str, Any] | None:
    if source is None:
        return None
    start = source["anchors"]["S"]["price"]
    target = source["anchors"]["T"]["price"]
    denominator = start - target
    if denominator == 0:
        return None
    ratio = (current_price - target) / denominator
    if ratio > 1.0:
        label = "beyond-S-invalidated-location"
    elif ratio >= 0.618:
        label = "deep-discount" if source["direction"] == "bullish" else "deep-premium"
    elif ratio >= 0.5:
        label = "discount" if source["direction"] == "bullish" else "premium"
    elif ratio >= 0.0:
        label = "premium" if source["direction"] == "bullish" else "discount"
    else:
        label = "above-T-expansion" if source["direction"] == "bullish" else "below-T-expansion"
    return {
        "source_id": source["source_id"],
        "timeframe": source["timeframe"],
        "direction": source["direction"],
        "retracement_ratio": ratio,
        "equilibrium_0_5": (start + target) / 2.0,
        "label": label,
    }


def _invalidation_reference(
    source: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if source is None:
        return None
    return {
        "source_id": source["source_id"],
        "timeframe": source["timeframe"],
        "direction": source["direction"],
        "deep_zone_failure_0_826": source["reference_levels"][
            "optimal_trade_entry_and_deep_zone_failure_0_826"
        ],
        "structural_invalidation_S": source["reference_levels"][
            "structural_invalidation_S"
        ],
        "continuation_T": source["reference_levels"][
            "continuation_confirmation_T"
        ],
    }


def _market_phase_data(
    fib_data: Sequence[dict[str, Any]],
    fib_active_map: dict[str, Any],
    current_price: float,
) -> dict[str, Any]:
    datasets = _dataset_by_timeframe(fib_data)
    directions = {
        timeframe: datasets[timeframe]["detected_structure"]["trend"]
        for timeframe in ("1D", "1W", "1M")
    }
    hierarchy = fib_active_map["analysis_hierarchy"]

    def active_direction(slot: dict[str, Any]) -> str | None:
        active = [
            (direction, source)
            for direction in ("bullish", "bearish")
            for source in [slot.get(direction)]
            if source is not None
        ]
        if not active:
            return None
        return max(
            active,
            key=lambda item: item[1]["anchors"]["T"]["index"],
        )[0]

    def source_for(slot: dict[str, Any], direction: str | None) -> dict | None:
        return None if direction is None else slot.get(direction)

    def available_directions(slot: dict[str, Any]) -> list[str]:
        return [
            direction
            for direction in ("bullish", "bearish")
            if slot.get(direction) is not None
        ]

    def latest_nested_source(slot: dict[str, Any]) -> dict | None:
        sources = [
            source
            for direction in ("bullish", "bearish")
            for source in slot.get("nested", {}).get(direction, [])
        ]
        return max(
            sources,
            key=lambda source: (
                source["anchors"]["T"]["index"],
                source["anchors"]["S"]["index"],
            ),
            default=None,
        )

    weekly_internal_strict_direction = active_direction(
        hierarchy["weekly_internal"]
    )
    weekly_internal_nested_source = latest_nested_source(
        hierarchy["weekly_internal"]
    )
    weekly_internal_nested_direction = (
        None
        if weekly_internal_nested_source is None
        else weekly_internal_nested_source["direction"]
    )

    ancestry = hierarchy.get("weekly_structure_ancestry")
    if ancestry is None:
        macro_slot = hierarchy["weekly_external"]
        trend_slot = {
            direction: hierarchy["weekly_internal"].get(direction)
            for direction in ("bullish", "bearish")
        }
        internal_slot = {
            direction: next(
                iter(hierarchy["weekly_internal"].get("nested", {}).get(direction, [])),
                None,
            )
            for direction in ("bullish", "bearish")
        }
    else:
        macro_slot = {
            direction: ancestry[direction].get("macro")
            for direction in ("bullish", "bearish")
        }
        trend_slot = {
            direction: ancestry[direction].get("trend")
            for direction in ("bullish", "bearish")
        }
        internal_slot = {
            direction: ancestry[direction].get("internal")
            for direction in ("bullish", "bearish")
        }

    weekly_macro_direction = active_direction(macro_slot)
    weekly_trend_direction = active_direction(trend_slot)
    weekly_internal_direction = active_direction(internal_slot)
    weekly_effective_direction = weekly_internal_direction or weekly_trend_direction
    weekly_macro_source = source_for(macro_slot, weekly_macro_direction)
    weekly_trend_source = source_for(trend_slot, weekly_trend_direction)
    weekly_internal_source = source_for(internal_slot, weekly_internal_direction)

    weekly_external_direction = weekly_macro_direction
    daily_tactical_direction = active_direction(hierarchy["daily_tactical"])
    daily_tactical_source = source_for(
        hierarchy["daily_tactical"], daily_tactical_direction
    )
    extension_states = fib_active_map["extension_state"]
    daily_extensions = [
        state for state in extension_states if state["timeframe"] == "1D"
    ]
    weekly_extensions = [
        state for state in extension_states if state["timeframe"] == "1W"
    ]
    daily_extension_controls = False
    if daily_extensions:
        latest_daily_extension = max(
            daily_extensions,
            key=lambda state: str(state["confirmed_endpoint_broken_at"]),
        )
        source_confirmed_at = (
            ""
            if daily_tactical_source is None
            else str(
                daily_tactical_source["anchors"]["T"].get(
                    "confirmed_at",
                    daily_tactical_source["anchors"]["T"].get("timestamp", ""),
                )
            )
        )
        if (
            daily_tactical_source is None
            or str(latest_daily_extension["confirmed_endpoint_broken_at"])
            > source_confirmed_at
        ):
            daily_tactical_direction = latest_daily_extension["direction"]
            daily_tactical_source = source_for(
                hierarchy["daily_tactical"], daily_tactical_direction
            )
            daily_extension_controls = True
    if weekly_effective_direction is None and weekly_extensions:
        weekly_effective_direction = max(
            weekly_extensions,
            key=lambda state: str(state["confirmed_endpoint_broken_at"]),
        )["direction"]

    weekly_internal_strict_source = source_for(
        hierarchy["weekly_internal"], weekly_internal_strict_direction
    )
    effective_weekly_source = weekly_internal_source or weekly_trend_source
    monthly_context = {
        "bullish": "bullish-secular-context",
        "bearish": "bearish-secular-context",
    }.get(directions["1M"], "transition")
    weekly_regime = {
        "bullish": "bullish-cycle",
        "bearish": "bearish-cycle",
    }.get(weekly_macro_direction, "transition")

    if weekly_macro_direction == "bullish":
        cycle_stage = (
            "bullish-cycle-correction"
            if weekly_effective_direction == "bearish"
            else "bullish-cycle-expansion"
        )
    elif weekly_macro_direction == "bearish":
        cycle_stage = (
            "bearish-cycle-relief-rally"
            if weekly_effective_direction == "bullish"
            else "bearish-cycle-expansion"
        )
    else:
        cycle_stage = "transition"

    if daily_tactical_direction is None:
        tactical_phase = "transition"
    else:
        tactical_phase = f"{daily_tactical_direction}-tactical"
        if daily_extension_controls:
            tactical_phase += "-extending"

    surface = fib_active_map["structure_surface"]
    at_price_sources = [
        source
        for source in fib_active_map["sources"]
        if source["signal"]["label"]
        in {
            "IB_ENTRY_WATCH",
            "IS_ENTRY_WATCH",
            "STRONG_SUPPORT_REACHED",
            "STRONG_RESISTANCE_REACHED",
        }
    ]
    at_price_labels = {source["signal"]["label"] for source in at_price_sources}
    if "IB_ENTRY_WATCH" in at_price_labels:
        depth_or_location = "testing-deep-institutional-buying-zone"
    elif "IS_ENTRY_WATCH" in at_price_labels:
        depth_or_location = "testing-deep-institutional-selling-zone"
    elif "STRONG_SUPPORT_REACHED" in at_price_labels:
        depth_or_location = "testing-smart-money-support"
    elif "STRONG_RESISTANCE_REACHED" in at_price_labels:
        depth_or_location = "testing-smart-money-resistance"
    elif surface["recently_defended_supports"]:
        depth_or_location = "rebounded-from-confirmed-support"
    elif surface["recently_rejected_resistances"]:
        depth_or_location = "rejected-from-confirmed-resistance"
    else:
        depth_or_location = "between-confirmed-zones"

    if any(
        conflict["range"]["lower"] <= current_price <= conflict["range"]["upper"]
        for conflict in fib_active_map["conflicts"]
    ):
        cycle_stage = "compression"

    plain_language = (
        f"Monthly {monthly_context}; weekly macro {weekly_regime}; "
        f"weekly trend {weekly_trend_direction or 'unconfirmed'}, internal "
        f"{weekly_internal_direction or 'unconfirmed'}; daily "
        f"{tactical_phase}; location {depth_or_location}."
    )
    return {
        "secular_context_1M": monthly_context,
        "primary_regime_1W": weekly_regime,
        "tactical_phase_1D": tactical_phase,
        "cycle_stage": cycle_stage,
        "depth_or_location": depth_or_location,
        "structure_directions": directions,
        "hierarchy_directions": {
            "weekly_macro": weekly_macro_direction,
            "weekly_trend": weekly_trend_direction,
            "weekly_external": weekly_external_direction,
            "weekly_internal": weekly_internal_direction,
            "weekly_effective": weekly_effective_direction,
            "weekly_internal_strict": weekly_internal_strict_direction,
            "weekly_internal_nested": weekly_internal_nested_direction,
            "daily_tactical": daily_tactical_direction,
        },
        "weekly_ancestry_directions": {
            "macro": available_directions(macro_slot),
            "trend": available_directions(trend_slot),
            "internal": available_directions(internal_slot),
        },
        "weekly_macro_premium_discount": _premium_discount_location(
            weekly_macro_source, current_price
        ),
        "weekly_external_premium_discount": _premium_discount_location(
            weekly_macro_source, current_price
        ),
        "invalidations": {
            "weekly_macro": _invalidation_reference(weekly_macro_source),
            "weekly_trend": _invalidation_reference(weekly_trend_source),
            "weekly_internal": _invalidation_reference(weekly_internal_source),
            "weekly_external": _invalidation_reference(weekly_macro_source),
            "weekly_effective": _invalidation_reference(effective_weekly_source),
            "weekly_internal_strict": _invalidation_reference(
                weekly_internal_strict_source
            ),
            "weekly_internal_nested": _invalidation_reference(
                weekly_internal_nested_source
            ),
            "daily_tactical": _invalidation_reference(daily_tactical_source),
        },
        "nearest_support": fib_active_map["decision_surface"]["nearest_support"],
        "nearest_resistance": fib_active_map["decision_surface"][
            "nearest_resistance"
        ],
        "plain_language": plain_language,
        "classification_policy": {
            "structure": "1M direction is context; weekly ancestry identifies macro, trend, and current internal structure; 1D times the current move",
            "coexistence": "weekly bullish and bearish structures remain parallel until their own S invalidation",
            "same_endpoint": "same-direction weekly internal sources sharing T retain only the selected protected S in the decision map",
            "internal_controller": "if the newest internal controller is close-invalidated or superseded, the role stays null instead of falling back to older nested structure",
            "external_usage": "weekly macro zones remain context until tested or no intact same-direction trend/internal zone remains",
            "anchor_validation": "weekly macro uses 3/3 wick pivots, trend uses isolated 2/2 wick pivots, internal uses 1/1 completed-close turns, and every Fibonacci S/T uses wick extremes",
            "extension": "a current broken-T direction without a confirmed replacement is state-only; a stale extension cannot override newer confirmed structure",
            "indicators": "FVB, BX, and volume are excluded from this Fib-only classifier",
        },
    }


def _fib_data_quality(fib_active_map: dict[str, Any]) -> dict[str, Any]:
    ancestry = (
        fib_active_map.get("analysis_hierarchy", {})
        .get("weekly_structure_ancestry")
    )
    issues: list[str] = []
    if ancestry is None:
        return {
            "passed": False,
            "issues": ["missing-weekly-structure-ancestry"],
        }

    for direction in ("bullish", "bearish"):
        roles = ancestry.get(direction, {})
        for role in ("macro", "trend", "internal"):
            source = roles.get(role)
            if source is None:
                continue
            prefix = f"{direction}-{role}"
            if source.get("structure_scope") != role:
                issues.append(f"{prefix}-scope-mismatch")
            if source.get("structure_status", "active") != "active":
                issues.append(f"{prefix}-inactive")
            if role == "macro":
                if source.get("anchor_method") is not None:
                    issues.append(f"{prefix}-not-strict")
                continue
            validation = (
                source.get("role_confirmation")
                if role == "trend"
                else source.get("validation")
            )
            expected_method = (
                "weekly-two-left-two-right-wick-fractal"
                if role == "trend"
                else "weekly-close-confirmed-wick-extremes"
            )
            expected_window = 2 if role == "trend" else 1
            if source.get("anchor_method") != expected_method:
                issues.append(f"{prefix}-method-mismatch")
            if validation is None:
                issues.append(f"{prefix}-missing-validation")
                continue
            if (
                validation.get("left_bars"),
                validation.get("right_bars"),
            ) != (expected_window, expected_window):
                issues.append(f"{prefix}-confirmation-window-mismatch")

    return {
        "passed": not issues,
        "issues": issues,
    }


def collect(
    symbol: str,
    *,
    count: int,
    adjustment: str,
    fib_dir: Path,
    indicator_dir: Path,
) -> dict[str, Any]:
    modules = _load_modules(fib_dir, indicator_dir)
    fetch = modules["fetch_history"]
    histories = {
        timeframe: fetch(
            symbol, timeframe, count=count, adjustment=adjustment
        )
        for timeframe in ("1D", "1W", "1M")
    }
    session_state = {
        timeframe: modules["last_bar_may_be_open"](
            histories[timeframe].bars[-1].timestamp,
            timeframe,
        )
        for timeframe in ("1D", "1W", "1M")
    }

    config = modules["FibZoneConfig"]()
    fib_data: list[dict[str, Any]] = []
    for timeframe in ("1D", "1W", "1M"):
        history = histories[timeframe]
        bars = list(history.bars)
        result = modules["detect_fib_zones"](
            bars,
            timeframe=timeframe,
            symbol=history.symbol,
            config=config,
        )
        fib_data.append(
            modules["build_timeframe_dataset"](
                history.symbol,
                timeframe,
                bars,
                result,
                recent=3,
                last_bar_may_be_open=session_state[timeframe],
            )
        )

    price = histories["1D"].bars[-1].close
    fib_active_map = modules["build_cross_timeframe_active_map"](
        fib_data,
        price,
    )
    data_quality = _fib_data_quality(fib_active_map)
    return {
        "symbol": histories["1D"].symbol,
        "generated_at": datetime.now(timezone.utc),
        "adjustment": adjustment,
        "current_price": price,
        "timeframes_used": ["1D", "1W", "1M"],
        "excluded_from_thesis": ["4H"],
        "last_bar_may_be_open": session_state,
        "fib": fib_data,
        "fib_active_map": fib_active_map,
        "data_quality": data_quality,
        "market_phase": _market_phase_data(
            fib_data,
            fib_active_map,
            price,
        ),
        "excluded_evidence": ["FVB", "BX", "volume", "4H"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol", help="ticker or exchange-qualified ticker")
    parser.add_argument("--count", type=int, default=20000)
    parser.add_argument(
        "--adjustment", choices=("splits", "dividends"), default="splits"
    )
    parser.add_argument("--fib-dir", type=Path, default=DEFAULT_FIB_DIR)
    parser.add_argument(
        "--indicator-dir", type=Path, default=DEFAULT_INDICATOR_DIR
    )
    args = parser.parse_args()
    print(
        json.dumps(
            collect(
                args.symbol,
                count=args.count,
                adjustment=args.adjustment,
                fib_dir=args.fib_dir,
                indicator_dir=args.indicator_dir,
            ),
            default=str,
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
