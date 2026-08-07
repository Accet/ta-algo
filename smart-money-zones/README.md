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
```

The default output preserves tactical, BOS-primary, and macro legs, then emits
a deterministic `active_map` that excludes completed-close invalidations,
separates developing previews, and consolidates overlap into clean display
ranges. IB/IS is `.618–.786`; the adjacent SMZ is `.786–.826`; OTE is the
`.826` boundary.

The default output contains facts, not recommendations. The optional
`--include-analysis` mode is a separate experimental consumer and is not part
of the datasource contract.
