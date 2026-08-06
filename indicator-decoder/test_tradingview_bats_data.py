"""Deterministic tests for the read-only TradingView price-data client."""

from __future__ import annotations

import json
import unittest

from tradingview_bats_data import (
    _bar_from_vector,
    _normalize_symbol,
    _tv_messages,
    _tv_packet,
    fetch_history,
)


class TradingViewProtocolTests(unittest.TestCase):
    def test_packet_uses_tradingview_length_framing(self) -> None:
        packet = _tv_packet("example", [1, "two"])
        prefix, length, body = packet.split(b"~m~", 2)

        self.assertEqual(prefix, b"")
        self.assertEqual(int(length), len(body))
        self.assertEqual(json.loads(body), {"m": "example", "p": [1, "two"]})

    def test_message_parser_retains_partial_packet(self) -> None:
        first = _tv_packet("one", [])
        second = _tv_packet("two", [2])
        split = len(first) + 4
        buffer = bytearray((first + second)[:split])

        self.assertEqual(
            [json.loads(body)["m"] for body in _tv_messages(buffer)], ["one"]
        )
        self.assertTrue(buffer)
        buffer.extend((first + second)[split:])
        self.assertEqual(
            [json.loads(body)["m"] for body in _tv_messages(buffer)], ["two"]
        )
        self.assertEqual(buffer, bytearray())


class TradingViewValueTests(unittest.TestCase):
    def test_symbol_defaults_to_bats_without_rewriting_qualified_symbol(self) -> None:
        self.assertEqual(_normalize_symbol("iren", "bats"), "BATS:IREN")
        self.assertEqual(_normalize_symbol("NASDAQ:nvda", "bats"), "NASDAQ:NVDA")

    def test_bar_vector_is_converted_to_utc_ohlcv(self) -> None:
        bar = _bar_from_vector([0, 10, 12, 8, 11, 100])

        self.assertIsNotNone(bar)
        assert bar is not None
        self.assertEqual(bar.timestamp.isoformat(), "1970-01-01T00:00:00+00:00")
        self.assertEqual((bar.open, bar.high, bar.low, bar.close, bar.volume), (10, 12, 8, 11, 100))

    def test_invalid_bar_vector_is_ignored(self) -> None:
        self.assertIsNone(_bar_from_vector([0, 10, None, 8, 11, 100]))

    def test_four_hour_resolution_is_supported(self) -> None:
        from tradingview_bats_data import _RESOLUTIONS

        self.assertEqual(_RESOLUTIONS["4H"], "240")

    def test_invalid_adjustment_is_rejected_before_connecting(self) -> None:
        with self.assertRaisesRegex(ValueError, "splits or dividends"):
            fetch_history("NVDA", "1W", adjustment="total-return")


if __name__ == "__main__":
    unittest.main()
