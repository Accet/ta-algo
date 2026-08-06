# Fibonacci datasource validation matrix

Snapshot date: 2026-08-06. Raw feed: TradingView BATS regular-session,
split-adjusted OHLCV. Every symbol uses the same default parameters.

## Automated coverage

The complete live run passes 22 tests:

- 17 deterministic tests: mirrored nested-zone geometry, Wilder ATR warm-up,
  bullish/bearish anchors, right-side endpoint confirmation, historical-prefix
  stability, normalized two-sided legs, developing endpoints, current
  invalidation boundaries, and recommendation-free schema;
- 5 TradingView integration methods containing course, IREN, and held-out
  symbol/timeframe subcases.

Run:

```bash
python3 -m unittest -v
RUN_TV_INTEGRATION=1 python3 -m unittest -v
```

## Course anchor calibration

| Symbol / TF | Direction | S | T | SMZ .618–.826 | IB/IS .618–.786 | OTE .786–.826 |
|---|---|---|---|---|---|---|
| TSLA 1D | Bearish | 2023-07-19, 299.29 | 2023-08-18, 212.36 | 266.08–284.16 | IS 266.08–280.69 | 280.69–284.16 |
| TSLA 1D | Bullish | 2024-06-11, 167.41 | 2024-07-11, 271.00 | 185.43–206.98 | IB 189.58–206.98 | 185.43–189.58 |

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
test, including SMZ `38.07022–41.14654` and IS ending at `40.55494`.

## Held-out recent-leg matrix

The current two-sided/developing selection is pinned independently on daily and
weekly data for three unrelated symbols:

| Symbol | TF | Confirmed bullish | Confirmed bearish | Developing |
|---|---:|---|---|---|
| MSFT | 1D | 373.35→405.99 | 405.99→377.39 | Bullish 377.39→499.4399 |
| MSFT | 1W | 356.28→466.32 | 466.32→349.20 | Bullish 349.20→501.555 |
| NVDA | 1D | 197.97→214.39 | 214.39→190.01 | Bullish 190.01→222.22 |
| NVDA | 1W | 164.27→236.54 | 236.54→189.80 | Bullish 189.80→223.63 |
| AMZN | 1D | 225.55→258.0825 | 258.0825→226.16 | Bullish 226.16→287.20 |
| AMZN | 1W | 196.00→278.56 | 278.56→225.55 | Bullish 225.55→287.20 |

An additional weekly BOS-anchor regression covers IREN, MSFT, AMZN, SHOP, and
NVDA, and both historical TSLA directions are pinned on daily bars. The suite
therefore checks multiple symbols, both directions, daily/weekly behavior, all
four IREN timeframes, confirmed legs, and moving developing endpoints.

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
- The visible price was in/around the lower part of that bearish SMZ, matching
  the raw current-bar overlap fact.
- After the regular session, TradingView's candle legend still displayed its
  `38.57` regular close while the browser title and raw chart socket showed the
  `37.93` post-market quote. O/H/L and all confirmed anchors were unchanged.

That last observation is why live output marks the last bar as potentially
open and why a consumer must not confirm a close-through from it. Historical
`--as-of` regressions avoid this live-quote ambiguity.

## What this validates

- Exact `.618/.786/.826` geometry with wide SMZ and nested IB/IS/OTE.
- Simultaneous bullish support and bearish resistance legs.
- Recent-leg preference rather than a single stale structural anchor.
- Identical rules across multiple symbols and daily/weekly timeframes.
- IREN behavior on 4H, daily, weekly, and monthly data.
- Point-in-time confirmation and recommendation-free default output.

## What it does not validate

- Statistical edge, win rate, slippage, gaps, commissions, or sizing.
- That any mapped zone will hold or cause a reversal.
- The instructor's discretionary preference for an older swing when several
  mechanically valid swings exist.
- BX or fair-value-band confirmation; those remain separate algorithms.
- Realized stop fills. The datasource exposes structure boundaries, not orders.
