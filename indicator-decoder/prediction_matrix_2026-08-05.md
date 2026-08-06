# Blind prediction matrix — 2026-08-05

> **Superseded BX warmup:** the BX columns below preserve the original blind
> predictions, which used a first-sample EMA seed. Expanded completed-month
> holdouts later rejected that seed and confirmed a full-window SMA seed. Use
> `independent_validation_2026-08-05.md` for accepted BX evidence.

These values were calculated before inspecting the corresponding TradingView
plots. They use the reconstructed indicator code in this directory and the
following visible settings:

- Fair Value Bands: calculation timeframe `1W`, source `OHLC4`, smoothing
  `SMA`, length `33`, threshold/deviation width `1`, trend mode `Cross`, up
  source `Low`, down source `High`.
- BX: timeframe `1M`; short lengths `5, 20, 5`; long lengths `20, 5`.
- `FVB 1/1` and `FVB 5/5` mean pivot-left/pivot-right confirmation lengths.
- `U1` and `U2` are the first and second upper deviation targets. The basis is
  identical for both pivot candidates.

## Live intraday predictions

Calculated at `2026-08-05T16:37:58Z`, using Nasdaq historical bars through
2026-08-04 plus Nasdaq's live regular-session high, low, volume, and last sale.
Quote timestamps were 12:37–12:38 PM ET. Values are rounded only for display.

| Symbol | Quote/last | Basis | FVB 1/1 U1 | FVB 1/1 U2 | FVB 5/5 U1 | FVB 5/5 U2 | BX short |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IREN | 40.3399 | 46.2905 | 79.2922 | 112.2940 | 104.4661 | 162.6417 | -18.8487 |
| NBIS | 225.6450 | 154.3926 | 187.9523 | 221.5119 | 211.1806 | 267.9687 | 31.2701 |
| CIFR | 19.5100 | 18.7357 | 30.1818 | 41.6279 | 37.2498 | 55.7639 | 4.8493 |
| NVDA | 221.2300 | 195.4702 | 260.5901 | 325.7100 | 284.0599 | 372.6497 | -0.0557 |
| AMD | 487.2700 | 341.8563 | 454.2120 | 566.5677 | 513.0786 | 684.3009 | 37.3211 |
| XOM | 152.3550 | 146.1405 | 168.9138 | 191.6872 | 187.0155 | 227.8905 | 7.2513 |
| SPY | 771.5400 | 708.4301 | 767.7877 | 827.1453 | 781.1195 | 853.8089 | 20.6431 |
| AAPL | 308.8000 | 280.5670 | 325.2431 | 369.9191 | 340.8337 | 401.1004 | 25.2918 |

These are moving targets. The Fair Value Bands basis changes with the open
weekly candle's OHLC4, and BX changes with the open monthly candle's close.

## Prior-close predictions

This is the reproducible comparison anchor using only completed Nasdaq daily
bars through 2026-08-04. It was calculated at `2026-08-05T16:36:41Z`.

| Symbol | 2026-08-04 close | Basis | FVB 1/1 U1 | FVB 1/1 U2 | FVB 5/5 U1 | FVB 5/5 U2 | BX short |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IREN | 40.8500 | 46.2943 | 79.2989 | 112.3034 | 104.4748 | 162.6553 | -18.5588 |
| NBIS | 225.7400 | 154.3933 | 187.9531 | 221.5130 | 211.1816 | 267.9699 | 31.2791 |
| CIFR | 20.3800 | 18.7478 | 30.2014 | 41.6549 | 37.2740 | 55.8001 | 7.8433 |
| NVDA | 211.9400 | 195.3304 | 260.4038 | 325.4771 | 283.8568 | 372.3832 | -9.0847 |
| AMD | 518.5800 | 342.0935 | 454.5272 | 566.9608 | 513.4346 | 684.7757 | 42.1963 |
| XOM | 153.9600 | 146.1527 | 168.9279 | 191.7031 | 187.0311 | 227.9095 | 9.1794 |
| SPY | 771.3300 | 708.4024 | 767.7577 | 827.1130 | 781.0890 | 853.7755 | 20.5789 |
| AAPL | 309.3800 | 280.5714 | 325.2481 | 369.9249 | 340.8391 | 401.1067 | 25.5077 |

## Data coverage and feed caveats

The primary source was Nasdaq's public historical API. `SPY` was requested as
asset class `etf`; the other symbols used `stocks`. The endpoint returned these
usable ranges:

| Symbol | First bar | Last completed bar | Daily bars | Weekly bars | Monthly bars |
| --- | --- | --- | ---: | ---: | ---: |
| IREN | 2021-11-17 | 2026-08-04 | 1,181 | 247 | 58 |
| NBIS | 2016-08-04 | 2026-08-04 | 1,848 | 385 | 90 |
| CIFR | 2020-12-07 | 2026-08-04 | 1,420 | 296 | 69 |
| NVDA | 2016-08-04 | 2026-08-04 | 2,513 | 523 | 121 |
| AMD | 2016-08-04 | 2026-08-04 | 2,513 | 523 | 121 |
| XOM | 2016-08-04 | 2026-08-04 | 2,513 | 523 | 121 |
| SPY | 2016-08-04 | 2026-08-04 | 2,512 | 523 | 121 |
| AAPL | 2016-08-04 | 2026-08-04 | 2,513 | 523 | 121 |

Nasdaq limits long-lived symbols to roughly ten years through this endpoint.
That is ample warmup for BX but can change Fair Value Bands targets because
the pivot/deviation medians retain long state. A Yahoo full-history sensitivity
check at `2026-08-05T16:38:48Z` produced materially different FVB targets for
some long-lived symbols while leaving the basis and BX nearly unchanged:

| Symbol | Full-history start | FVB 1/1 U1/U2 | FVB 5/5 U1/U2 | BX short |
| --- | --- | ---: | ---: | ---: |
| IREN | 2021-11-17 | 79.2921 / 112.2937 | 104.4658 / 162.6411 | -18.8543 |
| NBIS | 2024-10-21 | 307.7342 / 461.0750 | 323.1756 / 491.9579 | 29.0761 |
| CIFR | 2020-10-20 | 30.1817 / 41.6276 | 37.2494 / 55.7631 | 4.8646 |
| NVDA | 1999-01-22 | 263.9001 / 332.3298 | 273.0505 / 350.6305 | -0.0516 |
| AMD | 1980-03-17 | 458.9713 / 576.0863 | 509.4834 / 677.1107 | 37.3006 |
| XOM | 1970-01-02 | 160.6377 / 175.1351 | 164.6231 / 183.1058 | 7.1642 |
| SPY | 1993-01-29 | 762.1744 / 815.9284 | 781.1319 / 853.8433 | 20.7039 |
| AAPL | 1980-12-12 | 338.5106 / 396.4541 | 351.3655 / 422.1638 | 25.2786 |

The Yahoo NBIS series starts only in 2024, whereas Nasdaq preserves an older
listing lineage. It is therefore not an equivalent NBIS history and should not
be used to reject the Nasdaq/TradingView comparison. More generally, exact
validation should compare completed bars from TradingView's own export and
match symbol adjustment/session settings; live quote differences are expected.
