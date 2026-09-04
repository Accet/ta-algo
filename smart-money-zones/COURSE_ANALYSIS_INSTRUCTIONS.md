# Course-aligned Fibonacci datasource analysis instructions

## Start with source facts

State the scan timestamp, feed/exchange, adjustment mode, and requested
timeframes. Read `source.last_bar_may_be_open` before interpreting any current
close. An unfinished daily, weekly, or monthly candle cannot confirm a break,
failure, or invalidation.

Complete the structural map first. Signal stages describe location and
confirmation; apply position sizing or portfolio policy only afterward.

## Zone geometry

For starting anchor `S`, ending anchor `T`, and ratio `r`:

```text
P(r) = T + r × (S − T)
```

The zones are adjacent:

```text
Smart Money Zone (SMZ) = sorted(P(.618), P(.786))
IB or IS               = sorted(P(.786), P(.826))
Optimal Trade Entry    = P(.826)
```

Use `IB` for a bullish low-to-high leg and `IS` for a bearish high-to-low leg.
Do not describe `.618–.826` as SMZ. That is the combined SMZ plus IB/IS entry
area; the course labels `.618–.786` as the wider Smart Money Zone and
`.786–.826` as the narrower/deeper institutional buying or selling zone.

## Read the actionable hierarchy

Calculate each timeframe independently, then analyze only:

- `1M`: confirmed direction as secular context, with no default Fib zones;
- `1W` macro: broad governing cycle confirmed by the strict 3-left/3-right
  wick fractal;
- `1W` trend: later primary weekly support/resistance leg confirmed by an
  isolated 2-left/2-right wick fractal;
- `1W` internal: newest responsive close-confirmed controller whose Fib
  coordinates still use wick extremes;
- `1D` tactical: entry and rejection timing.

For each timeframe read `active_map` first and identify:

1. `analysis_hierarchy.weekly_structure_ancestry` with one macro, trend, and
   internal controller per direction, plus daily tactical sources;
2. `macro_context.weekly_external`, including whether its
   `decision_usage` is context-only or promoted;
3. `suppressed_sources` only when debugging why an older same-endpoint anchor
   is absent;
4. confirmed `supports` and `resistances` under `structure_surface`;
5. causal defended/rejected and progressive reclaim sources, only when their
   reaction begins after anchor confirmation;
6. `display_ranges` for strongest overlap and `zone_overlaps` for exact
   SMZ/IB/IS intersections, while retaining `range` as the full audit union;
7. `role_transitions` that no longer qualify as their original role;
8. `extension_state` for a direction whose old `T` broke while the replacement
   endpoint is still unconfirmed; it deliberately has no numeric anchor;
9. raw `legs` and `structural_legs` only when auditing why a source was
   selected or excluded.

Do not reconstruct anchors, revive an `S`-invalidated leg, or let a developing
source displace the confirmed map in the analysis layer. Those decisions are
part of the deterministic datasource.

Do not let `detected_structure.trend` remove the opposite-direction leg. Trend
is one structure fact; the two-sided zone map is another.

Do not let the newest daily or internal weekly leg hide the external weekly
structure. External bullish support and internal bearish resistance can remain
valid in parallel. Place current price in premium or discount relative to the
external weekly leg before interpreting the tactical move.

## Confirmed versus developing anchors

For macro structure, `confirmed` means both weekly wick pivots have the strict
right-side confirmation, three bars by default. A trend anchor must expose its
independent `role_confirmation` with two wick bars on each side. A nested
weekly internal source uses one completed weekly close on each side to validate
the turn. Its Fib `S/T` price is the wick extreme across the candidate and
confirmation weeks, not the validation close. Read `role_confirmation` or
`validation.S/T` for the role being reported.

For the internal role, the validation close is also the responsive structure
boundary. After the leg confirms, the first completed weekly close below a
bullish `S.validation_close` or above a bearish one removes that internal
controller immediately. Do not wait for a new opposing pivot. Keep the wick
`S` only as the separate Fib-origin boundary and diagnostic history.

`developing` means `S` is confirmed but `T` is the current extreme and can
still move.

Report numeric levels only for confirmed active legs:

- direction and status;
- S/T timestamps, prices, and confirmation timestamps;
- distance in price, percent, and ATR;
- Fib `0/.618/.786/.826/1`;
- SMZ and IB/IS ranges plus the OTE `.826` line;
- current close relation and current-bar overlap for both zones;
- `.826`, `S`, and `T` reference levels.

Older, consumed, and developing legs remain diagnostic. Never promote their
prices or count them as confluence. If `T` breaks before a new endpoint
confirms, report only the state and direction.

Report only the selected macro, trend, and internal controllers in normal
analysis. When weekly internal legs share direction and `T`, the latest
protected `S` controls; older starts remain diagnostic. If the newest internal
controller is close-invalidated, do not fall back to an older higher low/lower
high.

## Structure and boundary interpretation

For a bullish low-to-high leg:

- `.618–.786` is the wider SMZ support zone;
- `.786–.826` is the narrower/deeper IB support zone;
- a completed close below the `.826` OTE line is deep-support failure;
- a completed close below `S` invalidates the bullish leg;
- a completed close above `T` confirms bullish continuation.

For a bearish high-to-low leg:

- `.618–.786` is the wider SMZ resistance zone;
- `.786–.826` is the narrower/deeper IS resistance zone;
- a completed close above the `.826` OTE line is deep-resistance failure;
- a completed close above `S` invalidates the bearish leg;
- a completed close below `T` confirms bearish continuation.

A wick records overlap or a possible liquidity sweep. It is not equivalent to
a completed close. A `.826` failure is also not the same as breaking `S`; keep
deep-zone failure and structural invalidation separate.

## Analysis sequence

1. Record current price and whether each source candle may still be open.
2. State the weekly macro cycle. Show its zones in
   the immediate map only when `decision_usage.decision_eligible` is true.
3. State weekly trend and internal controllers from
   `weekly_structure_ancestry`, including strict/nested confidence where useful.
   Do not list unassigned or suppressed nested candidates outside debug mode.
4. List daily tactical sources without allowing them to replace weekly layers.
5. Describe the alternating swing sequence: higher-high/higher-low,
   lower-high/lower-low, or transition/range.
6. Locate price relative to bullish support and bearish resistance zones:
   - inside bullish IB or SMZ: support is being tested;
   - inside bearish IS or SMZ: resistance is being tested;
   - inside both: compression/conflict;
   - between them: state the next mapped zone above and below.
7. Report `decision_overlap` and the relevant `zone_overlaps` from the
   cross-timeframe active map as factual confluence. Do not treat the full
   transitive union as one equally strong zone or assign invented probability.
8. State whether any governing source causally defended/rejected price, its
   deepest retracement level, and whether price reached `ib-reclaimed`,
   `smz-reclaimed`, `fully-reclaimed`, or continued through `T` afterward.
9. Apply the signal stage, then build two conditional paths:
   - SMZ reached is a strong location alert; deeper IB/IS is entry watch;
   - confirm long only after a daily reaction low and break above the lower high;
   - confirm trim/short only after a daily reaction high and break below the
     higher low;
   - upside: next resistance, bearish `.826` failure, bearish `S`
     invalidation, then bullish `T` continuation;
   - downside: next support, bullish `.826` failure, bullish `S`
     invalidation, then bearish `T` continuation.
10. If a separate strategy is requested, apply it only after steps 1–9 and keep
   its recommendations outside the datasource.

## IREN hierarchy example

The validated hierarchy demonstrates the required parallel map:

```text
1W external bull support: 14.72 -> 76.87, confirmed
1W internal bear resistance: 70.7066 -> 28.93, confirmed
1D tactical bull support: 28.93 -> 49.185, confirmed
```

The weekly external bull produces:

```text
SMZ support: 28.0201–38.4613
IB support:  25.5341–28.0201
OTE line:    25.5341
```

The confirmed weekly internal bear produces:

```text
SMZ resistance: 54.7479–61.7664
IS resistance:  61.7664–63.4375
OTE line:       63.4375
```

These are reproducible anchor/zone facts, not a prediction that either area
must hold.
