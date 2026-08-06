"""Print daily-chart snapshots from the two reconstructed indicators."""

from __future__ import annotations

import argparse
from datetime import date

from bx import calculate_bx
from fair_value_bands import (
    FairValueBandsConfig,
    aggregate_timeframe_bars,
    calculate_tht_simplified,
)
from nasdaq_data import fetch_daily_bars


def _format(value: float | None) -> str:
    return "NA" if value is None else f"{value:.6f}"


def snapshot(symbol: str, start: date, end: date) -> dict[str, str]:
    daily = fetch_daily_bars(symbol, start, end)
    if not daily:
        raise RuntimeError(f"No usable bars returned for {symbol}")

    weekly = aggregate_timeframe_bars(daily, "1W")
    fair_value_result = calculate_tht_simplified(
        daily,
        "1D",
        FairValueBandsConfig(length=33, calculation_timeframe="1W"),
        calculation_bars=weekly,
    )
    fair_value = next(
        point for point in reversed(fair_value_result.points) if point is not None
    )
    monthly = aggregate_timeframe_bars(daily, "1M")
    bx = calculate_bx([bar.close for bar in monthly])

    return {
        "symbol": symbol.upper(),
        "last_bar": str(daily[-1].timestamp),
        "basis": _format(fair_value.basis),
        "fvb_upper_1": _format(fair_value.upper_1),
        "fvb_upper_2": _format(fair_value.upper_2),
        "bx_short": _format(bx.short[-1]),
        "bx_long": _format(bx.long[-1]),
        "bx_t3": _format(bx.t3[-1]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbols", nargs="+", help="NASDAQ symbols")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2000, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    columns = ("symbol", "last_bar", "basis", "fvb_upper_1", "fvb_upper_2", "bx_short", "bx_long", "bx_t3")
    print("\t".join(columns))
    for symbol in args.symbols:
        result = snapshot(symbol, args.start, args.end)
        print("\t".join(result[column] for column in columns))


if __name__ == "__main__":
    main()
