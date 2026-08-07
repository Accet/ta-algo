# Multi-timeframe trend classification

Classify the market before selecting an action. Use only completed candles for
the confirmed label; show unfinished 1D, 1W, or 1M evidence as a developing
preview.

## Required classification

Return all five fields:

1. `secular_context_1M`: bull, bear, bull under pressure, bear in recovery, or
   transition;
2. `primary_regime_1W`: bull trend, bear trend, bullish structure under
   pressure, bearish structure in recovery, or transition;
3. `tactical_phase_1D`: bullish expansion, bearish correction, bearish
   expansion, relief bounce, or transition;
4. `depth_or_location`: shallow, testing higher-timeframe support/resistance,
   deep/under pressure, or unavailable;
5. one plain-language sentence joining the four layers with confirmed monthly
   BX pressure.

Also name the exact completed-close conditions that would end the tactical
phase and invalidate the primary regime.

## Classify 1M and 1W

For each timeframe, start with confirmed structural direction. Use the native
FVB color and price relation to qualify that structure:

- Bull trend: bullish structure, green FVB, and price above or inside the band.
- Bear trend: bearish structure, red FVB, and price below or inside the band.
- Bullish structure under pressure: bullish structure with a red FVB, a
  completed close below a green FVB, or a failed bullish `.826` deep zone while
  bullish `S` remains intact.
- Bearish structure in recovery: bearish structure with a green FVB, a
  completed close above a red FVB, or a failed bearish `.826` deep zone while
  bearish `S` remains intact.
- Transition: structure is unavailable or the confirmed evidence cannot select
  one of the states above.

Use 1M as secular context and 1W as the primary trading regime. When they
disagree, state both. A weekly bear trend inside a monthly bull context is a
cyclical bearish correction, not automatically a secular bear market. A weekly
bull trend inside a monthly bear context is a countertrend recovery, not
automatically a secular bull market.

Use confirmed `active_map` sources to locate support and resistance within
those regimes. Do not let a raw invalidated leg or `developing_preview` flip
the confirmed 1M/1W label. A developing structural extension can describe the
current move's provisional scope, but completed source-timeframe closes and
confirmed BOS/FVB evidence still control regime changes.

Use the monthly-configured FVB on the weekly chart as major higher-timeframe
support or resistance. Its failure raises transition risk but does not replace
the native 1M structure or flip the secular label by itself.

Do not let FVB or BX alone flip structural direction. A `.826` or FVB failure
puts the existing structure under pressure; a completed close beyond its `S`,
or a confirmed opposite break of structure, invalidates it.

## Classify the 1D tactical phase

Use the confirmed 1D structural direction relative to confirmed 1W structural
direction:

| 1W structure | 1D structure | Tactical phase |
|---|---|---|
| Bullish | Bullish | Bullish expansion or continuation |
| Bullish | Bearish | Bearish correction within the weekly bull trend |
| Bearish | Bearish | Bearish expansion or continuation |
| Bearish | Bullish | Relief bounce or recovery attempt within the weekly bear trend |

If the 1W regime is under pressure or in recovery, append `transition risk` to
the tactical phase. If confirmed 1W direction is unavailable, use `transition`
rather than promoting the 1D move to a primary trend.

## Describe correction or bounce depth

For a bearish correction inside a weekly bull structure:

- `shallow`: price remains above both weekly bullish `.618` and a green weekly
  FVB;
- `testing higher-timeframe support`: price is inside the weekly bullish IB or
  deeper SMZ, or inside the weekly green FVB;
- `deep/under pressure`: a completed weekly close is below the bullish `.826`
  or below the green FVB, but bullish `S` remains intact;
- primary trend invalidation: a completed weekly close beyond bullish `S` or a
  confirmed weekly bearish structural flip.

Mirror the rules for a relief bounce inside a weekly bear structure:

- `shallow`: price remains below both weekly bearish `.618` and a red weekly
  FVB;
- `testing higher-timeframe resistance`: price is inside the weekly bearish IS
  or deeper SMZ, or inside the weekly red FVB;
- `deep/in recovery`: a completed weekly close is above bearish `.826` or above
  the red FVB, but bearish `S` remains intact;
- primary trend invalidation: a completed weekly close beyond bearish `S` or a
  confirmed weekly bullish structural flip.

A break beyond bearish Fib `0=T` confirms downside continuation past the prior
low. A break beyond bullish Fib `0=T` confirms upside continuation past the
prior high. Neither event alone defines the 1M secular context.

## Qualify with BX

Append confirmed monthly BX without allowing it to replace structure:

- positive and rising: buyer pressure supports expansion;
- positive but falling: buyers remain positive, but the bull phase is maturing
  or correcting;
- negative and falling: seller pressure supports bearish expansion;
- negative but rising: sellers remain negative, but the bear phase is easing
  and a relief/recovery phase may be developing.

Keep developing monthly BX separate. Use daily volume only to describe
participation quality.

## Output sentence pattern

Use this compact pattern:

```text
Monthly [context]; weekly [primary regime]; daily [tactical phase and depth];
confirmed monthly BX shows [pressure].
```

Example: `Monthly bull context; weekly bull trend; daily bearish correction is
testing weekly support; confirmed monthly BX remains positive but is falling.`
