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
    values["smz_start"] = values.pop("institutional_start")
    values["ib_is_end"] = values.pop("smart_money_start")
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
            (config.institutional_start, "institutional_outer_boundary"),
            (config.smart_money_start, "institutional_smz_boundary"),
            (config.smart_money_end, "smz_outer_boundary"),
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
                "ratios": [config.institutional_start, config.smart_money_end],
                "lower": zone.smart_money_zone[0],
                "upper": zone.smart_money_zone[1],
            },
            "optimal_entry_extension": {
                "code": "OTE",
                "ratios": [config.smart_money_start, config.smart_money_end],
                "lower": zone.optimal_entry_zone[0],
                "upper": zone.optimal_entry_zone[1],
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
            "ote_touched_at": zone.entry_touched_at,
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
    if _price_relation(current_close, leg.optimal_entry_zone) == "inside":
        return "inside-ote-extension"
    if _price_relation(current_close, leg.smart_money_zone) == "inside":
        return "inside-smz"
    return "between-structural-boundaries"


def _leg_data(
    leg: FibSwingLeg,
    result: DetectionResult,
    current_bar: Any,
    *,
    is_latest_confirmed_for_direction: bool,
    is_current_developing: bool,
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
            (config.institutional_start, "smz_and_ib_is_outer_boundary"),
            (config.smart_money_start, "ib_is_and_ote_boundary"),
            (config.smart_money_end, "smz_and_ote_outer_boundary"),
            (1.0, "starting_anchor_S"),
        )
    ]
    return {
        "leg_id": leg.id,
        "direction": leg.direction,
        "status": leg.status,
        "is_latest_confirmed_for_direction": is_latest_confirmed_for_direction,
        "is_current_developing": is_current_developing,
        "state": _leg_state(leg, current_bar.close),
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
                "ratios": [config.institutional_start, config.smart_money_end],
                "lower": leg.smart_money_zone[0],
                "upper": leg.smart_money_zone[1],
            },
            "institutional_core": {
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
            "optimal_entry_extension": {
                "code": "OTE",
                "ratios": [config.smart_money_start, config.smart_money_end],
                "lower": leg.optimal_entry_zone[0],
                "upper": leg.optimal_entry_zone[1],
            },
        },
        "current_observation": {
            "close": current_bar.close,
            "close_vs_smz": _price_relation(current_bar.close, leg.smart_money_zone),
            "close_vs_ib_is": _price_relation(
                current_bar.close, leg.institutional_zone
            ),
            "close_vs_ote": _price_relation(
                current_bar.close, leg.optimal_entry_zone
            ),
            "bar_overlaps_smz": _bar_overlaps_zone(
                current_bar, leg.smart_money_zone
            ),
            "bar_overlaps_ib_is": _bar_overlaps_zone(
                current_bar, leg.institutional_zone
            ),
            "bar_overlaps_ote": _bar_overlaps_zone(
                current_bar, leg.optimal_entry_zone
            ),
        },
        "reference_levels": {
            "deep_zone_failure_0_826": (
                leg.optimal_entry_zone[0]
                if leg.direction == "bullish"
                else leg.optimal_entry_zone[1]
            ),
            "structural_invalidation_S": leg.structural_invalidation,
            "continuation_confirmation_T": leg.continuation_level,
        },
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
        },
        "configuration": _config_data(result.config),
        "legs": [
            _leg_data(
                leg,
                result,
                current,
                is_latest_confirmed_for_direction=leg.id in latest_confirmed_ids,
                is_current_developing=leg.id == current_developing_id,
            )
            for leg in selected_legs
        ],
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
        "| Symbol | TF | Leg | Fib 0 | .618 | .786 | .826 | Fib 1 | SMZ .618–.826 | IB/IS .618–.786 | OTE .786–.826 | Close vs SMZ |",
        "|---|---:|---|---:|---:|---:|---:|---:|---|---|---|---|",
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
            institutional_data = leg["zones"]["institutional_core"]
            institutional = (
                f"{institutional_data['code']} "
                f"{institutional_data['lower']:.4f}–{institutional_data['upper']:.4f}"
            )
            smz_data = leg["zones"]["smart_money"]
            smz = f"{smz_data['lower']:.4f}–{smz_data['upper']:.4f}"
            ote_data = leg["zones"]["optimal_entry_extension"]
            ote = f"{ote_data['lower']:.4f}–{ote_data['upper']:.4f}"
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
                        str(smz),
                        str(institutional),
                        str(ote),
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
