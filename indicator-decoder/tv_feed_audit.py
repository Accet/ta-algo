"""Audit BATS/native price-feed equivalence without reading indicators."""

from __future__ import annotations

import argparse
import hashlib

from fair_value_bands import Bar
from tradingview_bats_data import fetch_history


def bars_digest(bars: tuple[Bar, ...]) -> str:
    digest = hashlib.sha256()
    for bar in bars:
        values = (
            bar.timestamp.isoformat(),
            bar.open.hex(),
            bar.high.hex(),
            bar.low.hex(),
            bar.close.hex(),
            bar.volume.hex(),
        )
        digest.update("\t".join(values).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbols", nargs="+")
    parser.add_argument("--timeframes", nargs="+", default=["4H", "1D", "1W", "1M"])
    parser.add_argument("--native-exchange", default="NASDAQ")
    parser.add_argument("--count", type=int, default=20000)
    args = parser.parse_args()
    columns = (
        "symbol",
        "timeframe",
        "bars",
        "first",
        "last",
        "completed_equal",
        "completed_sha256",
    )
    print("\t".join(columns), flush=True)
    for symbol in args.symbols:
        for timeframe in args.timeframes:
            bats = fetch_history(
                f"BATS:{symbol}", timeframe, count=args.count
            )
            native = fetch_history(
                f"{args.native_exchange}:{symbol}", timeframe, count=args.count
            )
            # The final chart bar may change between the two sequential reads.
            # Dropping it makes the feed-equivalence check deterministic.
            bats_completed = bats.bars[:-1]
            native_completed = native.bars[:-1]
            equal = bats_completed == native_completed
            first = bats.first_timestamp
            last = bats.last_timestamp
            values = (
                bats.symbol,
                timeframe,
                str(len(bats.bars)),
                "NA" if first is None else first.isoformat(),
                "NA" if last is None else last.isoformat(),
                str(equal).lower(),
                bars_digest(bats_completed),
            )
            print("\t".join(values), flush=True)


if __name__ == "__main__":
    main()
