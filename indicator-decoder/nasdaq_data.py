"""Small standard-library client for NASDAQ historical daily bars."""

from __future__ import annotations

import json
import ssl
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fair_value_bands import Bar


_ENDPOINT = "https://api.nasdaq.com/api/quote/{symbol}/historical"


def _ssl_context() -> ssl.SSLContext:
    for path in (Path("/etc/ssl/cert.pem"), Path("/etc/ssl/certs/ca-certificates.crt")):
        if path.exists():
            return ssl.create_default_context(cafile=str(path))
    return ssl.create_default_context()


def _number(value: str) -> float | None:
    if value in {"N/A", "--", ""}:
        return None
    try:
        return float(value.replace("$", "").replace(",", ""))
    except ValueError:
        return None


def fetch_daily_bars(
    symbol: str,
    start: date,
    end: date,
    *,
    asset_class: str = "stocks",
    limit: int = 5000,
) -> list[Bar]:
    """Fetch chronological unadjusted daily OHLCV bars from NASDAQ."""

    query = urlencode(
        {
            "assetclass": asset_class,
            "fromdate": start.isoformat(),
            "todate": end.isoformat(),
            "limit": limit,
        }
    )
    request = Request(
        f"{_ENDPOINT.format(symbol=symbol.upper())}?{query}",
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
    )
    with urlopen(request, context=_ssl_context(), timeout=30) as response:
        payload = json.load(response)

    data = payload.get("data")
    if not data:
        message = payload.get("message") or payload.get("status") or "no data"
        raise RuntimeError(f"NASDAQ returned no data for {symbol}: {message}")

    bars: list[Bar] = []
    for row in reversed(data["tradesTable"]["rows"]):
        values = [_number(row[name]) for name in ("open", "high", "low", "close", "volume")]
        if any(value is None for value in values):
            continue
        open_, high, low, close, volume = values
        assert open_ is not None and high is not None and low is not None
        assert close is not None and volume is not None
        bars.append(
            Bar(
                timestamp=datetime.strptime(row["date"], "%m/%d/%Y").date(),
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=volume,
            )
        )
    return bars
