# FVB intraday realtime projection analysis

This analysis uses the split-adjusted NVDA checkpoint captured on the `4H`
chart on 2026-08-05:

```text
basis = 195.470577
U1    = 261.096050
U2    = 326.721522
```

The calculation used 5,305 TradingView `4H` bars beginning 2016-01-04 and the
native weekly history. The open week contained five `4H` bars at the time of
the test. Threshold arrays and fixed `5/5` pivots ran in the chart-bar context.

## Projection variants

The feed had moved slightly by the reproduction run, so comparisons use the
scale-independent median-pivot ratio. The captured ratio is
`261.096050 / 195.470577 = 1.3357306967`.

| Projection behavior | Final basis source | Median-pivot ratio | Result at captured basis |
| --- | --- | ---: | ---: |
| Previous confirmed week on every bar | previous week | 1.335730692997 | U1 259.807 at the previous basis; fails |
| Developing week on final realtime bar only | open week | 1.335730692997 | 261.096049 / 326.721522; pass |
| Developing week on all five open-week bars | open week | 1.335730692997 | 261.096049 / 326.721522; pass |
| Current weekly tuple across every historical week | open week | 1.329607267631 | about 259.899 / 324.328; fails |
| Historical lookahead-off plus realtime developing bar | open week | 1.335730692997 | 261.096049 / 326.721522; pass |

The captured row proves that the final realtime `4H` bar receives the
developing weekly tuple and basis. It does not, by itself, mathematically
distinguish final-bar-only projection from replacing all five bars in the open
week: the extra four repeated tuples did not cross a median rank boundary, so
both variants happen to produce the same final level.

It does rule out projecting the current weekly tuple across every historical
week. That lookahead-on-style history changes the state median and misses both
targets materially.

## Recommended API rule

Expose realtime behavior explicitly rather than inferring it from wall-clock
time:

```text
realtime_last_bar = true
last_calculation_bucket_complete = false
```

When enabled:

1. Preserve the existing previous-confirmed weekly projection for every
   historical chart bar, including completed `4H` bars earlier in the open
   week.
2. On the final realtime chart bar only, substitute the current developing
   weekly OHLCV tuple and its developing weekly SMA-33 basis.
3. Advance the chart-context threshold and pivot state once with that tuple.
4. Reject `realtime_last_bar=true` when the last calculation bucket is marked
   complete.

The observed `4H` realtime path enables this flag; the independently observed
`1D` path leaves it disabled and continues to use the previous confirmed week.
The calculation engine should accept that runtime state explicitly instead of
guessing from timestamps. The two checkpoints are not enough to claim that
every possible intraday resolution always enables it.

This mirrors TradingView's realtime exposure under lookahead-off semantics,
does not repaint the whole open week, and preserves the independently
validated daily confirmed-history behavior. Replacing the entire open week
should require a separate explicitly repainting mode if later historical
crosshair evidence demonstrates that behavior; the current checkpoint does
not justify making it the default.
