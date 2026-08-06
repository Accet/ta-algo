# TradingView BATS price-feed verification

Captured and verified at `2026-08-05T17:02:09Z`. The client requests only
ordinary OHLCV chart series. It uses an unauthenticated read-only chart
session, regular-session bars, split adjustment, and UTC timestamps.

## Reproducible fetches

Run these commands from this directory. Each price-history command emits a
self-contained JSON document that can be retained as the canonical input.

```sh
python3 tradingview_bats_data.py IREN 1D --count 20000
python3 tradingview_bats_data.py NBIS 1W --count 20000
python3 tradingview_bats_data.py CIFR 1M --count 20000
python3 tradingview_bats_data.py NVDA 4H --count 20000
python3 tradingview_bats_data.py AMD 1W --count 20000
```

The complete matrix and BATS-versus-native completed-bar hashes are
reproducible with:

```sh
python3 tv_feed_audit.py IREN NBIS CIFR NVDA AMD
python3 tv_bats_snapshot.py IREN NBIS CIFR NVDA AMD
```

`4H` is sent to TradingView as resolution `240`. The other wire resolutions
are `1D`, `1W`, and `1M`.

## Returned history

The request count was 20,000 for every series. Daily, weekly, and monthly
responses cover the complete TradingView listing history seen in this audit.
Intraday history has a shorter server-side retention window for older symbols.

| Symbol | 4H bars / first bar | 1D bars / first bar | 1W bars / first bar | 1M bars / first bar |
| --- | --- | --- | --- | --- |
| IREN | 2,331 / 2021-11-17 | 1,182 / 2021-11-17 | 247 / 2021-11-15 | 58 / 2021-11-01 |
| NBIS | 5,484 / 2013-01-02 | 3,157 / 2011-05-24 | 656 / 2011-05-23 | 153 / 2011-05-02 |
| CIFR | 2,815 / 2020-12-07 | 1,421 / 2020-12-07 | 296 / 2020-12-07 | 69 / 2020-12-01 |
| NVDA | 5,305 / 2016-01-04 | 6,926 / 1999-01-22 | 1,438 / 1999-01-18 | 332 / 1999-01-01 |
| AMD | 5,307 / 2016-01-04 | 13,516 / 1972-12-15 | 2,800 / 1972-12-11 | 645 / 1972-12-01 |

A request for only 5,000 NVDA daily bars starts at 2006-09-19. A request for
10,000 or 20,000 returns all 6,926 bars from 1999-01-22. The helper therefore
defaults to 20,000.

The shortest weekly history is IREN's 247 bars, well beyond the 33-bar basis
warmup. All available weekly history is fed into the stateful FVB candidate.
For older listings, the weekly histories also exceed the implementation's
1,001-entry threshold-deviation cap, and AMD exceeds its 2,001-entry pivot
cap. A shorter listing cannot manufacture pre-listing observations, but the
client does not truncate any available weekly bars.

## Current incomplete bars

At the audit timestamp, the final `4H` and `1D` bar was timestamped
`2026-08-05T13:30:00Z`. The final weekly and monthly bar was timestamped
`2026-08-03T13:30:00Z`, the first regular session of each open period. These
timestamps identify the period's first session, not its completion time.

All final bars were incomplete and changing during the audit. Candidate values
calculated from them will move until the corresponding 4-hour, daily, weekly,
or monthly period closes. `tv_feed_audit.py` deliberately removes the final
bar before comparing feeds and hashing completed history.

## Feed equivalence

For every one of the 20 symbol/timeframe combinations above, the complete
bars returned for `BATS:<symbol>` were exactly equal to those returned for
`NASDAQ:<symbol>`: timestamps, OHLC, and volume all matched. This confirms the
BATS request reproduces the data behind the NASDAQ-qualified Basic-plan chart.
The live final bar is queried sequentially and is excluded because its close
and volume can legitimately change between the two requests.

## Earlier aggregate-weekly candidates (superseded)

The table below records the original aggregate-weekly `1/1` hypothesis for
provenance. It is not the protected daily-chart state machine. The subsequent
daily-chart investigation in `FVB_HISTORY_SCOPE_ANALYSIS.md` supersedes these
FVB targets with the confirmed repeated-weekly, per-daily-bar `5/5` model.

These anchors exclude the open week and open month. They are preferable to a
live-label comparison.

| Symbol | Completed week | FVB basis | FVB U1 | FVB U2 | Completed month | BX short |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| IREN | 2026-07-27 | 46.286003787879 | 79.284590748024 | 112.283177708168 | 2026-07 | -13.628083452957 |
| NBIS | 2026-07-27 | 150.816062878788 | 185.002829861546 | 219.189596844303 | 2026-07 | 30.764240848619 |
| CIFR | 2026-07-27 | 18.571262878788 | 29.916962908565 | 41.262662938342 | 2026-07 | 23.342333508408 |
| NVDA | 2026-07-27 | 194.505774242424 | 262.602697450605 | 330.699620658785 | 2026-07 | -12.226996579239 |
| AMD | 2026-07-27 | 333.554116666667 | 452.081792984998 | 570.609469303329 | 2026-07 | 41.902774266421 |

The FVB values use the `1/1` pivot candidate. The BX values in this superseded
table also used the rejected first-sample EMA seed; the accepted full-window
SMA-seeded results are in `independent_validation_2026-08-05.md`.
