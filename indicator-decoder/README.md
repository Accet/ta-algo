# THT indicator reconstruction

This directory contains a clean-room, executable reconstruction of:

- **THT Fair value bands - Simplified**
- **THT Multi Timeframe BX**

The reconstruction was inferred from authorized observations, independently
available OHLCV, and the public Fair Value Bands/B-Xtrender lineages. It does
not contain the protected Pine source. The Python implementations are the
authoritative specification; this document explains their state machines.

## Validated chart configuration

The strongest cross-check used these visible inputs:

| Indicator | Inputs |
| --- | --- |
| Fair Value Bands | calculation `1W`; source `OHLC4`; `SMA 33`; threshold width `1`; deviation width `1`; trend `Cross`; up source `Low`; down source `High` |
| BX | calculation `1M`; short `5, 20, 5`; long `20, 5`; T3 length `5`, factor `0.7` |

Price history must match the chart's symbol, session, and adjustment. In
particular, NVDA differs when TradingView's dividend adjustment is enabled;
the formula matches both states when the input history uses the same state.

## Fair Value Bands algorithm

There are two execution contexts. Collapsing them into a single weekly loop is
the main reason ordinary reconstructions fail.

### 1. Resolve the effective timeframe

```text
effective_tf = max(configured_calculation_tf, chart_tf)
```

- If `chart_tf >= configured_calculation_tf`, execute natively once per chart
  bar using that chart bar's current OHLCV.
- If `chart_tf < configured_calculation_tf`, calculate OHLCV and the smoothed
  basis in the higher-timeframe context, then run the persistent threshold and
  pivot state once per chart bar.

For historical lower-timeframe bars, project the **previous confirmed**
higher-timeframe OHLCV and basis with gaps filled. That is equivalent to the
non-repainting Pine pattern `expression[1]` plus `lookahead_on`/`gaps_off`.

The observed live intraday path has one additional rule: only the final
realtime intraday bar receives the developing current higher-timeframe tuple.
Earlier bars in the open period remain confirmed. Recalculate that provisional
last point from the same pre-realtime state on each tick; do not append a new
array observation for every tick. The live daily path did not use this override.

### 2. Calculate the basis in effective-timeframe context

Select one source:

```text
open, high, low, close
HL2   = (high + low) / 2
HLC3  = (high + low + close) / 3
HLCC4 = (high + low + 2*close) / 4
OHLC4 = (open + high + low + close) / 4
```

Then apply the configured `SMA`, `EMA`, `HMA`, `RMA`, `WMA`, `VWMA`, rolling
median, or anchored `VWAP`. The validated profile uses `SMA(OHLC4, 33)`.

### 3. Update chart-context threshold arrays

For each resolved chart observation, let `B` be the basis:

```text
down_sample = low  / B  if low < B and high > B else NA
up_sample   = high / B  if low < B and high > B else NA
```

Push one sample, including `NA`, into each persistent array. Before each push,
remove one oldest entry only when the old size is already greater than `1000`.
Consequently the stable Pine-compatible size is `1001`. Array medians ignore
`NA`.

```text
median_down = median(non-NA down samples)
median_up   = median(non-NA up samples)

threshold_down = B * median_down
threshold_up   = B * median_up

boosted_down = B - (B - threshold_down) * threshold_width
boosted_up   = B + (threshold_up - B) * threshold_width
```

Trend state is persistent:

- `Cross`: bearish when the configured down source is below `boosted_down`;
  otherwise bullish when the configured up source is above `boosted_up`;
  otherwise retain the previous state. The bearish rule has priority.
- `Direction`: compare `B` with its prior chart-context value and retain state
  when unchanged.

### 4. Update fixed pivot arrays and targets

```text
spread = OHLC4 / B
pivot_high = confirmed pivot high(spread, left=5, right=5)
pivot_low  = confirmed pivot low (spread, left=5, right=5)
```

The protected Simplified profile's widths are fixed at `5/5`; they are not
user-configurable. Equal extrema follow Pine's most-recent-wins behavior:
equality is accepted on the older/left side and rejected on the newer/right
side.

Before a conditional push, remove one oldest entry only when a pivot array's
old size is already greater than `2000`:

```text
if low > threshold_up:
    push pivot_high into upper-pivot array
else if high < threshold_down:
    push pivot_low into lower-pivot array
```

The push can be `NA`, and medians ignore `NA`.

```text
upper_ratio = median(non-NA upper pivots)
lower_ratio = median(non-NA lower pivots)

upper_step = (B*upper_ratio - B) * deviation_width
lower_step = (B - B*lower_ratio) * deviation_width

U1/U2/U3 = B + upper_step * (1/2/3)
L1/L2/L3 = B - lower_step * (1/2/3)
```

## Multi Timeframe BX algorithm

Run this formula on the configured timeframe's closes (monthly in the validated
configuration):

```text
fast  = EMA(close, short_l1)
slow  = EMA(close, short_l2)
short = RSI_Wilder(fast - slow, short_l3) - 50

long  = RSI_Wilder(EMA(close, long_l1), long_l2) - 50
```

For the observed defaults:

```text
short = RSI_5(EMA_5(monthly close) - EMA_20(monthly close)) - 50
long  = RSI_5(EMA_20(monthly close)) - 50
```

RSI uses Wilder RMAs seeded by an SMA after the requested number of changes.
EMA also waits for its full valid window and uses that window's SMA as its
initial value. This warmup rule is material for newer listings even though its
effect becomes negligible on long histories.

The shadow is Tillson T3 over `short`. Apply six cascaded EMAs `e1..e6` with
length `5`. For factor `b = 0.7`:

```text
c1 = -b^3
c2 = 3*b^2 + 3*b^3
c3 = -6*b^2 - 3*b - 3*b^3
c4 = 1 + 3*b + 3*b^2 + b^3
T3 = c1*e6 + c2*e5 + c3*e4 + c4*e3
```

Historical lower-timeframe expansion follows `request.security` with gaps
filled and lookahead off: a new higher-timeframe value appears on that period's
final chart bar. On the final realtime chart bar, the developing current
higher-timeframe close produces a provisional value.

Histogram colors are determined from the sign and one-bar slope:

| Condition | State |
| --- | --- |
| value > 0 and rising | bright green |
| value > 0 and not rising | dark green |
| value <= 0 and rising | light red |
| value <= 0 and not rising | dark red |

## Cross-validation result

Fair Value Bands matched every independently inspected label after rounding to
the indicator's displayed two decimals:

| Symbol | Chart TF | TradingView basis / U1 / U2 | Candidate basis / U1 / U2 |
| --- | --- | ---: | ---: |
| NVDA | `1D` | 194.51 / 256.80 / 319.09 | 194.505774 / 256.798579 / 319.091384 |
| NVDA | `1W` | 195.47 / 273.05 / 350.63 | 195.471638 / 273.052113 / 350.632587 |
| NVDA | `1M` | 143.21 / 303.65 / 464.10 | 143.205406 / 303.651575 / 464.097745 |
| NVDA | `4H` live | 195.47 / 261.10 / 326.72 | 195.470577 / 261.096050 / 326.721522 |
| NBIS | `1D` | 150.82 / 184.30 / 217.79 | 150.816063 / 184.300585 / 217.785108 |
| CIFR | `1D` | 18.57 / 29.81 / 41.04 | 18.571263 / 29.805587 / 41.039911 |
| IREN | `1W` | 46.29 / 104.46 / 162.63 | 46.288049 / 104.460583 / 162.633117 |
| AMD | `1D` | 333.55 / 443.18 / 552.81 | 333.554117 / 443.181186 / 552.808256 |

BX matched 16 completed native-monthly holdouts across ten symbols and three
dates. The primary cross-symbol set is:

| Month | Symbol | TradingView short | Candidate short |
| --- | --- | ---: | ---: |
| 2025-11 | AMZN | 4.42 | 4.423970643 |
| 2025-11 | MSFT | 7.87 | 7.871404012 |
| 2025-11 | SHOP | 39.20 | 39.203457536 |
| 2025-11 | RKLB | 15.80 | 15.799281482 |
| 2025-11 | HOOD | 37.14 | 37.137628666 |
| 2025-11 | SOFI | 43.15 | 43.148923472 |
| 2025-11 | CIFR | 45.23 | 45.228488858 |
| 2025-11 | AMD | 38.89 | 38.885583599 |
| 2025-11 | IREN | 46.79 | 46.789519112 |
| 2025-11 | NBIS | 37.78 | 37.779373257 |

Five additional `2024-05` rows and one early-history `CIFR 2023-05` row also
pass. A completed IREN `1D` bar also matched the monthly-to-daily expansion
(`46.79` versus `46.789519112`). The early CIFR point rejected first-sample EMA initialization
(`42.276047391` versus TradingView `50.00`) and confirmed the full-window SMA
seed (`50.00`). Full values and deltas are in
`independent_validation_2026-08-05.md`.

## Files and reproducible commands

- `fair_value_bands.py`: public-lineage engine plus the protected two-context
  `calculate_tht_simplified` profile.
- `bx.py`: BX, T3, resampling, and realtime expansion.
- `tradingview_bats_data.py`: read-only ordinary OHLCV history client.
- `tv_bats_snapshot.py`: live multi-symbol/timeframe snapshot runner.
- `tv_csv_validation.py`: strict chart-export comparison, including `NA`
  transitions and generic protected-plot column overrides.

Run the deterministic suite:

```sh
python3 -m unittest discover -v
```

Reproduce the five-symbol daily snapshot with adjustment enabled:

```sh
python3 tv_bats_snapshot.py IREN NBIS CIFR NVDA AMD \
  --chart-timeframe 1D --calculation-timeframe 1W \
  --bx-timeframe 1M --adjustment dividends
```

Reproduce the live intraday branch:

```sh
python3 tv_bats_snapshot.py NVDA \
  --chart-timeframe 4H --calculation-timeframe 1W \
  --bx-timeframe 1M --adjustment splits --realtime-last-bar
```

Validate a TradingView chart CSV:

```sh
python3 tv_csv_validation.py chart.csv \
  --indicator fvb --chart-timeframe 1D --calculation-timeframe 1W \
  --column 'fvb.basis=Plot' --column 'fvb.upper_1=Plot [2]'
```

Use full available history. The threshold and pivot medians are persistent and
history-sensitive even though their arrays are capped. The eight FVB rows above
validate the named settings and timeframe dispatch exactly; alternative
smoothing/source/width combinations are implemented from the public lineage
but should be checked with the CSV validator before production use.
