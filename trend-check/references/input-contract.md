# Trend-check input contract

## Preferred collector

```bash
python3 trend-check/scripts/collect_trend_data.py NASDAQ:IREN
```

Use `--adjustment dividends` only when the chart has dividend adjustment
enabled. The collector uses the validated raw TradingView client and excludes
4H from the thesis.

## Required data

### Fib structure

Require `1D`, `1W`, and `1M` records. For each timeframe require:

- deterministic `active_map` with confirmed sources, support/resistance
  clusters, role transitions, conflicts, exclusions, and developing preview;
- tactical, primary BOS, and macro structural hierarchy;
- current OHLCV and `last_bar_may_be_open`;
- latest confirmed bullish and bearish legs;
- current developing leg, when present;
- S/T anchors and confirmation timestamps;
- Fib `.618/.786/.826`, IB/IS `.618–.786`, SMZ `.786–.826`, and the `.826`
  OTE line;
- current close and wick relation to each zone;
- `.826` deep-zone failure, `S` structural invalidation, and `T` continuation.

Interpret Fib `0` as ending anchor `T`. A bearish leg's `T` is a possible
downside target only after intervening support fails.

Use top-level `fib_active_map` for the immediate multi-timeframe map. Use a
cluster's `display_ranges` as the strongest overlap for analysis/charting and
retain `range` only to disclose the full connected union. Identical
direction/S/T anchors across timeframes are already deduplicated. Do not count
or revive structurally invalidated sources from raw history.

Keep `developing_preview` separate. It may show a current tactical or
structural continuation that is visually relevant, but its endpoint can still
move. Treat `role_transitions` as failed support overhead or reclaimed
resistance below, not as active zones in their original role.

### Fair Value Bands

Use the validated profile:

```text
OHLC4, SMA 33, width 1/1, Cross, up Low, down High
```

Require:

- native weekly confirmed and developing states;
- monthly-configured FVB projected on the weekly chart using confirmed monthly
  input;
- native monthly confirmed and developing states for thesis context;
- color/direction, lower threshold, basis, upper threshold, and price relation.

Treat `lower_threshold_boosted..upper_threshold_boosted` as the active FVB
band. Treat `upper_1..3` and `lower_1..3` as secondary deviation targets, not
the primary support/resistance band.

Direction mapping:

```text
+1 = green
-1 = red
 0 = uninitialized
```

### Monthly BX

Use the validated `5/20/5`, `20/5`, T3 `5, 0.7` configuration. Require the
last completed month and current developing month separately:

- short, long, and T3 values;
- sign and one-/three-period change;
- zero-cross direction;
- histogram state.

```text
bright_green = short > 0 and rising  = buyer pressure rising
dark_green   = short > 0 and falling = buyer pressure weakening
light_red    = short <= 0 and rising = seller pressure weakening
dark_red     = short <= 0 and falling = seller pressure rising
```

Use `short` for cyclical pressure and `long` for slower background bias.

### Volume

Use completed 1D bars. Require:

- latest completed daily volume;
- ratio to the prior 20 completed-day median;
- four-day price and volume direction;
- current-day volume separately marked provisional.

The collector labels ratio `<0.8` low and `>1.2` high. These are explicit
heuristics, not course facts. Never compare an incomplete day's raw volume to a
full-day baseline unless it is time-normalized.

### Position state

Position state is supplied by the user, not inferred from market data. Accept:

- direction: `flat`, `long`, `short`, or `unknown`;
- average entry price;
- intended risk timeframe, normally `1D` or `1W`;
- optional prior add prices and user-defined hard-risk constraint.

Position size is not required to identify price levels. Do not invent it. When
direction, average entry, or risk timeframe is missing, state what is missing
and provide prospective long and short plans instead of a `HOLD`, `ADD`,
`REDUCE`, or `EXIT` instruction.

## Data quality gates

Stop short of a recommendation and report the missing evidence when:

- adjustment/session differs across inputs;
- one of 1D/1W/1M is missing;
- FVB configuration differs from the validated profile;
- monthly BX has insufficient warm-up;
- a claimed confirmation comes only from an open candle;
- exact zone anchors cannot be identified.
