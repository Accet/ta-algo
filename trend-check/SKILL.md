---
name: trend-check
description: Analyze one stock or index using validated Fibonacci market structure, weekly and monthly-configured Fair Value Bands, monthly BX pressure, and daily volume. Use for explicit multi-timeframe trend classification, bull-trend corrections, bear-trend relief bounces, symmetric long and short setups, existing-position management, add-on zones, profit targets, reductions, exits, invalidations, and support/resistance maps.
---

# Trend Check

Produce a multi-timeframe thesis and symmetric long/short position plan without
treating a single indicator or unfinished candle as a signal.

## Collect or validate inputs

Read [references/input-contract.md](references/input-contract.md). If the user
has not supplied a complete normalized dataset, run:

```bash
python3 trend-check/scripts/collect_trend_data.py NASDAQ:SYMBOL > /tmp/trend-check.json
```

Match the user's chart adjustment (`splits` or `dividends`). Prefer an
exchange-qualified symbol. Do not use 4H data in the thesis or action decision.
If the user has a position, collect its direction, average entry, and intended
risk timeframe. If those facts are absent, mark the position as unknown and
keep all entry, add, reduction, and exit plans prospective.

## Apply the evidence order

Read [references/trend-regimes.md](references/trend-regimes.md) and
[references/decision-framework.md](references/decision-framework.md), then analyze
in this order:

1. Classify the 1M secular context, 1W primary regime, and 1D tactical phase.
   State one plain-language trend description and the exact conditions that
   would change it.
2. Map 1W and 1D bullish Fib support and bearish Fib resistance, including
   adjacent IB/IS `.618–.786`, SMZ `.786–.826`, the `.826` OTE line, Fib
   `0=T`, `.826` failure, and `S` invalidation. Consume `fib_active_map`; do not
   reconstruct anchors or revive excluded raw legs.
3. Use cluster `display_ranges` for strongest overlaps and `range` only as the
   auditable union. Count unique sources; do not count adjacent IB/IS and SMZ
   from one leg as independent confluence sources.
4. Use monthly BX sign, slope, zero-cross, and T3 relation to describe pressure
   and trend stage. Keep the developing month separate from confirmed BX.
5. Use completed-day volume only. Treat low or falling volume as supporting
   evidence, never as rejection/bounce confirmation by itself.
6. Build both long and short plans with entry confirmation, add-on conditions,
   ordered targets, deep-zone failure, and structural exit.
7. If a position exists, compare its entry and risk timeframe with those plans
   and select one position-management action.

## Guardrails

- Say `potential resistance`, `potential support`, `rejection candidate`, or
  `bounce candidate`; never say a zone must hold.
- Distinguish wick overlap, completed close, `.826` zone failure, and structural
  invalidation at `S`.
- Keep `developing_preview` separate from confirmed support/resistance. It can
  raise an alert but cannot confirm a trigger, regime change, or invalidation.
- Treat `failed-support-overhead` and `reclaimed-resistance-below` as role
  transitions, not as their original support/resistance role.
- Do not replace `display_ranges` with the wider transitive cluster union when
  several sources overlap.
- When support and resistance overlap, label compression/conflict and prefer
  `WAIT` until a completed 1D or 1W resolution.
- Never jump directly to bearish Fib `0` as a short target. List every bullish
  support/FVB band between price and `0`, then make `0` conditional on those
  supports failing.
- Never use a developing weekly/monthly FVB or BX flip as confirmed evidence.
- Never infer the primary bull or bear trend from 1D alone. Use 1M for secular
  context, 1W for the primary regime, and 1D for expansion, correction, or
  relief-bounce phase.
- Always provide both long and short plans. A bearish regime can make a long
  conditional, but it cannot remove the long-side support, trigger, targets,
  and invalidations; mirror this rule in a bullish regime.
- Never recommend adding merely because price moved against the position. Add
  only after a completed support/reclaim or breakout/retest event while the
  chosen structure remains valid and there is room before the next target.
- Distinguish an initial entry, an add, a partial reduction at a target, a
  deep-zone failure exit, and structural invalidation. Do not collapse them
  into one stop or recommendation.
- If position direction or average entry is unknown, do not claim `HOLD`,
  `ADD`, `REDUCE`, or `EXIT`; report prospective levels instead.
- Do not invent probability, position size, or a stop percentage. If asked for
  a stop, name the chosen structure and timeframe; keep `.826` failure separate
  from `S` invalidation.

## Required output

Return these sections:

1. **Snapshot integrity** — timestamp, adjustment, open/provisional bars, and
   missing inputs.
2. **Trend classification** — 1M secular context, 1W primary regime, 1D
   tactical phase, one plain-language description, current correction/bounce
   depth, BX pressure qualifier, and exact phase-change and primary-regime
   invalidation conditions.
3. **Immediate map** — ordered resistance above and support below, with exact
   source overlaps.
4. **FVB/BX/volume confirmation** — confirmed first, developing preview second.
5. **Long plan** — initial trigger, support that must hold, pullback and
   breakout add-on conditions, ordered price targets, partial-reduction zones,
   `.826` failure, and structural exit at bullish `S`.
6. **Short plan** — mirrored entry, add, target, reduction, failure, and exit
   plan using bearish structure.
7. **Current-position plan** — position facts and exactly one management action;
   say `position not supplied` when it is unknown.
8. **Alerts** — concise completed-close conditions worth monitoring now.
9. **Recommended action** — return exactly one label consistent with position
   state. For no supplied position use `WAIT`, `WATCH_REJECTION`,
   `CONDITIONAL_SHORT`, `WATCH_BOUNCE`, or `CONDITIONAL_LONG`. For an existing
   position use `HOLD_LONG`, `ADD_LONG`, `REDUCE_LONG`, `EXIT_LONG`,
   `HOLD_SHORT`, `ADD_SHORT`, `REDUCE_SHORT`, or `EXIT_SHORT`.

Lead with the conclusion, but keep recommendation and raw facts visibly
separate.
