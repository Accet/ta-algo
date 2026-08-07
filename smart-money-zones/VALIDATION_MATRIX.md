# Fibonacci datasource validation matrix

Snapshot date: 2026-08-07. Raw feed: TradingView BATS regular-session,
split-adjusted OHLCV. Every symbol uses the same default parameters.

## Automated coverage

The complete live run passes 38 tests:

- 30 deterministic tests: mirrored adjacent-zone geometry, Wilder ATR warm-up,
  bullish/bearish anchors, right-side endpoint confirmation, historical-prefix
  stability, normalized two-sided legs, hierarchy, persistent invalidation,
  breach/reclaim ordering, open-bar exclusion, touch episodes, exact-anchor
  deduplication, overlap clustering, lifecycle-governed role transitions,
  directional BOS targets, developing previews, and recommendation-free
  schema;
- 8 TradingView integration methods containing course, IREN, TSLA macro,
  held-out symbol/timeframe subcases, and live structural-leg geometry checks.

Run:

```bash
python3 -m unittest -v
RUN_TV_INTEGRATION=1 python3 -m unittest -v
```

## Course anchor calibration

| Symbol / TF | Direction | S | T | IB/IS .618–.786 | SMZ .786–.826 | OTE .826 |
|---|---|---|---|---|---|---|
| TSLA 1D | Bearish | 2023-07-19, 299.29 | 2023-08-18, 212.36 | IS 266.08–280.69 | 280.69–284.16 | 284.16 |
| TSLA 1D | Bullish | 2024-06-11, 167.41 | 2024-07-11, 271.00 | IB 189.58–206.98 | 185.43–189.58 | 185.43 |

The bearish anchors reproduce the course's approximately 266/281/284 levels.
The bullish anchors reproduce its June-low/July-high example. This validates
the mechanical geometry and anchor detector against those examples; it does
not validate a profitable trading strategy.

## IREN all-timeframe two-sided regression

Point-in-time cutoff: 2026-08-05.

| TF | Direction | Status | S | T |
|---:|---|---|---:|---:|
| 4H | Bearish | Confirmed | 43.72 | 28.93 |
| 4H | Bullish | Confirmed | 28.93 | 42.23 |
| 1D | Bullish | Confirmed | 32.22 | 43.72 |
| 1D | Bearish | Confirmed | 43.72 | 28.93 |
| 1D | Bullish | Developing | 28.93 | 42.24 |
| 1W | Bullish | Confirmed | 30.76 | 70.7066 |
| 1W | Bearish | Developing | 70.7066 | 28.93 |
| 1M | Bullish | Confirmed | 5.125 | 76.87 |
| 1M | Bearish | Confirmed | 76.87 | 30.76 |
| 1M | Bullish | Developing | 30.76 | 70.7066 |

The daily bearish Fib values are also asserted directly in the integration
test, including IS `38.07022–40.55494` and SMZ `40.55494–41.14654`.

The active weekly hierarchy additionally pins:

| Symbol / TF | Scope | Direction | S | T | Purpose |
|---|---|---|---:|---:|---|
| IREN 1W | Primary | Bullish | 14.72 | 76.87 | Prior weekly bull leg and major support |
| IREN 1W | Macro | Bullish | 2.79 | 76.87 | Higher-picture BOS run |
| TSLA 1W | Macro | Bullish | 212.11 | 498.83 | Major support missed by adjacent-only selection |
| TSLA 1W | Developing primary | Bearish | 453.40 | 297.38 | Larger current decline alongside the latest tactical leg |

TSLA's weekly macro entry area is `262.00–321.64`. The corresponding
monthly-bar leg is `214.25→498.83`, with IB `275.15–322.96` and SMZ
`263.77–275.15`.

## Held-out recent-leg matrix

The two-sided/developing selection is pinned independently on daily data at
2026-08-05 and last-completed weekly data at 2026-07-31 for three unrelated
symbols:

| Symbol | TF | Confirmed bullish | Confirmed bearish | Developing |
|---|---:|---|---|---|
| MSFT | 1D | 373.35→405.99 | 405.99→377.39 | Bullish 377.39→499.4399 |
| MSFT | 1W | 356.28→466.32 | 466.32→349.20 | Bullish 349.20→466.84 |
| NVDA | 1D | 197.97→214.39 | 214.39→190.01 | Bullish 190.01→222.22 |
| NVDA | 1W | 164.27→236.54 | 236.54→189.80 | Bullish 189.80→214.39 |
| AMZN | 1D | 225.55→258.0825 | 258.0825→226.16 | Bullish 226.16→287.20 |
| AMZN | 1W | 196.00→278.56 | 278.56→225.55 | Bullish 225.55→273.23 |

An additional weekly BOS-anchor regression covers IREN, MSFT, AMZN, SHOP, and
NVDA, and both historical TSLA directions are pinned on daily bars. The suite
therefore checks multiple symbols, both directions, daily/weekly behavior, all
four IREN timeframes, confirmed legs, and moving developing endpoints.

## Current active-map smoke matrix

On 2026-08-07 the combined Fib/FVB/BX collector completed successfully for
NASDAQ:TSLA, IREN, MSFT, NBIS, and CIFR on `1D/1W/1M`. Every confirmed
`active_map.sources` entry had `structural_status=active` and
`anchor_status=confirmed`; provisional sources appeared only under
`developing_preview`. A separate invariant audit checked 99 confirmed map
sources, 50 previews, 54 clusters, and 1,603 emitted tactical/structural legs.
It found no source/preview leakage, invalid role revival, out-of-union display
range, time-reversed leg, or directionally impossible anchor pair.

| Symbol | Current-map check |
|---|---|
| TSLA | Major support retained; two `.826`-failed weekly bull zones moved to transitions; tactical and larger developing bearish scopes separated |
| IREN | Invalidated old legs excluded; weekly primary and macro bull support retained; failed recent weekly support waits for `.618` reclaim |
| MSFT | Reclaimed weekly resistance moved to `role_transitions` below price |
| NBIS | Current daily/weekly support cluster consolidated without deleting raw sources |
| CIFR | Failed daily support and failed monthly resistance moved to `role_transitions` instead of being revived |

## No-lookahead and live-bar behavior

- Confirmed endpoints require `pivot_right` later source-timeframe bars.
- Confirmed anchors are stable when the detector is rerun on historical
  prefixes.
- Developing endpoints are explicitly provisional and may move.
- Live scans set `last_bar_may_be_open=true`; `--as-of` scans set it `false`.
- Wick overlap is kept separate from completed-close invalidation.

## Signed-in TradingView chart check

Computer Use opened the existing Yevhen Chrome window at the supplied IREN
layout. The visible chart was BATS/NASDAQ IREN on `1W` with the existing Fib
drawings.

- Visible weekly O/H/L was `36.52 / 42.24 / 35.46`, exactly matching the raw
  weekly series.
- The plotted daily/4H bearish retracement aligned with the detector's
  `43.72→28.93` anchors and `.618/.786/.826` boundaries near
  `38.07 / 40.55 / 41.15`.
- The visible price was in/around the lower part of that bearish IS zone,
  matching the raw current-bar overlap fact.
- After the regular session, TradingView's candle legend still displayed its
  `38.57` regular close while the browser title and raw chart socket showed the
  `37.93` post-market quote. O/H/L and all confirmed anchors were unchanged.

That last observation is why live output marks the last bar as potentially
open and why a consumer must not confirm a close-through from it. Historical
`--as-of` regressions avoid this live-quote ambiguity.

The 2026-08-07 signed-in chart check also compared TSLA on `1D` and `1W`:

- the visible daily bearish Fib used `432.86→297.38`; the scanner emitted IS
  `381.11–403.87` and SMZ `403.87–409.29`, matching the chart labels near
  `.618 381.06`, `.786 403.84`, and `.826 409.26`;
- the visible larger developing weekly decline used `453.40→297.38`; the
  scanner emitted IS `393.80–420.01` and SMZ `420.01–426.25`, matching the
  chart's `419.99/426.24` boundaries;
- the visible major bull leg used approximately `214.25→498.83`; the monthly
  source reproduced that pair exactly, while the weekly wick low was more
  precise at `212.11`, explaining the small `.618` difference between the
  manually placed `323.27` and weekly calculated `321.64`.

This was a personal visual assessment of anchor meaning, not only a numeric
socket comparison. The selected current tactical, developing structural, and
major bull scopes corresponded to the distinct Fibs drawn on the chart.

A final read-only NBIS daily chart spot-check compared the existing drawings
without changing them. The visible bullish retracement labels near
`.618 177.89`, `.786 163.71`, and `.826 160.34` matched the collector's
provisional-confirmation leg `145.80→229.47` at `177.76 / 163.71 / 160.36`.
The visible bearish resistance around `.618 198`, `.786 212`, and `.826 216`
also matched the confirmed primary `230.30→145.80` levels
`198.02 / 212.22 / 215.60`. The small outer-label difference is consistent
with manual anchor placement; the course boundaries and structural direction
matched.

## What this validates

- Exact `.618/.786/.826` geometry with adjacent IB/IS and SMZ zones plus the
  `.826` OTE line.
- Simultaneous bullish support and bearish resistance legs.
- Recent-leg preference rather than a single stale structural anchor.
- Persistent filtering of completed-close `S` invalidations.
- Removal of `.826`-failed zones from active support/resistance until a
  completed `.618` reclaim.
- Separate tactical, primary, macro, and developing structural scopes.
- Clean strongest-overlap display ranges without deleting raw source history.
- Identical rules across multiple symbols and daily/weekly timeframes.
- IREN behavior on 4H, daily, weekly, and monthly data.
- Point-in-time confirmation and recommendation-free default output.

## What it does not validate

- Statistical edge, win rate, slippage, gaps, commissions, or sizing.
- That any mapped zone will hold or cause a reversal.
- That the mechanically selected scope will always match an instructor's
  discretionary anchor when several still-valid scopes exist; the hierarchy
  exposes those scopes rather than hiding the choice.
- BX or fair-value-band confirmation; those remain separate algorithms.
- Realized stop fills. The datasource exposes structure boundaries, not orders.
