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
cross_timeframe_active_maps  confirmed active sources clustered by symbol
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
  hierarchical_structural_legs
configuration    pivot, ATR, BOS and Fibonacci parameters
legs             recent legs plus required bullish/bearish/developing legs
structural_legs  BOS primary legs, macro composites and developing extensions
active_map       filtered confirmed map plus provisional preview
```

`detected_structure.trend` is a separate BOS-derived fact. It does not filter
the `legs` array.

## Leg record

Each leg contains:

- `leg_id`, `direction`, `status`, `hierarchy`, `component_count`, and
  publication `confirmed_index`;
- flags identifying the latest confirmed leg for its direction and the current
  developing leg;
- a factual state evaluated at the scan timestamp;
- `S` and `T` prices, timestamps, swing roles, and confirmation timestamps;
- distance in price, percent of `S`, and ATR multiples;
- exact Fib `0`, `.618`, `.786`, `.826`, and `1` prices;
- bullish `IB` or bearish `IS` spanning `.618–.786`;
- adjacent `SMZ` spanning `.786–.826`;
- `OTE` as the `.826` boundary;
- current close relation and current-bar overlap against both zones;
- the `.826` deep-zone boundary, structural invalidation `S`, and continuation
  confirmation `T`.

Fib roles are explicit: Fib `0` is ending anchor `T`; Fib `1` is starting
anchor `S`.

## State vocabulary

```text
inside-ib
inside-is
inside-smz
between-structural-boundaries
continuation-confirmed
structure-invalidated
```

The state describes the current close. Open-bar overlap remains useful as a
live observation, but any close-based inference must wait until that exact
source-timeframe candle is complete.

## Lifecycle record

Every leg exposes path-dependent completed-candle facts:

```text
structural_status
zone_status
anchor_status
entry_area_first_touched_at
entry_area_touch_count
entry_area_overlap_bar_count
fib_0_826_breached_at
latest_fib_0_826_breach_at
reclaimed_0_618_at
latest_reclaim_0_618_at
continuation_T_reached_at
structure_invalidated_S_at
```

`structure_invalidated_S_at` is persistent. `zone_status` describes the most
recent breach/reclaim state rather than letting an old reclaim hide a newer
breach.

## Active-map record

Each timeframe record contains:

```text
active_map
  sources             selected confirmed active sources
  supports            currently valid bullish clusters
  resistances         currently valid bearish clusters
  role_transitions    confirmed .826-failed support/resistance awaiting .618 reclaim
  conflicts           exact support/resistance intersections
  developing_preview  active developing or provisional sources
  excluded_counts
```

Cluster `range` is the auditable union of all connected sources.
`display_ranges` contains the maximum-overlap subrange suitable for a clean
chart rectangle. `strongest_overlaps` names the contributing source ids and
timeframes. Major strength requires at least three simultaneous sources across
two timeframes; two sources are confluence.

The top-level `cross_timeframe_active_maps` applies the same clustering after
deduplicating identical direction/S/T anchors, keeping the highest timeframe.
This avoids counting the same economic leg twice merely because it is visible
on both weekly and monthly bars.

## Recommendation boundary

No leg contains `recommendation`, `entry`, `position_size`, or an executable
`stop_loss`. `reference_levels` are structural facts for a later analysis
layer; they are not orders.
