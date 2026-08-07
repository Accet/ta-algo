# Course-aligned Fibonacci datasource analysis instructions

## Start with source facts

State the scan timestamp, feed/exchange, adjustment mode, and requested
timeframes. Read `source.last_bar_may_be_open` before interpreting any current
close. An unfinished daily, weekly, or monthly candle cannot confirm a break,
failure, or invalidation.

The datasource is recommendation-free. Complete the map first; apply any entry,
risk, BX, fundamental, or portfolio policy only afterward and name that policy
explicitly.

## Zone geometry

For starting anchor `S`, ending anchor `T`, and ratio `r`:

```text
P(r) = T + r × (S − T)
```

The zones are adjacent:

```text
IB or IS               = sorted(P(.618), P(.786))
Smart Money Zone (SMZ) = sorted(P(.786), P(.826))
Optimal Trade Entry    = P(.826)
```

Use `IB` for a bullish low-to-high leg and `IS` for a bearish high-to-low leg.
Do not describe `.618–.826` as SMZ. That is the combined IB/IS plus SMZ entry
area; the course labels only `.786–.826` as Smart Money.

## Read every timeframe independently

Process `4H`, `1D`, `1W`, and `1M` without copying an anchor from one timeframe
to another:

- `1M`: broad structural context;
- `1W`: primary higher-timeframe support and resistance;
- `1D`: intermediate swing map;
- `4H`: recent internal price action.

For each timeframe read `active_map` first and identify:

1. confirmed `supports` and `resistances` selected from tactical, primary, and
   macro hierarchy;
2. `display_ranges` for the strongest overlap, while retaining `range` as the
   full audit union;
3. `role_transitions` that no longer qualify as their original role;
4. `developing_preview` for provisional tactical and structural extensions;
5. raw `legs` and `structural_legs` only when auditing why a source was
   selected or excluded.

Do not reconstruct anchors, revive an `S`-invalidated leg, or let a developing
source displace the confirmed map in the analysis layer. Those decisions are
part of the deterministic datasource.

Do not let `detected_structure.trend` remove the opposite-direction leg. Trend
is one structure fact; the two-sided zone map is another.

## Confirmed versus developing anchors

`confirmed` means both source-timeframe pivots have right-side confirmation.
`developing` means `S` is confirmed but `T` is the current extreme and can
still move.

For each leg report:

- direction and status;
- S/T timestamps, prices, and confirmation timestamps;
- distance in price, percent, and ATR;
- Fib `0/.618/.786/.826/1`;
- SMZ and IB/IS ranges plus the OTE `.826` line;
- current close relation and current-bar overlap for both zones;
- `.826`, `S`, and `T` reference levels.

Older legs remain available as raw context. Discuss selected confirmed sources
first, then role transitions, then developing previews.

## Structure and boundary interpretation

For a bullish low-to-high leg:

- `.618–.786` is the IB support zone;
- `.786–.826` is the deeper SMZ support zone;
- a completed close below the `.826` OTE line is deep-support failure;
- a completed close below `S` invalidates the bullish leg;
- a completed close above `T` confirms bullish continuation.

For a bearish high-to-low leg:

- `.618–.786` is the IS resistance zone;
- `.786–.826` is the deeper SMZ resistance zone;
- a completed close above the `.826` OTE line is deep-resistance failure;
- a completed close above `S` invalidates the bearish leg;
- a completed close below `T` confirms bearish continuation.

A wick records overlap or a possible liquidity sweep. It is not equivalent to
a completed close. A `.826` failure is also not the same as breaking `S`; keep
deep-zone failure and structural invalidation separate.

## Analysis sequence

1. Record current price and whether each source candle may still be open.
2. List monthly and weekly active-map sources for broad structure.
3. List daily and 4H active-map sources for current price action.
4. Describe the alternating swing sequence: higher-high/higher-low,
   lower-high/lower-low, or transition/range.
5. Locate price relative to bullish support and bearish resistance zones:
   - inside bullish IB or SMZ: support is being tested;
   - inside bearish IS or SMZ: resistance is being tested;
   - inside both: compression/conflict;
   - between them: state the next mapped zone above and below.
6. Report `strongest_overlaps` from the cross-timeframe active map as factual
   confluence. Do not treat the full transitive union as one equally strong
   zone or assign invented probability.
7. Build two conditional paths:
   - upside: next resistance, bearish `.826` failure, bearish `S`
     invalidation, then bullish `T` continuation;
   - downside: next support, bullish `.826` failure, bullish `S`
     invalidation, then bearish `T` continuation.
8. If a separate strategy is requested, apply it only after steps 1–7 and keep
   its recommendations outside the datasource.

## IREN anchor example

The point-in-time 2026-08-05 regression demonstrates the required two-sided
map:

```text
4H bearish resistance leg: 43.72 -> 28.93, confirmed
4H bullish support leg:    28.93 -> 42.23, confirmed

1D bullish support leg:    32.22 -> 43.72, confirmed
1D bearish resistance leg: 43.72 -> 28.93, confirmed
1D rebound:                28.93 -> 42.24, developing

1W bullish support leg:    30.76 -> 70.7066, confirmed
1W decline:                70.7066 -> 28.93, developing

1M bullish leg:             5.125 -> 76.87, confirmed
1M bearish leg:             76.87 -> 30.76, confirmed
1M rebound:                 30.76 -> 70.7066, developing
```

The recent weekly bullish leg produces:

```text
IB support:  39.3086–46.0196
SMZ support: 37.7107–39.3086
OTE line:    37.7107
```

The developing weekly bearish leg produces:

```text
IS resistance:  54.7479–61.7664
SMZ resistance: 61.7664–63.4375
OTE line:       63.4375
```

These are reproducible anchor/zone facts, not a prediction that either area
must hold.
