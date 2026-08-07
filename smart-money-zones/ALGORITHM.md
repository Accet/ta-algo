# Fibonacci market-structure datasource algorithm

## Scope

The executable consumes chronological TradingView OHLCV bars and produces a
deterministic, recommendation-free map of recent Fibonacci swing legs for each
requested timeframe. Every timeframe is calculated independently.

The default output contains:

- raw source and current-bar facts;
- confirmed pivots and normalized alternating swing legs;
- BOS-backed primary legs and same-direction macro composites;
- a deterministic active map of confirmed support and resistance sources;
- developing tactical legs and structural continuation extensions kept as a
  separate preview;
- exact Fib levels, adjacent zones, and invalidation/continuation boundaries.

This is an explicit interpretation of the course material, not recovered
TradingView source code. The lessons did not define mechanical anchor rules, so
pivot width, ATR filtering, and history length remain visible configuration.
There are no symbol-specific overrides.

## Default configuration

```text
pivot left/right       3 / 3 source-timeframe bars
ATR                    Wilder ATR(14)
minimum swing          1.5 ATR
BOS buffer             0.1 ATR beyond a confirmed pivot, on close
IB/IS                  0.618–0.786
SMZ                    0.786–0.826
Optimal Trade Entry    0.826 boundary
recent legs emitted    5, plus required current legs
```

Supported scans use raw `4H`, `1D`, `1W`, and `1M` bars. No lower timeframe is
resampled to manufacture a higher timeframe.

## Pivot confirmation

A candidate high at index `i` is confirmed only after `pivot_right` later bars
exist. Its high must be greater than all left-side highs and greater than or
equal to all right-side highs. The low rule is mirrored.

The ATR excursion filter requires a candidate pivot to be at least
`minimum_swing_atr × ATR(i)` away from the latest confirmed opposite pivot.
ATR warm-up uses only current and earlier bars.

Confirmed pivots are normalized before legs are formed:

- consecutive highs collapse to the higher high;
- consecutive lows collapse to the lower low;
- the retained sequence therefore alternates low/high/low/high.

Each adjacent normalized pair becomes a confirmed leg. A low followed by a
high is bullish; a high followed by a low is bearish.

## Developing leg

After the last confirmed normalized pivot, the algorithm searches only later
bars for the most extreme price in the expected direction:

- after a low, use the highest subsequent high;
- after a high, use the lowest subsequent low.

The provisional endpoint is emitted as `developing` only when it is directional
and its distance meets the same minimum-ATR excursion. Its `T.confirmed_at` is
`null`. A later scan can move that endpoint until right-side pivot confirmation
turns it into a confirmed leg.

The scanner also extends the latest confirmed tactical leg in each direction
when a later price extreme continues beyond its `T`. This produces a
`developing` primary extension without replacing the adjacent developing leg.
For example, a weekly chart can retain both the most recent lower high and the
older protected weekly high as provisional bearish anchors to the same current
low.

## Structural hierarchy

The raw hierarchy has three scopes:

```text
tactical  adjacent normalized pivots
primary   one accepted break-of-structure setup
macro     consecutive same-direction BOS setups collapsed to their protected
          origin and furthest confirmed target
```

Every BOS setup remains available as a primary leg. A macro leg is added only
for a run containing at least two same-direction setups. Macro composites can
extend when a later same-direction BOS confirms; this is path-dependent
evolution, not use of future bars.

An accepted target must occur after `S` and extend in price from `S`: above it
for bullish structure and below it for bearish structure. Merely clearing the
older pivot broken by BOS is not sufficient.

## Leg selection

The datasource does not let a trend classifier delete the opposite side of the
map. For every timeframe it emits the union of:

1. the configured number of most recent normalized legs;
2. the latest confirmed bullish leg;
3. the latest confirmed bearish leg;
4. the current developing leg, when one exists.

This guarantees recent support and resistance anchors even when one of them
would otherwise fall just outside the `--recent` window.

The separate `detected_structure.trend` field comes from confirmed breaks of
structure. It is context only; it does not choose or suppress swing legs.

## Lifecycle and active-map selection

Raw tactical and structural history is retained. Each leg's lifecycle is then
replayed from the bar where the leg became knowable, using completed
source-timeframe candles only:

```text
structural_status  active | invalidated
zone_status        pristine | tested | tested-multiple | deep-breached |
                   reclaimed | invalidated
anchor_status      confirmed | provisional-confirmation | developing
```

A completed close beyond `S` permanently invalidates the leg even if price
later returns. A `.826` breach is recorded separately. Reclaim requires a
later completed close back beyond `.618`; if another `.826` breach follows,
the current status returns to `deep-breached`. Touch count records distinct
entries into `.618–.826`, not the number of overlapping candles.

For each timeframe, `active_map` selects the latest confirmed, structurally
active tactical, primary, and macro leg in each direction, then deduplicates
identical direction/S/T anchors. Developing or provisionally confirmed sources
go to `developing_preview` and cannot displace confirmed sources.

A confirmed `.826` failure moves a bullish zone to
`failed-support-overhead` or a bearish zone to
`reclaimed-resistance-below`. These remain factual role transitions and are not
listed as active support or resistance until a completed source-timeframe close
reclaims `.618`. A developing candle crossing either boundary does not change
the role.

Overlapping zones are clustered. `range` is the full transitive union for
auditability; `display_ranges` contains only the subrange with the maximum
simultaneous source overlap, preventing a chain of overlaps from becoming one
misleadingly wide rectangle. Identical S/T anchors across timeframes count once
in the cross-timeframe map, retaining the highest timeframe.

## Fibonacci geometry

For starting anchor `S`, ending anchor `T`, and retracement ratio `r`:

```text
P(r) = T + r × (S − T)
```

```text
bullish: S = confirmed swing low,  T = later swing high
bearish: S = confirmed swing high, T = later swing low

IB or IS  = sorted(P(.618), P(.786))
SMZ       = sorted(P(.786), P(.826))
OTE       = P(.826)
```

`IB` labels the core of a bullish support leg. `IS` labels the core of a
bearish resistance leg. IB/IS and SMZ are adjacent zones. OTE is the `.826`
boundary of SMZ, not another range.

The emitted Fib labels follow the chart geometry:

```text
Fib 0 = T
Fib 1 = S
```

## Current observations and boundaries

For every leg the scanner reports current close relation and current high/low
overlap for SMZ and IB/IS.

The state is factual at the scan timestamp:

```text
inside-ib / inside-is
inside-smz
between-structural-boundaries
continuation-confirmed
structure-invalidated
```

Boundary interpretation:

```text
bullish deep-zone failure     completed close below P(.826)
bullish structure invalidated completed close below S
bullish continuation          completed close above T

bearish deep-zone failure     completed close above P(.826)
bearish structure invalidated completed close above S
bearish continuation          completed close below T
```

The datasource exposes `P(.826)`, `S`, and `T` as reference levels. It does not
convert them into a stop order or trading recommendation. Wicks show overlap;
close-based conclusions must use a completed candle from the leg's timeframe.

Live scans mark `source.last_bar_may_be_open=true`. Historical `--as-of` scans
mark it `false`. Consumers must not treat an open 4H/daily/weekly/monthly bar as
a confirmed close-through, invalidation, or continuation.

## Determinism and repainting boundary

Confirmed pivot and confirmed-leg anchors are prefix-stable: rerunning on the
same historical prefix returns the same confirmed events. Right-side pivot
confirmation intentionally delays publication and prevents hindsight anchors.

Developing endpoints can move because they are explicitly provisional. The
current source bar can also change until it closes. Both conditions are exposed
in the output rather than hidden.

## Default scanner contract

```text
fetch exact timeframe OHLCV
calculate Wilder ATR without future bars
confirm and ATR-filter pivots
normalize consecutive same-kind pivots
form every adjacent confirmed bullish/bearish leg
append one qualifying developing leg
retain recent legs plus latest confirmed leg in each direction
build BOS primary legs, macro composites, and developing structural extensions
replay completed-candle lifecycle and permanently exclude S-invalidated legs
separate confirmed active sources from developing previews and failed roles
cluster overlaps and expose strongest display ranges
calculate Fib .618/.786/.826 and adjacent IB/IS and SMZ zones
emit current price/zone facts and S/.826/T boundaries
```

The default JSON has no recommendation, entry, position size, or trade stop.
`--include-analysis` invokes a separate experimental BOS-based consumer. Its
output is not part of the datasource contract and must not alter these anchors
or Fibonacci levels.
