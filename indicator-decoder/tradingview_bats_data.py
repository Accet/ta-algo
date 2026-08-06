"""Read-only TradingView chart-history client for public BATS price bars.

This module requests only ordinary OHLCV series.  It does not request, inspect,
or export any protected indicator.  TradingView's chart socket is an internal,
undocumented interface and can change without notice.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import socket
import ssl
import struct
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from random import SystemRandom
from typing import Any, Iterator

from fair_value_bands import Bar


_HOST = "data.tradingview.com"
_PATH = "/socket.io/websocket?from=chart%2FAOVUaJes%2F"
_ORIGIN = "https://www.tradingview.com"
_USER_AGENT = "Mozilla/5.0"
_TV_PREFIX = b"~m~"
_MAX_FRAME_BYTES = 64 * 1024 * 1024
_RESOLUTIONS = {"4H": "240", "1D": "1D", "1W": "1W", "1M": "1M"}
_RANDOM = SystemRandom()


def _ssl_context() -> ssl.SSLContext:
    for path in (
        Path("/etc/ssl/cert.pem"),
        Path("/etc/ssl/certs/ca-certificates.crt"),
    ):
        if path.exists():
            return ssl.create_default_context(cafile=str(path))
    return ssl.create_default_context()


@dataclass(frozen=True, slots=True)
class TradingViewHistory:
    symbol: str
    timeframe: str
    adjustment: str
    requested_bars: int
    bars: tuple[Bar, ...]

    @property
    def first_timestamp(self) -> datetime | None:
        return None if not self.bars else self.bars[0].timestamp

    @property
    def last_timestamp(self) -> datetime | None:
        return None if not self.bars else self.bars[-1].timestamp


class _WebSocket:
    def __init__(self, *, timeout: float) -> None:
        self._timeout = timeout
        self._socket: ssl.SSLSocket | None = None
        self._read_buffer = bytearray()

    def __enter__(self) -> _WebSocket:
        raw = socket.create_connection((_HOST, 443), timeout=self._timeout)
        try:
            wrapped = _ssl_context().wrap_socket(raw, server_hostname=_HOST)
            wrapped.settimeout(self._timeout)
            self._socket = wrapped
            self._handshake()
            return self
        except BaseException:
            raw.close()
            raise

    def __exit__(self, *_: object) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def _handshake(self) -> None:
        assert self._socket is not None
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {_PATH} HTTP/1.1\r\n"
            f"Host: {_HOST}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"Origin: {_ORIGIN}\r\n"
            f"User-Agent: {_USER_AGENT}\r\n\r\n"
        )
        self._socket.sendall(request.encode("ascii"))

        response = bytearray()
        while b"\r\n\r\n" not in response:
            chunk = self._socket.recv(4096)
            if not chunk:
                raise ConnectionError("TradingView closed during WebSocket handshake")
            response.extend(chunk)
            if len(response) > 64 * 1024:
                raise ConnectionError("oversized WebSocket handshake")

        header_bytes, remainder = bytes(response).split(b"\r\n\r\n", 1)
        lines = header_bytes.decode("latin-1").split("\r\n")
        if not lines[0].startswith("HTTP/1.1 101"):
            raise ConnectionError(f"WebSocket upgrade failed: {lines[0]}")
        headers = {}
        for line in lines[1:]:
            name, separator, value = line.partition(":")
            if separator:
                headers[name.lower()] = value.strip()
        expected = base64.b64encode(
            hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
            ).digest()
        ).decode("ascii")
        if headers.get("sec-websocket-accept") != expected:
            raise ConnectionError("invalid WebSocket accept key")
        self._read_buffer.extend(remainder)

    def send_text(self, payload: bytes) -> None:
        self._send_frame(payload, opcode=0x1)

    def receive_text(self) -> bytes:
        fragments = bytearray()
        message_opcode: int | None = None
        while True:
            final, opcode, payload = self._receive_frame()
            if opcode == 0x8:
                raise ConnectionError("TradingView closed the WebSocket")
            if opcode == 0x9:
                self._send_frame(payload, opcode=0xA)
                continue
            if opcode == 0xA:
                continue
            if opcode in {0x1, 0x2}:
                if message_opcode is not None:
                    raise ConnectionError("unexpected new fragmented message")
                message_opcode = opcode
                fragments.extend(payload)
            elif opcode == 0x0:
                if message_opcode is None:
                    raise ConnectionError("unexpected continuation frame")
                fragments.extend(payload)
            else:
                raise ConnectionError(f"unsupported WebSocket opcode: {opcode}")
            if final:
                if message_opcode != 0x1:
                    raise ConnectionError("TradingView returned non-text chart data")
                return bytes(fragments)

    def _send_frame(self, payload: bytes, *, opcode: int) -> None:
        assert self._socket is not None
        length = len(payload)
        first = 0x80 | opcode
        if length < 126:
            header = struct.pack("!BB", first, 0x80 | length)
        elif length < 65536:
            header = struct.pack("!BBH", first, 0x80 | 126, length)
        else:
            header = struct.pack("!BBQ", first, 0x80 | 127, length)
        mask = os.urandom(4)
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        self._socket.sendall(header + mask + masked)

    def _receive_frame(self) -> tuple[bool, int, bytes]:
        header = self._read_exact(2)
        first, second = header
        final = bool(first & 0x80)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exact(8))[0]
        if length > _MAX_FRAME_BYTES:
            raise ConnectionError(f"oversized WebSocket frame: {length} bytes")
        mask = self._read_exact(4) if masked else b""
        payload = self._read_exact(length)
        if masked:
            payload = bytes(
                value ^ mask[index % 4] for index, value in enumerate(payload)
            )
        return final, opcode, payload

    def _read_exact(self, length: int) -> bytes:
        assert self._socket is not None
        while len(self._read_buffer) < length:
            chunk = self._socket.recv(max(4096, length - len(self._read_buffer)))
            if not chunk:
                raise ConnectionError("TradingView closed the WebSocket")
            self._read_buffer.extend(chunk)
        result = bytes(self._read_buffer[:length])
        del self._read_buffer[:length]
        return result


def _tv_packet(method: str, parameters: list[Any]) -> bytes:
    body = json.dumps(
        {"m": method, "p": parameters}, separators=(",", ":")
    ).encode("utf-8")
    return _TV_PREFIX + str(len(body)).encode("ascii") + _TV_PREFIX + body


def _tv_messages(buffer: bytearray) -> Iterator[bytes]:
    while True:
        prefix = buffer.find(_TV_PREFIX)
        if prefix < 0:
            buffer.clear()
            return
        if prefix:
            del buffer[:prefix]
        second = buffer.find(_TV_PREFIX, len(_TV_PREFIX))
        if second < 0:
            return
        length_bytes = bytes(buffer[len(_TV_PREFIX) : second])
        if not length_bytes.isdigit():
            del buffer[: len(_TV_PREFIX)]
            continue
        length = int(length_bytes)
        body_start = second + len(_TV_PREFIX)
        body_end = body_start + length
        if len(buffer) < body_end:
            return
        body = bytes(buffer[body_start:body_end])
        del buffer[:body_end]
        yield body


def _session(prefix: str) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    return prefix + "_" + "".join(_RANDOM.choice(alphabet) for _ in range(12))


def _normalize_symbol(symbol: str, exchange: str) -> str:
    value = symbol.strip().upper()
    if not value:
        raise ValueError("symbol cannot be empty")
    if ":" in value:
        return value
    return f"{exchange.strip().upper()}:{value}"


def _bar_from_vector(vector: list[Any]) -> Bar | None:
    if len(vector) < 6:
        return None
    timestamp, open_, high, low, close, volume = vector[:6]
    numbers = (timestamp, open_, high, low, close, volume)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in numbers):
        return None
    numeric = tuple(float(value) for value in numbers)
    if not all(isfinite(value) for value in numeric):
        return None
    timestamp_value, open_value, high_value, low_value, close_value, volume_value = numeric
    return Bar(
        timestamp=datetime.fromtimestamp(timestamp_value, tz=timezone.utc),
        open=open_value,
        high=high_value,
        low=low_value,
        close=close_value,
        volume=volume_value,
    )


def fetch_history(
    symbol: str,
    timeframe: str,
    *,
    count: int = 20000,
    exchange: str = "BATS",
    adjustment: str = "splits",
    timeout: float = 30.0,
) -> TradingViewHistory:
    """Fetch chronological regular-session BATS OHLCV bars.

    ``adjustment`` selects TradingView's split-only or dividend-adjusted
    history.
    """

    normalized_timeframe = timeframe.strip().upper()
    if normalized_timeframe not in _RESOLUTIONS:
        raise ValueError("timeframe must be 4H, 1D, 1W, or 1M")
    wire_resolution = _RESOLUTIONS[normalized_timeframe]
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive integer")
    normalized_adjustment = adjustment.strip().lower()
    if normalized_adjustment not in {"splits", "dividends"}:
        raise ValueError("adjustment must be splits or dividends")
    normalized_symbol = _normalize_symbol(symbol, exchange)
    chart_session = _session("cs")
    resolved_symbol = "symbol_1"
    series = "series_1"
    symbol_specification = "=" + json.dumps(
        {
            "symbol": normalized_symbol,
            "adjustment": normalized_adjustment,
            "session": "regular",
        },
        separators=(",", ":"),
    )

    indexed_bars: dict[int, Bar] = {}
    protocol_buffer = bytearray()
    with _WebSocket(timeout=timeout) as websocket:
        websocket.send_text(_tv_packet("set_auth_token", ["unauthorized_user_token"]))
        websocket.send_text(_tv_packet("chart_create_session", [chart_session, ""]))
        websocket.send_text(_tv_packet("switch_timezone", [chart_session, "Etc/UTC"]))
        websocket.send_text(
            _tv_packet(
                "resolve_symbol",
                [chart_session, resolved_symbol, symbol_specification],
            )
        )
        websocket.send_text(
            _tv_packet(
                "create_series",
                [
                    chart_session,
                    series,
                    series,
                    resolved_symbol,
                    wire_resolution,
                    count,
                    "",
                ],
            )
        )

        complete = False
        while not complete:
            protocol_buffer.extend(websocket.receive_text())
            for body in _tv_messages(protocol_buffer):
                if body.startswith(b"~h~"):
                    websocket.send_text(
                        _TV_PREFIX
                        + str(len(body)).encode("ascii")
                        + _TV_PREFIX
                        + body
                    )
                    continue
                try:
                    message = json.loads(body)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                method = message.get("m")
                parameters = message.get("p", [])
                if method in {"critical_error", "protocol_error", "series_error"}:
                    raise RuntimeError(f"TradingView {method}: {parameters}")
                if method == "timescale_update" and len(parameters) >= 2:
                    update = parameters[1]
                    series_update = update.get(series, {}) if isinstance(update, dict) else {}
                    samples = series_update.get("s", []) if isinstance(series_update, dict) else []
                    for sample in samples:
                        if not isinstance(sample, dict):
                            continue
                        index = sample.get("i")
                        vector = sample.get("v")
                        if not isinstance(index, int) or not isinstance(vector, list):
                            continue
                        bar = _bar_from_vector(vector)
                        if bar is not None:
                            indexed_bars[index] = bar
                if method == "series_completed" and parameters[:2] == [chart_session, series]:
                    complete = True

    bars = tuple(indexed_bars[index] for index in sorted(indexed_bars))
    if not bars:
        raise RuntimeError(
            f"TradingView returned no usable bars for {normalized_symbol} {normalized_timeframe}"
        )
    return TradingViewHistory(
        symbol=normalized_symbol,
        timeframe=normalized_timeframe,
        adjustment=normalized_adjustment,
        requested_bars=count,
        bars=bars,
    )


def _json_history(history: TradingViewHistory) -> dict[str, Any]:
    return {
        "symbol": history.symbol,
        "timeframe": history.timeframe,
        "adjustment": history.adjustment,
        "requested_bars": history.requested_bars,
        "returned_bars": len(history.bars),
        "bars": [
            {
                **asdict(bar),
                "timestamp": bar.timestamp.isoformat(),
            }
            for bar in history.bars
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol", help="ticker or exchange-qualified symbol")
    parser.add_argument("timeframe", choices=sorted(_RESOLUTIONS))
    parser.add_argument("--count", type=int, default=20000)
    parser.add_argument("--exchange", default="BATS")
    parser.add_argument("--adjustment", choices=("splits", "dividends"), default="splits")
    args = parser.parse_args()
    history = fetch_history(
        args.symbol,
        args.timeframe,
        count=args.count,
        exchange=args.exchange,
        adjustment=args.adjustment,
    )
    print(json.dumps(_json_history(history), separators=(",", ":")))


if __name__ == "__main__":
    main()
