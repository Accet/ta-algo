# Fibonacci datasource validation matrix

Snapshot date: 2026-09-03. Raw feed: TradingView BATS regular-session,
split-adjusted OHLCV. Every symbol uses the same default parameters.

## Automated coverage

The Fib-only suite passes 81 tests:

- 54 deterministic tests: mirrored course-correct zone geometry, Wilder ATR warm-up,
  bullish/bearish anchors, right-side endpoint confirmation, historical-prefix
  stability, normalized two-sided legs, hierarchy, persistent invalidation,
  breach/reclaim ordering, open-bar exclusion, touch episodes, exact-anchor
  deduplication, overlap clustering, lifecycle-governed role transitions,
  directional BOS targets, developing previews, candidate scoring, structural
  role retention, scope-specific ranking, completed-session detection,
  invalidated-candidate exclusion, causal-reaction timing, symmetric skipped-
  extreme filtering, structure layers/governing surfaces, endpoint-consumption
  and extension-state cleanup, current-versus-historical confirmation, and
  recommendation-free schema, completed-close weekly internal validation,
  wick-based internal Fib geometry, strict/nested hierarchy separation, and
  close-only internal invalidation, same-endpoint internal supersession, and
  external-context promotion gating;
- 21 TradingView integration methods containing course, IREN, TSLA macro and
  ranked-origin calibration, held-out symbol/timeframe subcases, and live
  structural-leg geometry checks, including IREN weekly scope separation and
  MSFT Friday-pivot promotion, IREN/META validation-close invalidation,
  IREN/MSFT causal bounce zones, CIFR consumed-leg cleanup, false
  skipped-extreme extensions for MSFT/AFRM, and NBIS protected weekly
  higher-low pruning;
- 6 Fib-only collector tests covering direction-aware weekly premium/discount,
  external/internal/daily market-phase hierarchy, and separate strict/nested
  weekly internal direction and invalidation records, plus confirmed-daily
  precedence over stale extension state.

The unchanged FVB/BX/TradingView decoder suite also passed 39 tests, for 120
passing tests in the final combined verification.

Run:

```bash
(cd smart-money-zones && python3 -m unittest -v test_fib_zones.py)
(cd smart-money-zones && RUN_TV_INTEGRATION=1 python3 -m unittest -v test_historical_calibration.py)
PYTHONPATH=trend-check/scripts python3 -m unittest -v trend-check/scripts/test_collect_trend_data.py
```

## Course anchor calibration

| Symbol / TF | Direction | S | T | SMZ .618–.786 | IB/IS .786–.826 | OTE .826 |
|---|---|---|---|---|---|---|
| TSLA 1D | Bearish | 2023-07-19, 299.29 | 2023-08-18, 212.36 | 266.08–280.69 | IS 280.69–284.16 | 284.16 |
| TSLA 1D | Bullish | 2024-06-11, 167.41 | 2024-07-11, 271.00 | 189.58–206.98 | IB 185.43–189.58 | 185.43 |

The bearish anchors reproduce the course's approximately 266/281/284 levels.
The bullish anchors reproduce its June-low/July-high example. This validates
the mechanical geometry and anchor detector against those examples; it does
not validate a profitable trading strategy.

## Ranked active-anchor calibration

The TSLA course-period regression now checks candidate recall rather than only
whether the raw leg exists. On daily data through 2023-10-31 the bearish ledger
retains all three useful scopes to the latest confirmed target `202.51`:

| Candidate role | S | T | Why retained |
|---|---:|---:|---|
| Regime/BOS origin | 299.29 | 202.51 | Older protected origin that caused the structural decline |
| Structural alternate | 284.25 | 202.51 | Distinct active intermediate origin |
| Recent continuation | 268.94 | 202.51 | Newest tactical swing into the same target |

This specifically guards against the old “latest timestamp wins” behavior.
The test requires both the structural `299.29→202.51` and recent
`268.94→202.51` candidates to survive selection, and verifies that the active
map is built from the retained candidate ids.

## Fresh cross-symbol ranked-candidate matrix

Live snapshot: completed TradingView session of 2026-08-21. These are selected
ranked candidates, not hand-entered fixtures.

| Symbol / TF | Role | Direction | S → T | SMZ .618–.786 | IB/IS .786–.826 |
|---|---|---|---|---|---|
| IREN 1D | Recent primary | Bullish | 28.93 → 49.185 | 33.26457–36.66741 | IB 32.45437–33.26457 |
| IREN 1D | Regime alternate | Bearish | 63.17 → 28.93 | 50.09032–55.84264 | IS 55.84264–57.21224 |
| TSLA 1D | Recent primary | Bearish | 432.8599 → 297.38 | 381.10658–403.86720 | IS 403.86720–409.28640 |
| MSFT 1D | Recent primary | Bullish | 377.39 → 513.73 | 406.56676–429.47188 | IB 401.11316–406.56676 |
| MSFT 1W | Recent primary | Bearish | 553.72 → 356.28 | 478.29792–511.46784 | IS 511.46784–519.36544 |

The matrix spans three symbols, both directions, and daily/weekly bars. IREN
also retains the narrower current bearish continuation `45.54→32.22`, while
MSFT daily keeps the broader bullish regime origin `324.39→513.73`; this is
evidence that the ledger does not collapse every chart to one scope.

## Role-specific weekly pivot regression

Fresh NBIS weekly data on 2026-09-02 pins the independent confirmation layers.
The 3/3 macro remains `18.31→299.86`; the later 2/2 higher low at `132.70`
replaces `73.52` only in the trend role; the newest 1/1 close-confirmed internal
controller remains `164.31→280.83`. Fib prices always use wick extremes.

| Role / confirmation | Direction | S → T wick anchors | SMZ .618–.786 | IB/IS .786–.826 |
|---|---|---|---|---|
| Macro, 3-left/3-right wick | Bullish | `18.31→299.86` | `78.5617–125.8621` | IB `67.2997–78.5617` |
| Trend, 2-left/2-right wick | Bullish | `132.70→299.86` | `168.4722–196.5551` | IB `161.7858–168.4722` |
| Internal, 1-left/1-right close | Bullish | `164.31→280.83` | `189.2453–208.8206` | IB `184.5845–189.2453` |
| Trend, 2-left/2-right wick | Bearish | `299.86→145.80` | `241.0091–266.8912` | IS `266.8912–273.0536` |

The open weekly low at `194.80` overlaps both bullish trend SMZ
`168.4722–196.5551` and internal SMZ `189.2453–208.8206`. Both alerts are
provisional until the week completes. The internal target is also the clearest
close-versus-wick case: the `277.68` high-turn close is validated by the next
completed week, whose `280.83` wick becomes Fib `T`. A wick crossing `S` does
not invalidate a leg; lifecycle failure still requires a completed weekly close.

## AVGO same-endpoint pruning regression

Fresh split-adjusted TradingView data on 2026-09-02 preserved bull macro
`138.10→495.00` and promoted bull trend `289.96→495.00`. The 2/2 layer also
adds bear trend `495.00→356.43`, while 1/1 close structure retains bear internal
`432.73→350.06`. The older nested bull remains absent from the normal hierarchy.
The daily phase was correctly bearish; an older bullish extension no longer
overrode the confirmed bearish daily structure.

## Completed-session five-symbol validation

Fixed cutoff: completed TradingView session of 2026-08-28. All 1D and 1W bars
were marked completed. The table shows hierarchy rather than every retained
diagnostic candidate.

| Symbol | Close | Weekly external cycle | Weekly internal structures | Daily tactical | Immediate support / resistance |
|---|---:|---|---|---|---|
| IREN | 35.45 | Bull `14.72→76.87` | Bull `30.76→70.7066`; bear `70.7066→28.93` | Bull `28.93→49.185`; bear extending | `32.4544–36.6674` / `54.7479–63.4375` |
| TSLA | 348.75 | Bear `498.83→297.38` | Bull trend `297.82→498.83`, internal `297.38→366.50`; bear trend `432.8599→297.38`, internal `420→297.38` | Bull `297.38→366.50`; bear `432.8599→297.38` | `309.4069–323.7838` / `381.1066–409.2864` |
| MSFT | 513.53 | Bull `344.79→555.45` | Bull internal `377.39→513.73`, no 2/2 bull trend; bear trend `555.45→349.20`, internal `553.72→349.20` | Bull `377.39→513.73`; failed bear diagnostic | `401.1132–429.4719` / `478.2979–519.3654` |
| CIFR | 15.17 | Bull `4.5501→30.14` | Bull `11.72→30.14`; no confirmed bear | Bear `25.2198→14.89`; no bull | `14.9251–18.7564` / `21.2738–23.4224` |
| AFRM | 77.76 | Bull `30.901→100`; bear `84.65→42.095` | Bull `42.095→86.80`; bear `86.80→69.62` | Bull `72.94→80.65`; bear `80.65→71.50` | `74.2815–75.8852` / `77.1547–79.0579` |

This snapshot confirms the intended coexistence rules. IREN retains macro bull
support while its internal bear maps resistance. CIFR removes the consumed
`11.72→20.24` bull, emits no provisional weekly bearish prices, and keeps the
weekly bear as state-only while its endpoint is unconfirmed. AFRM retains its
July bullish break as `historical-confirmation` but no longer emits a current
`BUY_CONFIRMED` signal.

## Fresh role-specific weekly matrix

Fresh split-adjusted TradingView weekly data on 2026-09-03 was scanned for all
known calibration symbols. Columns are macro / trend / internal; `—` means the
role is intentionally null because no confirmed anchor passed that role's
window and lifecycle rules.

| Symbol | Bullish 3/3 macro / 2/2 trend / 1/1-close internal | Bearish 3/3 macro / 2/2 trend / 1/1-close internal |
|---|---|---|
| NBIS | `18.31→299.86` / `132.70→299.86` / `164.31→280.83` | — / `299.86→145.80` / — |
| CELH | `12.77→99.6199` / `21.10→66.74` / `23.555→36.15` | `98.848→21.10` / `59.3095→23.555` / — |
| AVGO | `138.10→495.00` / `289.96→495.00` / — | — / `495.00→356.43` / `432.73→350.06` |
| IREN | `14.72→76.87` / `30.76→70.7066` / — | — / `70.7066→28.93` / `63.17→28.93` |
| CIFR | `4.5501→30.14` / `11.72→30.14` / — | — / — / — |
| MSFT | `344.79→555.45` / — / `377.39→513.73` | — / `555.45→349.20` / `553.72→349.20` |
| TSLA | — / `297.82→498.83` / `297.38→366.50` | `498.83→297.38` / `432.8599→297.38` / `420.00→297.38` |
| AFRM | `30.901→100.00` / `42.095→86.80` / `61.18→86.7699` | `84.65→42.095` / `86.80→69.62` / `86.7699→69.62` |
| AMZN | `161.38→287.20` / `225.55→287.20` / `226.16→287.20` | — / `278.56→225.55` / `287.20→255.02` |
| SHOP | — / `69.84→182.19` / `111.055→158.87` | — / `172.98→94.00` / `170.90→94.00` |
| NVDA | `86.62→236.54` / `164.27→236.54` / `190.01→227.92` | — / `236.54→189.80` / — |
| RKLB | `56.132→150.9999` / `58.20→86.83` / — | — / `150.9999→58.20` / `107.5999→58.20` |
| META | `479.80→796.25` / `524.49→612.43` / — | `744.00→520.26` / `691.52→540.18` / `686.08→524.49` |

All populated trend records reported `role_confirmation.left_bars=2` and
`right_bars=2`; all populated internal records retained
`weekly-close-confirmed-wick-extremes` with `1/1` validation. Macro anchors
remained isolated from the 2/2 detector. The only intended replacements from
the prior selector were later or newly valid 2/2 trend structures; no macro or
internal role was promoted from another confidence layer. The latest Aug 31
weekly bar was still open and therefore could not confirm or invalidate a
role. A separate raw-close audit checked every emitted internal across all 13
symbols and found no later completed weekly close beyond its validation close.

## Weekly internal close-invalidation regressions

| Symbol | Historical bull internal | Validation-close break | Current result |
|---|---|---|---|
| IREN | `28.93→49.185` | Aug 24 close `35.45 < 36.80` | Bull internal is null; the wick `28.93` remains only the separate Fib-origin boundary. |
| META | `540.18→686.08` | Aug 17 close `549.90 < 550.25` | Bull internal is null; bear internal `686.08→524.49` remains active. |

Both regressions require immediate removal from weekly ancestry, zones,
signals, and confluence without waiting for another pivot. Neither failure
invalidates a separate macro or trend role that remains protected under its
own rules.

## Governing-structure and lifecycle regressions

The hierarchy optimization is pinned against the two charts that exposed the
old adjacent-leg limitation:

| Symbol | Lifecycle source | Entry area | Observed structure fact |
|---|---|---|---|
| IREN 1W | Bullish `14.72→76.87` | `25.5341–38.4613` | The `28.93` low is inside weekly SMZ `28.0201–38.4613`; the post-confirmation reaction is `defended` and remains in the governing support surface. |
| MSFT 1W | Bullish `356.28→466.32` | `375.42696–398.31528` | The zone became `fully-reclaimed` after the 2026-06-29 touch, then continuation through `T` completed on 2026-08-03; the leg is now diagnostic and cannot remain in active support or confluence. |
| CELH 1W | Bull macro `12.770021→99.6199`; trend `21.10→66.74`; internal `23.555→36.15` | Exact macro-IB/trend-SMZ overlap `30.86696–31.355895` | The obsolete internal bear `34.19→23.555` is `close-invalidated`; bull macro, trend, and internal roles remain distinct. |
| AVGO 1W | Bull macro `138.10→495.00`; trend `289.96→495.00`; bear internal `432.73→350.06` | Trend support `325.63696–368.28528` | No obsolete nested bull is emitted after a later higher low advances the trend hierarchy. |
| IREN 1W | Bull macro `14.72→76.87`; trend `30.76→70.7066`; bull internal null | Macro support `25.5341–38.4613` | Bear trend `70.7066→28.93` and internal `63.17→28.93` coexist as resistance ancestry; the close-invalidated bull internal cannot supply support or confluence. |
| CIFR 1W | Bull macro `4.5501→30.14`; trend `11.72→30.14` | Trend support `14.92508–18.75644` | No confirmed bearish macro, trend, or internal anchor is invented; the unfinished bear remains state-only. |

Cross-timeframe clustering still reports strongest simultaneous overlaps as
`display_ranges`, but only active hierarchy sources participate. A historical
reclaimed zone such as the MSFT example is not revived after its endpoint is
broken.

The skipped-extreme regressions also require false extensions
`MSFT 553.72→477.1505`, `AFRM 165.80→71.50`, and
`AFRM 176.65→69.62` to remain absent. For IREN, the macro origin stays at the
true extreme `2.7899→76.87`; it is not re-anchored to the later lower high
`70.7066`.

The recorded 2026-08-21 collector audit produced distinct
hierarchical phase states rather than promoting the latest daily leg to the
whole-market trend:

| Symbol | 1M context | 1W regime | 1D phase | Cycle stage | Weekly location |
|---|---|---|---|---|---|
| IREN | Bull | Bullish structure under pressure | Bullish expansion | Bull recovery from discount | Discount; equilibrium `45.795` |
| MSFT | Bull | Bull trend | Bullish expansion | Bull recovery from discount | Premium; equilibrium `450.12` |
| TSLA | Bull | Bear trend | Bearish expansion | Bear expansion | Discount to bearish leg; equilibrium `398.105` |
| CIFR | Bull | Bullish structure under pressure | Bearish correction | Bull correction | Discount; equilibrium `17.34505` |
| AFRM | Bear in recovery | Bearish structure in recovery | Relief bounce | Bear relief rally | Deep premium to bearish leg; equilibrium `63.3725` |

Every run kept the completed 1D/1W bars separate from the developing 1M bar.
The labels are deterministic structure classifications, not entry signals.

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
test, including SMZ `38.07022–40.55494` and IS `40.55494–41.14654`.

The active weekly hierarchy additionally pins:

| Symbol / TF | Scope | Direction | S | T | Purpose |
|---|---|---|---:|---:|---|
| IREN 1W | Primary | Bullish | 14.72 | 76.87 | Prior weekly bull leg and major support |
| IREN 1W | Macro | Bullish | 2.79 | 76.87 | Higher-picture BOS run |
| TSLA 1W | Macro | Bullish | 212.11 | 498.83 | Major support missed by adjacent-only selection |
| TSLA 1W | Developing primary | Bearish | 453.40 | 297.38 | Larger current decline alongside the latest tactical leg |

TSLA's weekly macro entry area is `262.00–321.64`. The corresponding
monthly-bar leg is `214.25→498.83`, with SMZ `275.15–322.96` and IB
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
| IREN | Invalidated old legs excluded; weekly macro, trend, and internal ancestry retained; deep-breached zones require an explicit completed reclaim stage before restoration |
| MSFT | Reclaimed weekly resistance moved to `role_transitions` below price |
| NBIS | Current daily/weekly support cluster consolidated without deleting raw sources |
| CIFR | Failed daily support and failed monthly resistance moved to `role_transitions` instead of being revived |

## No-lookahead and live-bar behavior

- Confirmed endpoints require `pivot_right` later source-timeframe bars.
- Confirmed anchors are stable when the detector is rerun on historical
  prefixes.
- Developing endpoints are explicitly provisional and may move.
- Live scans calculate `last_bar_may_be_open` independently per timeframe;
  `--as-of` scans set it `false`.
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
- The visible price was in/around the lower part of that bearish SMZ zone,
  matching the raw current-bar overlap fact.
- After the regular session, TradingView's candle legend still displayed its
  `38.57` regular close while the browser title and raw chart socket showed the
  `37.93` post-market quote. O/H/L and all confirmed anchors were unchanged.

That observation is why the consumer must use `last_bar_may_be_open` before
confirming a close-through. The current scanner derives that flag per
timeframe; it no longer marks every last bar as open. Historical `--as-of`
regressions avoid live-quote ambiguity entirely.

The 2026-08-07 signed-in chart check also compared TSLA on `1D` and `1W`:

- the visible daily bearish Fib used `432.86→297.38`; the scanner emitted
  SMZ `381.11–403.87` and IS `403.87–409.29`, matching the chart labels near
  `.618 381.06`, `.786 403.84`, and `.826 409.26`;
- the visible larger developing weekly decline used `453.40→297.38`; the
  scanner emitted SMZ `393.80–420.01` and IS `420.01–426.25`, matching the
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

- Exact `.618/.786/.826` geometry with wider SMZ and narrower/deeper IB/IS
  zones plus the
  `.826` OTE line.
- Simultaneous bullish support and bearish resistance legs.
- Recent-leg preference rather than a single stale structural anchor.
- Persistent filtering of completed-close `S` invalidations.
- Removal of `.826`-failed zones from active support/resistance while
  `deep-breached`, followed by explicit `ib-reclaimed`, `smz-reclaimed`, and
  `fully-reclaimed` restoration stages.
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
