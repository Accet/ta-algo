# Fibonacci decision framework

## Zone roles

```text
bullish SMZ .618-.786   strong support location
bullish IB  .786-.826   deeper entry-watch location
bearish SMZ .618-.786   strong resistance location
bearish IS  .786-.826   deeper trim/short-watch location
.826                    zone failure on completed parent-timeframe close
S                       structural invalidation on completed parent-timeframe close
T / Fib 0               continuation level or later target
```

After a prior `.826` failure, restoration is progressive on completed source-
timeframe closes: `.826`=`ib-reclaimed`, `.786`=`smz-reclaimed`, and
`.618`=`fully-reclaimed`. These stages restore the directional role with
increasing confidence; they do not erase the recorded failure history.

The wider SMZ and adjacent deeper IB/IS belong to one anchor and count as one
source. Read weekly roles only from the independent confirmation layers: macro
3/3 wick, trend 2/2 wick, and internal 1/1 completed-close validation with wick
Fib coordinates. A nested source never fills an empty strict slot.
Same-direction internal anchors sharing `T` count as one decision family,
represented by the latest protected `S`. Confluence counts only unique records in
`fib_active_map.sources`; macro-context and suppressed sources are excluded
unless the external source is explicitly promoted. Use cluster
`decision_overlap` for the exact segment nearest price and `zone_overlaps` to
name whether each contributor is SMZ or IB/IS. `display_ranges` is the strongest
source-level fallback; `range` is only the auditable connected union.

Matching prices do not automatically create multi-timeframe confluence. If a
wick `S/T` pair remains active under `daily_tactical` after its weekly internal
record was close-invalidated, report the daily zones and lifecycle normally but
do not call them weekly support/resistance or count them as weekly confirmation.

## Execution styles

Use `location-first` unless the user asks for a confirmation-first plan:

- **Location-first:** treat a test of a confirmed active SMZ as an anticipatory
  starter location and deeper SMZ/IB or SMZ/IS as the preferred entry/add
  location. A reversal break is not required, but a specific failure boundary
  and adequate reward to the next opposing zone are required.
- **Confirmation-first:** wait for the confirmed daily reaction pivot and
  break of structure before entry.
- **Staged:** enter partially at the location and reserve a later tranche for a
  confirmed reaction. Never prescribe tranche sizes unless the user supplies
  them.

A `ZONE_LONG` or `ZONE_SHORT` is a valid location call, not a claim that the
reversal is confirmed. Grade it using source freshness, weekly hierarchy,
confluence, distance to opposing structure, and whether the selected failure
rule remains intact.

## Long path

1. Identify the nearest decision-active bullish internal, then trend, weekly
   support from `weekly_structure_ancestry`, plus daily tactical support.
   Include macro support only when its `decision_usage` promotes it; otherwise
   retain it as macro invalidation context.
2. On first SMZ entry, report `STRONG_SUPPORT_REACHED`; in location-first mode
   this can become `ZONE_LONG`. On deeper SMZ/IB entry, increase the location
   quality and treat it as the preferred entry/add area. If the bar is open,
   mark the location provisional.
3. Keep `BUY_CONFIRMED` separate: a daily reaction low confirmed by the
   configured right-side candles, followed by a completed daily break above
   the relevant lower high. For a confirmation entry, require that break to be
   the latest completed daily bar; do not act on `historical-confirmation`.
4. For location entry risk, show the selected leg `S` and the governing weekly
   `.826`. The default swing rule is two consecutive completed daily closes
   below that weekly `.826`; use a supplied/computable volatility buffer when
   available. After a reaction confirms, also show it as the tactical stop.
   Report parent `S` separately as structural invalidation.
5. Order targets upward: nearest bearish SMZ/IS, next independent resistance,
   then bullish `T` only after intervening resistance resolves.
6. In location-first mode, add at a newly reached deeper SMZ/IB or a repeated
   defended test while the chosen parent structure and stop remain valid. A
   confirmed higher-support hold is another add route. Use breakout/retest only
   as a later continuation add when room remains before resistance; do not make
   it the default add.
7. Trim at named resistance/target zones. Exit tactically when the confirmed
   reaction low fails; exit the parent thesis on the selected `.826` or `S`
   rule according to the supplied risk horizon.

## Short path

Mirror the long path:

1. map decision-active bearish internal, then trend, resistance from
   `weekly_structure_ancestry`; include macro resistance only when its
   `decision_usage` promotes it;
2. `STRONG_RESISTANCE_REACHED` at SMZ can become `ZONE_SHORT` in
   location-first mode; deeper SMZ/IS is the preferred entry/add location;
3. keep `TRIM_OR_SHORT_CONFIRMED` separate: confirmed daily reaction high plus
   a completed break below the relevant higher low, with
   `is_current_trigger=true` for a confirmation short;
4. for location risk, show the selected leg `S`, bearish weekly `.826`, and the
   chosen consecutive-close/buffer rule; after reaction confirmation also show
   the daily high as tactical stop;
5. target each lower bullish support in order before using bearish `T`;
6. add at a newly reached deeper SMZ/IS or repeated defended resistance in
   location-first mode; breakdown/retest is a secondary continuation add only
   when reward remains;
7. cover/trim at named supports and exit on the selected failure rule.

## Signal-to-action mapping

| Datasource stage | Flat/unknown position | Existing position |
|---|---|---|
| No zone nearby | `WAIT` | Hold only if its supplied structure is valid |
| Strong SMZ reached | `ZONE_LONG`/`ZONE_SHORT` in location-first; watch in confirmation-first | Location add candidate only when position and risk facts are supplied |
| Deeper IB/IS reached | Preferred `ZONE_LONG`/`ZONE_SHORT` location | Preferred location add candidate while the selected failure rule remains intact |
| Daily confirmation completed | `CONDITIONAL_LONG` or `CONDITIONAL_SHORT` | Entry/add only if reward remains before next zone |
| `.826` failed | Downgrade that setup | Apply the chosen zone-failure rule |
| `S` failed | Structure invalidated | Exit that structure's thesis |

Do not infer position state. If the user has not supplied direction, average
entry, and risk timeframe, describe both paths prospectively.

## Add, trim, and exit rules

An add requires a new setup event, not merely a lower or higher price:

- location-first long add: price newly reaches deeper confirmed SMZ/IB or a
  previously reached zone produces a new defended test;
- location-first short add: price newly reaches deeper confirmed SMZ/IS or a
  previously reached zone produces a new rejection test;
- confirmation-first add: higher/lower structure confirms or a breakout/
  breakdown retests successfully.

Do not default to a breakout add when it occurs directly below resistance or
above support. Do not add after the chosen failure boundary has closed through.
Never invent an add size or trim percentage.

## Stop selection for location entries

Always separate these choices:

- **Tactical:** confirmed daily reaction pivot, once one exists.
- **Leg invalidation:** completed close beyond the selected leg `S`.
- **Internal market-structure invalidation:** completed weekly close beyond
  the selected internal leg's `S.validation_close`; this removes the internal
  setup even when the wick-origin `S` survives.
- **Swing thesis failure:** by default, two consecutive completed daily closes
  beyond the governing weekly `.826`, optionally beyond a supplied/computable
  ATR or beta-adjusted buffer.
- **Macro invalidation:** completed parent-timeframe close beyond the governing
  parent `S`.

State which one governs the proposed trade. Do not convert a beta mention into
a made-up formula. If beta/ATR is absent, give the exact raw boundary and say
that the buffer is uncomputed. A consecutive-close condition is a thesis exit
rule, not protection from an intraday gap.

At every opposing zone specify one of: watch, initial entry condition, add
condition, partial trim, final target, tactical failure, zone failure, or
structural invalidation. A zone is never described as guaranteed to hold.

## Conflicts

Use `WAIT` when confirmed support and resistance overlap current price, only an
open candle provides the trigger, the relevant endpoint is still extending, or
reward to the next opposing zone is insufficient to justify a new entry.

Never revive an old candidate because it makes a preferred thesis look better.
Only `sources`, `structure_surface`, and `decision_surface` are actionable.
`analysis_hierarchy` supplies structural context, while `macro_context` and
`suppressed_sources` are non-actionable unless an external record explicitly
has `decision_usage.decision_eligible=true`. Excluded and raw arrays are
diagnostic.
