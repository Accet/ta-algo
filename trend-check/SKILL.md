---
name: trend-check
description: Analyze one stock or index using the validated Fibonacci market-structure datasource, weekly and monthly-configured Fair Value Bands, monthly BX pressure, and daily volume. Use for single-symbol trend checks, support/resistance maps, rejection or bounce alerts, conditional long/short scenarios, target and invalidation analysis, and questions about whether a rally, correction, breakout, or breakdown has confirmation.
---

# Trend Check

Produce a multi-timeframe thesis and conditional action plan without treating a
single indicator or unfinished candle as a signal.

## Collect or validate inputs

Read [references/input-contract.md](references/input-contract.md). If the user
has not supplied a complete normalized dataset, run:

```bash
python3 trend-check/scripts/collect_trend_data.py NASDAQ:SYMBOL > /tmp/trend-check.json
```

Match the user's chart adjustment (`splits` or `dividends`). Prefer an
exchange-qualified symbol. Do not use 4H data in the thesis or action decision.

## Apply the evidence order

Read [references/decision-framework.md](references/decision-framework.md), then
analyze in this order:

1. Establish 1M and 1W regime from FVB color, price relation to each FVB band,
   and confirmed monthly BX.
2. Map 1W and 1D bullish Fib support and bearish Fib resistance, including
   SMZ, IB/IS, OTE, Fib `0=T`, `.826` failure, and `S` invalidation.
3. Find exact overlaps between independent Fib legs and FVB bands. Count unique
   sources; do not double-count SMZ and its nested IB/IS from one leg.
4. Use monthly BX sign, slope, zero-cross, and T3 relation to describe pressure
   and trend stage. Keep the developing month separate from confirmed BX.
5. Use completed-day volume only. Treat low or falling volume as supporting
   evidence, never as rejection/bounce confirmation by itself.
6. Determine the active scenario and the completed-candle event that would
   confirm or invalidate it.

## Guardrails

- Say `potential resistance`, `potential support`, `rejection candidate`, or
  `bounce candidate`; never say a zone must hold.
- Distinguish wick overlap, completed close, `.826` zone failure, and structural
  invalidation at `S`.
- When support and resistance overlap, label compression/conflict and prefer
  `WAIT` until a completed 1D or 1W resolution.
- Never jump directly to bearish Fib `0` as a short target. List every bullish
  support/FVB band between price and `0`, then make `0` conditional on those
  supports failing.
- Never use a developing weekly/monthly FVB or BX flip as confirmed evidence.
- Do not invent probability, position size, or a stop percentage. If asked for
  a stop, name the chosen structure and timeframe; keep `.826` failure separate
  from `S` invalidation.

## Required output

Return these sections:

1. **Snapshot integrity** — timestamp, adjustment, open/provisional bars, and
   missing inputs.
2. **Trend thesis** — 1M confirmation, 1W primary regime, 1D tactical state.
3. **Immediate map** — ordered resistance above and support below, with exact
   source overlaps.
4. **FVB/BX/volume confirmation** — confirmed first, developing preview second.
5. **Scenario table** — bullish and bearish paths with trigger, targets,
   `.826` failure, and structural invalidation.
6. **Alerts** — concise conditions worth monitoring now.
7. **Recommended action** — exactly one of `WAIT`, `WATCH_REJECTION`,
   `CONDITIONAL_SHORT`, `WATCH_BOUNCE`, or `CONDITIONAL_LONG`, followed by the
   evidence required to advance to an executable setup.

Lead with the conclusion, but keep recommendation and raw facts visibly
separate.
