# Fibonacci structure hierarchy

## Classify the cycle

Use this fixed hierarchy:

```text
1M confirmed direction   secular context only
1W macro structure       broad governing bull or bear cycle
1W trend structure       later primary weekly support/resistance leg
1W internal structure    newest close-confirmed higher low/lower high controller
1D internal/tactical     active daily support/resistance, entry, trim, and exit timing
```

Read these roles from `weekly_structure_ancestry`; do not reconstruct them from
raw candidates. The macro structure is the strongest cycle support or
resistance. A bullish macro `S` failure ends that bull structure; a bearish
macro `S` failure ends that bear structure. Preserve it under `macro_context`,
but do not place its mature, distant zone beside current levels unless its
`decision_usage` promotes it.

Bullish and bearish weekly ancestry can coexist. Within a direction, emit at
most one macro, trend, and internal controller. The newest confirmed internal
leg controls responsive structure without being relabeled strict; older nested
higher lows/lower highs are diagnostic, not additional decision zones. For
example, a macro weekly bull can retain major support while later bearish trend
or internal ancestry maps premium resistance. That bear does not invalidate
the macro bull unless price closes beyond the macro bullish `S` or a replacement
macro bearish structure confirms.

Weekly macro pivots use three-left/three-right wick fractals by default.
Weekly trend pivots use an isolated two-left/two-right wick fractal: first
choose the newest structurally significant confirmed endpoint family, then its
latest protected S. That stream cannot alter macro. Nested internal pivots use
one completed weekly close on each side, but Fib geometry still starts and ends
at the corresponding wick extremes. A close confirms the anchor; it does not
become the anchor price.

After confirmation, internal market structure remains valid only while every
completed weekly close respects the `S` validation close. A break removes the
internal controller immediately without waiting for a new 1/1 pivot. The wick
`S` continues only as a separate Fib-origin invalidation reference.

## Cycle stages

Classify from weekly macro direction and newest internal direction when
available, otherwise trend direction. Always report the three ancestry roles
separately before the effective stage:

| Weekly macro | Effective trend/internal | Stage |
|---|---|---|
| Bullish | Bullish | Bullish-cycle expansion |
| Bullish | Bearish | Bullish-cycle correction |
| Bearish | Bearish | Bearish-cycle expansion |
| Bearish | Bullish | Bearish-cycle relief rally |
| Missing | Any | Transition |

If support and resistance overlap current price, label compression. If the
latest internal endpoint was exceeded but its replacement is not confirmed,
append `extending`; do not print its tentative anchor.

## Premium and discount

Measure price against the weekly macro leg using
`P(r)=T+r*(S-T)`:

- bullish macro: deeper ratios are discount; SMZ/IB are major support;
- bearish macro: deeper ratios are premium; SMZ/IS are major resistance;
- a move beyond `.826` is zone failure, not structural invalidation;
- a completed weekly close beyond `S` invalidates the macro structure.

## Daily phase

Daily structure cannot define the governing cycle. It answers whether an entry
or rejection has confirmed:

- long: a reaction low forms after support is touched, becomes a confirmed
  daily pivot, and price completes a break above the relevant lower high;
- trim/short: a reaction high forms after resistance is touched, becomes a
  confirmed daily pivot, and price completes a break below the relevant higher
  low.

Until that event, SMZ and IB/IS are not reversal-confirmed. In location-first
execution they can still be traded as anticipatory, risk-defined locations;
in confirmation-first execution they remain watch alerts. Never use a zone
touch to claim that reversal has already occurred. After the trigger bar is no
longer the latest completed daily bar, retain the event as historical
confirmation but do not present it as a fresh confirmation entry.

When a state-only daily extension and a confirmed daily source disagree, use
the event with the later confirmation timestamp. A stale extension cannot
override a newer confirmed structure.

Always report the confirmed bullish and bearish `daily_tactical` records after
the weekly ancestry, using a separate **1D internal/tactical** label. Include
their exact anchors, zones, signal state, `.826`, and `S` invalidation, or say
that a direction has no confirmed daily source. If the same `S/T` pair was
close-invalidated in weekly internal structure, retain an independently active
daily record only as daily evidence; it cannot restore or confirm the weekly
role.

## Exact change conditions

Always state:

- the daily reaction level that would confirm or fail the tactical setup;
- parent `.826`, which fails the selected zone;
- parent `S`, which invalidates that structure;
- opposing weekly internal SMZ/IB/IS and `T` levels that price must clear before
  the next target becomes active.
- whether macro/trend/internal used 3/3 wick, 2/2 wick, or 1/1 close
  confirmation, and for nested sources the close-validation price versus wick
  Fib anchor when relevant.
