# Independent TradingView validation — 2026-08-05

This report records the values read from the protected TradingView plots and
the clean-room predictions calculated independently from TradingView OHLCV.
The initial prediction matrix was calculated before its labels were inspected;
the expanded BX matrix uses completed-bar holdouts captured after the user
requested broader coverage. `Delta` is `prediction - TradingView`.

## Configuration and feed state

- Chart symbols were NASDAQ-qualified and regular-session bars were used.
- Dividend adjustment (`ADJ`) was disabled for the original FVB observations,
  matching split-adjusted, dividend-unadjusted socket history. It was enabled
  for the completed-month BX matrix, whose socket inputs use `dividends`.
  Feed adjustment must match the chart and is material for some symbols.
- Fair Value Bands: calculation timeframe `1W`, source `OHLC4`, smoothing
  `SMA`, length `33`, threshold/deviation width `1`, trend mode `Cross`, up
  source `Low`, down source `High`, and fixed `5/5` pivots.
- BX: calculation timeframe `1M`; short lengths `5, 20, 5`; long lengths
  `20, 5`.
- Fair Value Bands labels expose two decimals. A row passes only when every
  unrounded prediction rounds to the exact TradingView label.
- BX normally exposed two decimals, and exposed four near zero in some rows.
  Each completed row passes only when the prediction rounds to the exact
  displayed precision. Live rows are excluded from the primary evidence.

## Fair Value Bands

All eight independently inspected rows pass. They cover five symbols and four
chart timeframes while keeping the configured calculation timeframe at `1W`.

| Symbol | Chart TF | TradingView basis / U1 / U2 | Prediction basis / U1 / U2 | Delta basis / U1 / U2 | Result |
| --- | --- | ---: | ---: | ---: | --- |
| NVDA | `1D` | 194.51 / 256.80 / 319.09 | 194.505774 / 256.798579 / 319.091384 | -0.004226 / -0.001421 / +0.001384 | PASS |
| NVDA | `1W` | 195.47 / 273.05 / 350.63 | 195.471638 / 273.052113 / 350.632587 | +0.001638 / +0.002113 / +0.002587 | PASS |
| NVDA | `1M` | 143.21 / 303.65 / 464.10 | 143.205406 / 303.651575 / 464.097745 | -0.004594 / +0.001575 / -0.002255 | PASS |
| NVDA | `4H` | 195.47 / 261.10 / 326.72 | 195.470577 / 261.096050 / 326.721522 | +0.000577 / -0.003950 / +0.001522 | PASS |
| NBIS | `1D` | 150.82 / 184.30 / 217.79 | 150.816063 / 184.300585 / 217.785108 | -0.003937 / +0.000585 / -0.004892 | PASS |
| CIFR | `1D` | 18.57 / 29.81 / 41.04 | 18.571263 / 29.805587 / 41.039911 | +0.001263 / -0.004413 / -0.000089 | PASS |
| IREN | `1W` | 46.29 / 104.46 / 162.63 | 46.288049 / 104.460583 / 162.633117 | -0.001951 / +0.000583 / +0.003117 | PASS |
| AMD | `1D` | 333.55 / 443.18 / 552.81 | 333.554117 / 443.181186 / 552.808256 | +0.004117 / +0.001186 / -0.001744 | PASS |

These rows confirm the protected profile's timeframe dispatch:

- When chart timeframe is below `1W`, TradingView projects weekly OHLC and the
  weekly SMA33 basis onto chart bars, then advances the public persistent
  median arrays and fixed `5/5` pivots once per chart bar.
- When chart timeframe is `1W` or higher, the public algorithm executes
  natively on `max(chart timeframe, configured timeframe)`.

### Historical and realtime projection rule

The exact `4H` candidate did **not** backfill the final/developing weekly tuple
over every `4H` bar in the open week. It used this batch-snapshot rule:

1. Every historical intraday bar receives the previous confirmed weekly OHLC
   tuple and its weekly SMA33 basis. The tuple is repeated once for each chart
   bar, so the median arrays and fixed `5/5` pivots still advance at chart
   frequency.
2. Only the final realtime intraday bar receives the current developing weekly
   tuple and developing weekly basis. It is one provisional chart-bar update,
   not a rewrite of earlier bars in the open week.
3. Re-evaluate that final provisional point from the same pre-realtime engine
   state on each tick; do not append another array sample for every tick.
4. A historical reload again applies the confirmed projection to all
   non-final bars, then applies the developing override only to the new final
   realtime intraday bar.

The `NVDA 4H` prediction `195.470577 / 261.096050 / 326.721522`
was produced by that `realtime_last_bar` rule. Projecting only the previous
confirmed week on the last bar would instead leave the basis at
`194.505774`. Projecting the developing tuple across all earlier current-week
`4H` bars was not the validated computation, even though the robust medians
can make the final U1/U2 coincide for a short open-week prefix.

The independently confirmed daily path is stricter: `1D` uses the previous
confirmed weekly tuple and basis on every daily bar, including the live daily
bar. It has no intraday realtime override. That is why the observed `NVDA 1D`
basis is `194.51` while the simultaneous `4H`/native-weekly basis is about
`195.47`.

## BX short histogram

The strengthened BX validation uses completed native-monthly candles. This
removes the asynchronous live quote, chart legend, and indicator update paths
that made the original live probes ambiguous. Sixteen inspected rows pass:
ten symbols, three historical dates, positive and negative values, and both
long and short listing histories.

| Month | Symbol | TradingView close | TradingView BX | Prediction | Delta | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 2025-11 | AMZN | 233.22 | 4.42 | 4.423970643 | +0.003970643 | PASS |
| 2025-11 | MSFT | 489.83 | 7.87 | 7.871404012 | +0.001404012 | PASS |
| 2025-11 | SHOP | 158.64 | 39.20 | 39.203457536 | +0.003457536 | PASS |
| 2025-11 | RKLB | 42.14 | 15.80 | 15.799281482 | -0.000718518 | PASS |
| 2025-11 | HOOD | 128.49 | 37.14 | 37.137628666 | -0.002371334 | PASS |
| 2025-11 | SOFI | 29.72 | 43.15 | 43.148923472 | -0.001076528 | PASS |
| 2025-11 | CIFR | 20.35 | 45.23 | 45.228488858 | -0.001511142 | PASS |
| 2025-11 | AMD | 217.53 | 38.89 | 38.885583599 | -0.004416401 | PASS |
| 2025-11 | IREN | 47.81 | 46.79 | 46.789519112 | -0.000480888 | PASS |
| 2025-11 | NBIS | 94.87 | 37.78 | 37.779373257 | -0.000626743 | PASS |
| 2024-05 | HOOD | 20.90 | 50.00 | 50.000000000 | 0.000000000 | PASS |
| 2024-05 | SOFI | 6.90 | -0.6278 | -0.627835805 | -0.000035805 | PASS |
| 2024-05 | RKLB | 4.37 | 10.51 | 10.507358875 | -0.002641125 | PASS |
| 2024-05 | IREN | 7.79 | 35.28 | 35.278302293 | -0.001697707 | PASS |
| 2024-05 | CIFR | 3.71 | 34.37 | 34.373164285 | +0.003164285 | PASS |
| 2023-05 | CIFR | 2.54 | 50.00 | 50.000000000 | 0.000000000 | PASS |

The monthly-to-daily expansion also passed on a completed source month:

| Chart TF | Chart bar | Symbol | TradingView BX | Prediction | Result |
| --- | --- | --- | ---: | ---: | --- |
| `1D` | 2025-11-28 | IREN | 46.79 | 46.789519112 | PASS |

That daily bar is the final regular-session bar of November, so historical
`lookahead_off` exposes the newly confirmed November monthly value there.

### Warmup correction found by the expanded matrix

The earlier two-symbol evidence did not distinguish EMA initialization rules
because their long histories made the initial-condition error almost disappear.
The completed `CIFR 2023-05` holdout rejected the old first-sample seed:

| Candidate | BX |
| --- | ---: |
| TradingView | 50.00 |
| First-sample EMA seed (rejected) | 42.276047391 |
| Full-window SMA seed (accepted) | 50.000000000 |

The implementation now matches Pine's warmup: each EMA emits `na` until it has
`length` valid samples, then starts from their SMA. The EMA-difference series
remains chart-aligned instead of deleting its warmup entries. A deterministic
CIFR regression vector protects this distinction.

The original live NVDA/IREN/CIFR probes are no longer counted as exact evidence.
Their chart close and protected label could update from different live ticks;
for example, NVDA BX `0.0675` corresponds to a monthly close near `221.38`, not
the separately captured `221.33`. NBIS's `224.81 / 31.19` pair remains
consistent with the corrected candidate (`31.1902606`), but the completed-bar
matrix above is the primary evidence.

### NBIS input audit

- `BATS:NBIS` and `NASDAQ:NBIS` return the same 153 monthly bars from
  `2011-05` through the live `2026-08` bar. Their completed OHLCV history is
  identical and their synchronized live close is identical.
- Split and dividend adjustment return identical NBIS monthly histories and
  identical BX values. Adjustment does not explain the old discrepancy.
- TradingView's NBIS history includes the pre-2024 Yandex/Nebius listing
  lineage. Truncating to the current-name lineage changes the result to about
  `28.96`, which does not match either the old `30.93` label or the
  synchronized `31.19` label. Normal warmup-range changes within the full
  lineage also do not produce the observed synchronized value more accurately
  than the full history.
- With the full monthly history, a displayed live close of `225.84` produces
  `31.28824`. A two-decimal label of `30.93` corresponds to a monthly close in
  the narrow interval `222.07465..222.17639`. NBIS traded through that region,
  so a stale indicator/crosshair value can explain the old capture.
- A recapture showed chart close `224.81`, TradingView BX `31.19`, and the
  corrected clean-room formula produced `31.1902606`. This is consistent with
  the formula, while the completed `2025-11` NBIS row is the timing-independent
  pass.

The confirmed formula is:

```text
RSI_5(EMA_5(monthly close) - EMA_20(monthly close)) - 50
```

Both EMAs use a full-window SMA seed, and RSI uses Wilder's SMA-seeded RMA.

## Reproducible artifacts

- Fair Value Bands implementation:
  `fair_value_bands.py`
- Fair Value Bands tests:
  `test_fair_value_bands.py`
- BX implementation:
  `bx.py`
- BX tests:
  `test_bx.py`
- TradingView socket history helper:
  `tradingview_bats_data.py`
- Blind pre-inspection prediction matrix:
  `prediction_matrix_2026-08-05.md`
- Feed audit:
  `PRICE_FEED.md`

## Shared-chart handoff

The expanded BX audit used dividend-adjusted native `1M` charts and completed
monthly crosshair points. The shared chart was restored to `NASDAQ:IREN`,
`1D`, with dividend adjustment enabled and the original indicators intact.
