# FVB daily-chart history-scope analysis

Analysis performed against the five live daily-chart checkpoints captured on
2026-08-05. The open week was excluded, so every comparison uses the prior
confirmed weekly bar dated 2026-07-27.

| Symbol | Observed basis | Observed U1 | Observed U2 |
| --- | ---: | ---: | ---: |
| IREN | 46.29 | 79.28 | 112.28 |
| NBIS | 150.82 | 184.30 | 217.79 |
| CIFR | 18.57 | 29.81 | 41.04 |
| NVDA | 194.34 | 255.99 | 317.64 |
| AMD | 333.55 | 443.18 | 552.81 |

## Rejected: aggregate-weekly 1/1 model with a finite window

For this test, the 33-week SMA was computed from the complete preceding weekly
source so its warmup was independent of the persistent-array reset. Only the
threshold and pivot arrays were reset at the proposed window start.

| Weekly state window | IREN U1 | NBIS U1 | CIFR U1 | NVDA U1 | AMD U1 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| Observed | 79.28 | 184.30 | 29.81 | 255.99 | 443.18 |
| 300 | 79.284591 | 183.598341 | 29.916963 | 258.703042 | 441.989304 |
| 500 | 79.284591 | 183.598341 | 29.916963 | 258.858285 | 443.181186 |
| 1,000 | 79.284591 | 185.002830 | 29.916963 | 250.479834 | 441.379970 |

Daily-chart limits were also mapped to the week containing the first retained
daily bar rather than approximated as a fixed number of weeks:

| Daily limit mapped to weekly start | IREN U1 | NBIS U1 | CIFR U1 | NVDA U1 | AMD U1 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5,000 | 79.284591 | 185.002830 | 29.916963 | 251.593201 | 441.379970 |
| 10,000 | 79.284591 | 185.002830 | 29.916963 | 262.006734 | 453.006807 |

Offsets from -40 through +40 weekly bars were tested around the 300, 500, and
1,000 fixed windows and both mapped daily limits. No universal offset matched
all five checkpoints. The best fixed-window case matched only three of five
rounded U1 values. A per-symbol start date could fit the data but would be
overfitting and is rejected.

## Confirmed daily-chart execution model

One universal rule reproduces all five checkpoints:

1. On each daily chart bar, project the previous confirmed weekly bar's full
   OHLC and weekly SMA-33 basis. This is equivalent to confirmed higher-
   timeframe `[1]` values projected with `lookahead_on`.
2. Update the threshold and deviation arrays once per daily chart bar. The
   same confirmed weekly values are therefore repeated for every daily bar in
   the following week.
3. Run the fixed `5/5` pivot logic over the repeated weekly
   `OHLC4 / weekly_basis` series.
4. Use TradingView's dividend-adjusted history for NVDA. Split adjustment and
   dividend adjustment are identical for the other four symbols here.

| Symbol | Adjustment | Candidate basis | Candidate U1 | Candidate U2 | Rounded match |
| --- | --- | ---: | ---: | ---: | --- |
| IREN | dividends/splits | 46.286003787879 | 79.284590748024 | 112.283177708168 | yes |
| NBIS | dividends/splits | 150.816062878788 | 184.300585278548 | 217.785107678309 | yes |
| CIFR | dividends/splits | 18.571262878788 | 29.805586756779 | 41.039910634770 | yes |
| NVDA | dividends | 194.336653035682 | 255.989692827071 | 317.642732618459 | yes |
| AMD | dividends/splits | 333.554116666667 | 443.181186186238 | 552.808255705809 | yes |

For NVDA, the otherwise-identical split-adjusted calculation produces
`194.505774242424 / 256.798579013409 / 319.091383784393`, explaining the only
residual without changing the formula. Dividend adjustment changes the NVDA
checkpoint by `-0.169121 / -0.808886 / -1.448651`; all three values are exactly
unchanged for IREN, NBIS, CIFR, and AMD.

Running the daily-state model from the complete chart history is the
principled rule. A last-10,000-daily-bar reset happens to converge to the same
five outputs because the arrays are capped and all relevant retained pivots
are present. A 5,000-bar reset is not sufficient: AMD becomes `444.982402`
instead of `443.181186`. Therefore the checkpoints do not support a universal
5,000-bar history rule.
