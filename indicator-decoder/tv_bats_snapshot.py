"""Calculate chart-aware FVB and BX candidates from TradingView BATS bars."""

from __future__ import annotations

import argparse

from bx import calculate_bx
from fair_value_bands import FairValueBandsConfig, calculate_tht_simplified
from tradingview_bats_data import TradingViewHistory, fetch_history


def _value(value: float | None) -> str:
    return "NA" if value is None else f"{value:.6f}"


def _range(history: TradingViewHistory) -> str:
    first = history.first_timestamp
    last = history.last_timestamp
    if first is None or last is None:
        return "NA"
    return f"{first.date()}..{last.date()}"


def snapshot(
    symbol: str,
    *,
    count: int,
    adjustment: str,
    chart_timeframe: str = "1D",
    calculation_timeframe: str = "1W",
    bx_timeframe: str = "1M",
    realtime_last_bar: bool = False,
) -> dict[str, str]:
    chart = fetch_history(
        symbol, chart_timeframe, count=count, adjustment=adjustment
    )
    calculation = fetch_history(
        symbol, calculation_timeframe, count=count, adjustment=adjustment
    )
    bx_history = fetch_history(
        symbol, bx_timeframe, count=count, adjustment=adjustment
    )
    fair_value_result = calculate_tht_simplified(
        chart.bars,
        chart_timeframe,
        FairValueBandsConfig(
            length=33, calculation_timeframe=calculation_timeframe
        ),
        calculation_bars=calculation.bars,
        realtime_last_bar=realtime_last_bar,
    )
    fair_value = next(
        point for point in reversed(fair_value_result.points) if point is not None
    )
    effective_history = (
        chart
        if fair_value_result.effective_timeframe == chart_timeframe
        else calculation
    )
    bx = calculate_bx([bar.close for bar in bx_history.bars])
    return {
        "symbol": chart.symbol,
        "adjustment": adjustment,
        "chart_tf": chart_timeframe,
        "chart_bars": str(len(chart.bars)),
        "chart_range": _range(chart),
        "calculation_tf": fair_value_result.effective_timeframe,
        "calculation_bars": str(len(fair_value_result.calculation_bars)),
        "calculation_range": _range(effective_history),
        "bx_tf": bx_timeframe,
        "bx_bars": str(len(bx_history.bars)),
        "bx_range": _range(bx_history),
        "last_close": _value(chart.bars[-1].close),
        "basis": _value(fair_value.basis),
        "fvb_upper_1": _value(fair_value.upper_1),
        "fvb_upper_2": _value(fair_value.upper_2),
        "bx_short": _value(bx.short[-1]),
        "bx_long": _value(bx.long[-1]),
        "bx_t3": _value(bx.t3[-1]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbols", nargs="+")
    parser.add_argument("--count", type=int, default=20000)
    parser.add_argument(
        "--adjustment", choices=("splits", "dividends"), default="dividends"
    )
    parser.add_argument(
        "--chart-timeframe", choices=("4H", "1D", "1W", "1M"), default="1D"
    )
    parser.add_argument(
        "--calculation-timeframe",
        choices=("4H", "1D", "1W", "1M"),
        default="1W",
    )
    parser.add_argument(
        "--bx-timeframe", choices=("4H", "1D", "1W", "1M"), default="1M"
    )
    parser.add_argument(
        "--realtime-last-bar",
        action="store_true",
        help="use the developing calculation tuple on the final chart bar",
    )
    args = parser.parse_args()
    columns = (
        "symbol",
        "adjustment",
        "chart_tf",
        "chart_bars",
        "chart_range",
        "calculation_tf",
        "calculation_bars",
        "calculation_range",
        "bx_tf",
        "bx_bars",
        "bx_range",
        "last_close",
        "basis",
        "fvb_upper_1",
        "fvb_upper_2",
        "bx_short",
        "bx_long",
        "bx_t3",
    )
    print("\t".join(columns), flush=True)
    for symbol in args.symbols:
        row = snapshot(
            symbol,
            count=args.count,
            adjustment=args.adjustment,
            chart_timeframe=args.chart_timeframe,
            calculation_timeframe=args.calculation_timeframe,
            bx_timeframe=args.bx_timeframe,
            realtime_last_bar=args.realtime_last_bar,
        )
        print("\t".join(row[column] for column in columns), flush=True)


if __name__ == "__main__":
    main()
