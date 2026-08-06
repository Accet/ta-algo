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

- Bullish Fib SMZ/IB below price: potential support.
- Bearish Fib SMZ/IS above price: potential resistance.
- OTE `.786–.826`: deepest part of the wider SMZ.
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

SMZ and its nested IB/IS from the same leg count as one source.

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

1. price is rising toward or inside bearish SMZ/IS or a red FVB band;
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

Issue `WATCH_BOUNCE` when price falls toward or inside bullish SMZ/IB or a green
FVB band. Increase importance when weekly/monthly Fib and FVB overlap.

BX confirmation stages:

- negative and falling: sellers still accelerating; do not call a bottom;
- negative and rising: selling pressure is easing; bottoming candidate;
- negative-to-positive cross: early buyer-pressure transition;
- positive and rising: expansion confirmation;
- positive but falling: buyers remain present but correction risk is rising.

Advance to `CONDITIONAL_LONG` only after a completed daily reclaim/reversal and
after naming the support boundary that must hold. List resistance targets in
order. Keep bullish `.826` failure separate from bullish `S` invalidation.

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

Return only one primary action label. Alerts can describe both conditional
paths, but the recommendation must identify which evidence is missing.

## Output scenario table

| Path | Trigger required | First zone | Next targets | Deep-zone failure | Structural invalidation |
|---|---|---|---|---|---|
| Bullish | Exact completed-close event | Nearest resistance | Ordered higher zones | Bullish `.826` | Bullish `S` |
| Bearish | Exact completed-close event | Nearest support | Ordered lower zones, then conditional Fib `0` | Bearish `.826` | Bearish `S` |

Never call a target inevitable. State the timeframe for every close condition.
