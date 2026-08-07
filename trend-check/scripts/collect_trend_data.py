#!/usr/bin/env python3
"""Collect Fib, FVB, BX, and volume facts for trend-check analysis."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIB_DIR = REPOSITORY_ROOT / "smart-money-zones"
DEFAULT_INDICATOR_DIR = REPOSITORY_ROOT / "indicator-decoder"


def _load_modules(fib_dir: Path, indicator_dir: Path) -> dict[str, Any]:
    for directory, required in (
        (fib_dir, "fib_zones.py"),
        (indicator_dir, "fair_value_bands.py"),
    ):
        if not (directory / required).exists():
            raise FileNotFoundError(f"missing {required} in {directory}")

    sys.path.insert(0, str(indicator_dir))
    from bx import calculate_bx, histogram_state
    from fair_value_bands import FairValueBandsConfig, calculate_tht_simplified
    from tradingview_bats_data import fetch_history

    sys.path.insert(0, str(fib_dir))
    from fib_zones import FibZoneConfig, detect_fib_zones
    from scan_fib_zones import (
        build_cross_timeframe_active_map,
        build_timeframe_dataset,
    )

    return {
        "calculate_bx": calculate_bx,
        "histogram_state": histogram_state,
        "FairValueBandsConfig": FairValueBandsConfig,
        "calculate_tht_simplified": calculate_tht_simplified,
        "fetch_history": fetch_history,
        "FibZoneConfig": FibZoneConfig,
        "detect_fib_zones": detect_fib_zones,
        "build_timeframe_dataset": build_timeframe_dataset,
        "build_cross_timeframe_active_map": build_cross_timeframe_active_map,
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


def _last_points(points: Sequence[Any]) -> tuple[Any, Any]:
    valid = [point for point in points if point is not None]
    if len(valid) < 2:
        raise RuntimeError("FVB requires at least two populated points")
    return valid[-2], valid[-1]


def _fvb_data(
    modules: dict[str, Any],
    weekly_bars: Sequence[Any],
    monthly_bars: Sequence[Any],
    current_price: float,
) -> dict[str, Any]:
    config_type = modules["FairValueBandsConfig"]
    calculate = modules["calculate_tht_simplified"]

    weekly = calculate(
        weekly_bars,
        "1W",
        config_type(length=33, calculation_timeframe="1W"),
        calculation_bars=weekly_bars,
    )
    weekly_confirmed, weekly_developing = _last_points(weekly.points)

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
    monthly_confirmed, monthly_developing = _last_points(monthly_native.points)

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
            "developing": _fvb_point(
                weekly_developing, current_price, provisional=True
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
            "developing": _fvb_point(
                monthly_developing, current_price, provisional=True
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


def _bx_data(modules: dict[str, Any], monthly_bars: Sequence[Any]) -> dict[str, Any]:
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
            -2, monthly_bars, result, states, provisional=False
        ),
        "developing": _bx_sample(
            -1, monthly_bars, result, states, provisional=True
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


def _volume_data(daily_bars: Sequence[Any]) -> dict[str, Any]:
    if len(daily_bars) < 23:
        raise RuntimeError("volume context requires at least 23 daily bars")

    current = daily_bars[-1]
    completed = daily_bars[-2]
    baseline = [bar.volume for bar in daily_bars[-22:-2]]
    baseline_mean = _mean(baseline)
    baseline_median = statistics.median(baseline)
    current_ratio = current.volume / baseline_median if baseline_median else None
    completed_ratio = completed.volume / baseline_median if baseline_median else None
    recent = list(daily_bars[-5:-1])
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
        "current_day_provisional": {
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
        },
        "last_four_completed_days": {
            "price_change_percent": price_change,
            "volume_change_percent": volume_change,
            "price_direction": "rising" if price_change > 0 else "falling",
            "volume_direction": "rising" if volume_change > 0 else "falling",
        },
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
                last_bar_may_be_open=True,
            )
        )

    price = histories["1D"].bars[-1].close
    fib_active_map = modules["build_cross_timeframe_active_map"](
        fib_data,
        price,
    )
    return {
        "symbol": histories["1D"].symbol,
        "generated_at": datetime.now(timezone.utc),
        "adjustment": adjustment,
        "current_price": price,
        "timeframes_used": ["1D", "1W", "1M"],
        "excluded_from_thesis": ["4H"],
        "fib": fib_data,
        "fib_active_map": fib_active_map,
        "fair_value_bands": _fvb_data(
            modules,
            histories["1W"].bars,
            histories["1M"].bars,
            price,
        ),
        "bx": _bx_data(modules, histories["1M"].bars),
        "volume": _volume_data(histories["1D"].bars),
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
