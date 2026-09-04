# Smart Money Fibonacci Zones

This directory contains a recommendation-free, multi-timeframe Fibonacci
market-structure datasource built from raw TradingView OHLCV.

Resources:

- `ALGORITHM.md` — complete anchor, leg, zone, and invalidation rules.
- `fib_zones.py` — dependency-free structure and Fibonacci detector.
- `scan_fib_zones.py` — TradingView datasource for 4H/1D/1W/1M.
- `DATA_SCHEMA.md` — JSON contract for agents and humans.
- `COURSE_ANALYSIS_INSTRUCTIONS.md` — how to interpret the factual map.
- `test_fib_zones.py` — deterministic geometry/no-lookahead tests.
- `test_historical_calibration.py` — live TradingView regressions.
- `VALIDATION_MATRIX.md` — tested symbols, timeframes, and limitations.
- `VIDEO_ANALYSIS.md` — lesson analysis and objective/discretionary split.

Run the full IREN datasource:

```bash
python3 scan_fib_zones.py IREN --timeframes 4H 1D 1W 1M
```

JSON output:

```bash
python3 scan_fib_zones.py IREN --timeframes 4H 1D 1W 1M --json
```

Historical point-in-time scan:

```bash
python3 scan_fib_zones.py TSLA --timeframes 1D --as-of 2023-10-31 --recent 20
```

Tests:

```bash
python3 -m unittest -v
RUN_TV_INTEGRATION=1 python3 -m unittest -v
python3 ../trend-check/scripts/test_collect_trend_data.py -v
```

The datasource exposes one weekly macro, trend, and internal controller per
direction under `weekly_structure_ancestry`, plus strict confidence context and
daily tactical timing. Macro uses the strict default 3-left/3-right wick
fractal; trend uses an isolated 2-left/2-right wick fractal; internal turns use
one completed close on each side. Every role calculates Fib `S/T` from wick
extremes. When internal
legs share a direction and confirmed `T`, only the current protected `S` enters
the normal decision map; older starts remain diagnostic.
An active internal controller is removed on the first completed weekly close
beyond its `S` validation close. Its wick `S` remains a separate Fib-origin
boundary and cannot keep the internal role active by itself.

The output excludes anchors after `T` is broken, consumes nearer confirmed
endpoints from the same protected `S`, and shows an unconfirmed replacement
only as an `extending` state with no provisional price. Full JSON retains
ranked diagnostics; consumed, invalidated, and endpoint-broken candidates do
not enter the actionable map or confluence.

The external weekly anchor remains under `macro_context` as the trend and
last-resort structural support/resistance reference. It enters the immediate
map only when its zone is being tested or no intact same-direction internal
zone remains.

Each actionable source emits exact zones, a deterministic stage signal, and
three separate risk references: confirmed daily reaction low/high, parent
`.826` zone failure, and parent `S` invalidation. A zone touch is a watch state;
only a completed daily structure break emits `BUY_CONFIRMED` or
`TRIM_OR_SHORT_CONFIRMED`, and that label is current for the latest completed
daily bar only. Older valid breaks remain historical confirmation facts.
SMZ is the wider `.618–.786` zone; IB/IS is the narrower/deeper `.786–.826`
zone; OTE is the `.826` boundary.

Live scans detect completion per timeframe instead of assuming the last bar is
open. A completed Friday daily/weekly bar is confirmed on the weekend while an
in-progress monthly bar remains provisional.

The output contains structural facts and signal stages, not personalized
orders. The optional
`--include-analysis` mode is a separate experimental consumer and is not part
of the datasource contract.
