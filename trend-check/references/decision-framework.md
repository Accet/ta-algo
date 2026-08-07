# Trend-check decision framework

## Roles of the evidence

```text
Fib     = location, targets, failure boundary, structural invalidation
FVB     = regime and dynamic support/resistance band
BX      = buyer/seller pressure and stage of the move
Volume  = participation quality
```

Do not let BX or volume move a Fib anchor. Do not let a Fib touch override an
opposing higher-timeframe FVB regime without confirmation.

## Zone interpretation

- Bullish Fib IB `.618–.786` and deeper SMZ `.786–.826` below price: potential
  support.
- Bearish Fib IS `.618–.786` and deeper SMZ `.786–.826` above price: potential
  resistance.
- OTE is the `.826` boundary of SMZ, not a third range.
- Green FVB below/around price: dynamic support candidate.
- Red FVB above/around price: dynamic resistance candidate.
- A reclaimed red band or failed green band changes its immediate role; always
  state price relation.

Report exact intersections. Classify confluence without probability:

```text
single       one independent zone source
confluence   two independent sources overlap
major        three or more sources across at least two timeframes overlap
```

Adjacent IB/IS and SMZ from the same leg count as one source.

Read the collector's deterministic `fib_active_map` directly:

- confirmed `supports` and `resistances` are the decision surface;
- `display_ranges` are the strongest simultaneous overlaps;
- `range` is the full connected union and may contain weaker gaps;
- `role_transitions` no longer have their original support/resistance role;
- `developing_preview` is provisional and cannot confirm an action.

Do not reconstruct an anchor from raw bars or select an excluded historical
leg in the skill. If the active map is missing or internally inconsistent,
stop short of a recommendation and report a datasource error.

## Higher-timeframe regime matrix

| Weekly FVB | Monthly FVB | Confirmed monthly BX | Interpretation |
|---|---|---|---|
| Green | Green | Positive and rising | Aligned expansion; pullbacks toward green FVB/Fib support are bounce candidates. |
| Green | Green | Positive but falling | Bullish regime with maturing pressure; correction risk is increasing. |
| Green | Red | Any | Weekly countertrend rally inside monthly resistance until monthly band is reclaimed. |
| Red | Red | Negative and falling | Aligned downtrend; rallies into red FVB plus bearish Fib are rejection candidates. |
| Red | Green | Negative and falling | Correction within a longer bullish regime, but sellers still control the current phase. |
| Red | Green | Negative and rising | Bottoming candidate only near monthly-green/Fib support; require a daily reclaim or reversal. |
| Red | Green | Crosses positive and rises | Early recovery candidate; require weekly FVB improvement or resistance-band reclaim. |

When confirmed and developing states disagree, use the confirmed state for the
thesis and label the developing state as a preview.

## Resistance and rejection path

Issue `WATCH_REJECTION` when all location facts hold:

1. price is rising toward or inside bearish IS or the deeper bearish SMZ, or a
   red FVB band;
2. the zone overlaps another weekly/monthly source or sits in the direction of
   the higher-timeframe regime;
3. completed-day volume is low/falling, or BX buyer pressure is weakening.

Low volume means the approach lacks participation; it does not prove rejection.

Advance to `CONDITIONAL_SHORT` only after a completed daily rejection event,
such as:

- wick/close enters resistance and the candle closes back below its lower
  boundary;
- price closes below a clearly named daily reversal level after the touch;
- red FVB remains overhead and BX does not turn materially upward.

List downside levels in order:

1. nearest bullish Fib/FVB support;
2. next lower confluence band;
3. bearish Fib `0=T` only if intervening supports fail;
4. structural invalidation for the short thesis: bearish `.826`, then bearish
   `S`, according to the selected risk horizon.

## Support and bounce path

Issue `WATCH_BOUNCE` when price falls toward or inside bullish IB or the deeper
bullish SMZ, or a green FVB band. Increase importance when weekly/monthly Fib
and FVB overlap.

BX confirmation stages:

- negative and falling: sellers still accelerating; do not call a bottom;
- negative and rising: selling pressure is easing; bottoming candidate;
- negative-to-positive cross: early buyer-pressure transition;
- positive and rising: expansion confirmation;
- positive but falling: buyers remain present but correction risk is rising.

Advance to `CONDITIONAL_LONG` only after a completed daily reclaim/reversal and
after naming the support boundary that must hold. List resistance targets in
order. Keep bullish `.826` failure separate from bullish `S` invalidation.

## Symmetric position construction

Always produce both playbooks, even when one is countertrend.

### Long entry and adds

Require an active bullish structure and one completed-candle trigger:

- support/reclaim entry: price tests confirmed bullish Fib or green FVB
  support and closes back above a named boundary;
- breakout entry: price closes above named bearish Fib/FVB resistance and has
  acceptable room to the next resistance.

Permit `ADD_LONG` only when a long position is supplied, its chosen bullish
structure is still valid, and one of these events completes:

- a pullback holds the same or a higher confirmed support and closes back
  above it;
- broken resistance is retested from above and holds as support;
- price clears the next resistance on a completed close and the next target is
  not immediately overhead.

Do not add while price is below the selected failure boundary, inside an
unresolved resistance zone, or solely because the position has a loss.

### Short entry and adds

Mirror the long rules. Require confirmed bearish structure plus either a
completed rejection from bearish Fib/red FVB resistance or a completed
breakdown and failed retest of support. Permit `ADD_SHORT` only while the
selected bearish structure remains valid and resistance holds or broken
support is retested from below. Do not add inside unresolved support or solely
because price moved against the short.

BX and volume may confirm entry/add quality but never create an add by
themselves.

## Targets, reductions, and exits

For a long, order targets upward:

1. nearest bearish Fib or red FVB resistance;
2. next independent confluence zone;
3. bullish Fib `0=T` when it is above price and intervening resistance has
   been addressed;
4. higher-timeframe resistance or FVB deviation only after the active band is
   reclaimed.

For a short, mirror the ladder through bullish Fib/green FVB support, using
bearish Fib `0=T` only after intervening support fails.

At each target, identify whether the plan calls for holding, a partial
reduction, or final exit. Never invent a reduction percentage. Treat opposite
BX pressure as evidence for protecting a remainder, not as a price target.

Provide two distinct failure models for each direction:

- tactical/deep-zone exit: completed close beyond the chosen leg's `.826` on
  the named timeframe;
- structural exit: completed close beyond that leg's starting anchor `S` on
  its timeframe.

Use the user's intended risk timeframe to choose between these models. If it
is unknown, report both and do not select one silently. A wick is an alert, not
a close-based exit, unless the user explicitly supplied an intrabar hard stop.

## Existing-position action

When position state is complete, choose one action:

- `HOLD_LONG` or `HOLD_SHORT`: thesis valid, no add trigger, and no target or
  failure event requires action;
- `ADD_LONG` or `ADD_SHORT`: the corresponding add event completed and the
  position remains structurally valid;
- `REDUCE_LONG` or `REDUCE_SHORT`: price reached an opposing target/confluence,
  participation weakened, or reward to the next target became poor;
- `EXIT_LONG` or `EXIT_SHORT`: the selected failure model or structural
  invalidation completed.

Do not convert an existing-position decision into `WAIT`; state the position
action and separately describe the opposite setup.

## Breakdown path

A completed close beyond `.826` means the deep Fib zone failed. It does not
invalidate the leg until price closes beyond `S` on that leg's timeframe.

When support fails:

1. downgrade the bounce scenario;
2. locate the next lower bullish Fib or green FVB band;
3. check whether monthly BX seller pressure is accelerating;
4. use bearish Fib `0=T` as a conditional target only when no unresolved
   higher-timeframe support remains above it.

## Conflict and action selection

Return `WAIT` when:

- bullish support and bearish resistance overlap around price;
- weekly and monthly regimes conflict without improving BX;
- only an unfinished candle supplies the trigger;
- price is between zones with poor reward to the next opposing zone.

For a flat or unknown position, return only one setup label. For a supplied
position, return only one existing-position label. Alerts and the two
playbooks can describe both paths, but the recommendation must identify the
completed evidence or missing trigger.

## Output position tables

| Plan | Initial trigger | Add condition | Targets/reductions | Deep-zone exit | Structural exit |
|---|---|---|---|---|---|
| Long | Exact completed bullish event | Support hold or breakout/retest | Ordered resistance ladder | Bullish `.826` close | Bullish `S` close |
| Short | Exact completed bearish event | Resistance hold or breakdown/retest | Ordered support ladder | Bearish `.826` close | Bearish `S` close |

Never call a target inevitable. State the timeframe for every close condition.
