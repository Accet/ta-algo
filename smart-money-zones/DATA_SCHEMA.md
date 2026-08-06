# Market-structure datasource contract

## Purpose

The scanner is a deterministic data producer. It does not tell a consumer to
buy, sell, hold, enter, or place a stop. A human or agent can apply a separate
analysis policy without changing the anchors or Fibonacci calculations.

Recommended full scan:

```bash
python3 scan_fib_zones.py IREN --timeframes 4H 1D 1W 1M --json
```

## Top-level JSON

```text
parameters       requested timeframes, history size, adjustment and config
timeframe_data   one independent record per symbol and exact source timeframe
```

`analysis` is absent by default. It appears only with `--include-analysis` and
is outside this datasource contract.

## Timeframe record

```text
symbol
timeframe
source
  feed
  bars
  first_bar
  last_bar
  last_bar_may_be_open
current_bar      timestamp and raw OHLCV
detected_structure
  trend
  confirmed_pivots
  breaks_of_structure
  confirmed_setups
  normalized_swing_legs
configuration    pivot, ATR, BOS and Fibonacci parameters
legs             recent legs plus required bullish/bearish/developing legs
```

`detected_structure.trend` is a separate BOS-derived fact. It does not filter
the `legs` array.

## Leg record

Each leg contains:

- `leg_id`, `direction`, and `status` (`confirmed` or `developing`);
- flags identifying the latest confirmed leg for its direction and the current
  developing leg;
- a factual state evaluated at the scan timestamp;
- `S` and `T` prices, timestamps, swing roles, and confirmation timestamps;
- distance in price, percent of `S`, and ATR multiples;
- exact Fib `0`, `.618`, `.786`, `.826`, and `1` prices;
- wide `SMZ` spanning `.618–.826`;
- nested bullish `IB` or bearish `IS` spanning `.618–.786`;
- `OTE` spanning `.786–.826`;
- current close relation and current-bar overlap against all three zones;
- the `.826` deep-zone boundary, structural invalidation `S`, and continuation
  confirmation `T`.

Fib roles are explicit: Fib `0` is ending anchor `T`; Fib `1` is starting
anchor `S`.

## State vocabulary

```text
inside-ib
inside-is
inside-ote-extension
inside-smz
between-structural-boundaries
continuation-confirmed
structure-invalidated
```

The state describes the current close. Open-bar overlap remains useful as a
live observation, but any close-based inference must wait until that exact
source-timeframe candle is complete.

## Recommendation boundary

No leg contains `recommendation`, `entry`, `position_size`, or an executable
`stop_loss`. `reference_levels` are structural facts for a later analysis
layer; they are not orders.
