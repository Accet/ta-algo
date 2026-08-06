# Technical-analysis algorithms

This repository packages two validated research projects and the agent skill
that combines them:

- `indicator-decoder/` — clean-room Python reconstruction of THT Fair Value
  Bands and Multi Timeframe BX.
- `smart-money-zones/` — recommendation-free Fibonacci market-structure
  datasource with daily, weekly, and monthly anchors, levels, zones, and
  invalidations.
- `trend-check/` — agent instructions and a collector that combines Fib, FVB,
  monthly BX, and daily volume into symmetric long/short entry, add-on, target,
  reduction, and exit plans.

The code uses only the Python standard library. Python 3.10 or newer is
recommended.

## Validation records

The main evidence files are:

- `indicator-decoder/independent_validation_2026-08-05.md` — authoritative
  held-out FVB/BX chart comparison across symbols and timeframes.
- `indicator-decoder/prediction_matrix_2026-08-05.md` — earlier blind
  prediction record retained for provenance; its BX conclusions are
  superseded by the independent validation report.
- `smart-money-zones/VALIDATION_MATRIX.md` — cross-symbol/timeframe Fib anchor,
  lifecycle, no-lookahead, schema, and live-integration coverage.

These records establish agreement with the sampled chart states. They do not
establish profitability or guarantee future behavior.

## Run tests

```bash
cd indicator-decoder
python3 -m unittest discover -v

cd ../smart-money-zones
python3 -m unittest -v
RUN_TV_INTEGRATION=1 python3 -m unittest -v
```

The integration suite and collectors use an undocumented read-only TradingView
chart-history socket for ordinary OHLCV data. That interface can change.

## Collect raw analysis data

Fibonacci market-structure facts:

```bash
python3 smart-money-zones/scan_fib_zones.py NASDAQ:IREN \
  --timeframes 1D 1W 1M --json
```

Combined Fib/FVB/BX/volume facts:

```bash
python3 trend-check/scripts/collect_trend_data.py NASDAQ:IREN \
  > /tmp/trend-check.json
```

The Fibonacci scanner defaults to factual datasource output. Its optional
`--include-analysis` consumer is experimental. The `trend-check` skill keeps
raw facts separate from conditional interpretation and never infers an
existing position; supply direction, average entry, and risk timeframe when
position-specific management is required.

## Provenance and scope

The indicator reconstruction was inferred from authorized black-box
observations, ordinary OHLCV, and public indicator lineages. It does not
contain protected Pine source. `fair_value_bands.py` follows a public Fair
Value Bands implementation licensed CC BY-NC-SA 4.0 and retains its source,
attribution, non-commercial, and share-alike notice in that file.

Textual course analysis is retained as research context. Downloaded course
videos and extracted frames are intentionally not included or redistributed.
There is no repository-wide license grant; review the provenance notes before
redistributing or using the work commercially.

This project is research software, not financial advice.
