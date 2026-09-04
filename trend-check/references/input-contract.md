# Trend-check input contract

## Preferred collector

```bash
python3 trend-check/scripts/collect_trend_data.py NASDAQ:IREN
```

Use `--adjustment dividends` only when the chart uses dividend adjustment.
Price data comes from the repository's raw TradingView history client, not
Yahoo. The collector requests exact 1D, 1W, and 1M series.

## Required fields

Require:

- snapshot timestamp, adjustment, current price, and `last_bar_may_be_open`;
- `data_quality.passed=true`; malformed weekly role evidence blocks a
  recommendation;
- `fib_active_map.analysis_hierarchy` with
  `weekly_structure_ancestry.bullish/bearish.{macro,trend,internal}`, strict
  weekly confidence slots, ordered decision-pruned `weekly_internal.active`,
  diagnostic `weekly_internal.suppressed`,
  `daily_tactical.bullish/bearish`, and monthly context;
- `macro_context.weekly_external` with `decision_usage`, plus top-level
  `suppressed_sources` for debug provenance;
- exact confirmed `S`, `T`, SMZ `.618–.786`, IB/IS `.786–.826`, `.826`, and
  structural invalidation `S` for every populated slot;
- `signal`, `entry_confirmation`, and three distinct `risk_levels`;
- ordered support/resistance clusters, conflicts, and decision surface;
- state-only `extension_state` records with no numeric provisional anchors;
- completed daily pivot and break-of-structure events used by the collector to
  confirm reactions, including `latest_completed_bar` for signal freshness.

Use 1W external structure as the governing cycle, 1W internal structures as
parallel corrective/continuation legs, and 1D as tactical confirmation. Treat
1M Fib zones as non-actionable by default; its confirmed direction is secular
context only. Do not use 4H, FVB, BX, or volume in this workflow.

Weekly macro sources use the strict wick-fractal confirmation, default three
completed candles on each side. Weekly trend sources require a separate
two-left/two-right wick-fractal `role_confirmation` inside the 104-week
decision lookback; that detector cannot rerank macro. Nested weekly internal
sources carry `anchor_method=weekly-close-confirmed-wick-extremes` plus
`validation.S/T`.
Their completed closes validate a turn with one candle on each side; their Fib
coordinates are the wick extremes from the candidate/confirmation window.
Keep both facts and never promote a nested source into a null strict slot.
After confirmation, the first completed weekly close beyond the internal
`S.validation_close` close-invalidates that role. This is independent from the
later Fib-origin invalidation rule at the wick `S`.

Weekly internal and daily tactical records have independent lifecycle rules.
An identical wick `S/T` pair can therefore be absent from weekly ancestry while
remaining present under `daily_tactical`. Consumers must label the surviving
record as daily only and must not infer weekly confluence from matching prices.

## Lifecycle contract

Only a confirmed active anchor may emit zones. The active map must enforce:

```text
candidate           hidden
confirmed/active    zones emitted
endpoint broken     old zones removed immediately
extending           state only; replacement endpoint hidden
deep-zone failed    .826 failed; S may remain valid
invalidated         source-timeframe close beyond S; zones removed
close-invalidated   internal weekly close beyond S validation close; role and zones removed
consumed            farther confirmed T from same S replaced it; diagnostic only
decision-superseded older weekly internal S shares direction and T with a
                    later protected S; diagnostic until the newer S fails
```

Consumed, endpoint-broken, provisional, and invalidated legs cannot count as
confluence. `anchor_candidates`, raw legs, and structural legs are diagnostics;
the skill must not use them to override `analysis_hierarchy`. Retained nested
sources inside `analysis_hierarchy.weekly_internal.nested/active` are
actionable hierarchy data, not raw diagnostics. `suppressed_sources` and
`weekly_internal.suppressed` never supply a zone, signal, conflict, or
confluence fact to the skill in that internal scope. If the same source also
appears under `macro_context`, evaluate that external role independently.
`weekly_internal.active` can therefore contain a structurally active source
whose old zone is `deep-breached`; preserve its `S` invalidation context but do
not present the failed zone as current support/resistance. Reclaim restoration
is progressive and close-based: `.826`=`ib-reclaimed`, `.786`=`smz-reclaimed`,
and `.618`=`fully-reclaimed`. Preserve the exact stage and do not equate a
partial reclaim with pristine support/resistance.
Do not emit `extending` after a historical `T` break unless a current
unconfirmed replacement endpoint exists.

The external weekly source is always retained as trend context. It enters
`sources` and the immediate support/resistance map only when
`decision_usage.decision_eligible=true`: the current bar is testing its zone,
or no intact same-direction weekly internal zone remains.

## Signal contract

Bullish stages:

```text
STRONG_SUPPORT_REACHED   current bar entered bullish SMZ
IB_ENTRY_WATCH           current bar reached deeper bullish IB
BUY_CONFIRMED            confirmed 1D reaction low plus completed break above lower high
SUPPORT_ZONE_FAILED      completed parent-timeframe close beyond .826
BULL_STRUCTURE_INVALIDATED completed parent-timeframe close beyond S
```

Bearish stages mirror them with `STRONG_RESISTANCE_REACHED`, `IS_ENTRY_WATCH`,
`TRIM_OR_SHORT_CONFIRMED`, `RESISTANCE_ZONE_FAILED`, and
`BEAR_STRUCTURE_INVALIDATED`. Open-bar touch stages carry `provisional=true`.
`entry_confirmation.confirmed` may remain true historically;
`entry_confirmation.is_current_trigger` must also be true for the confirmed
label to be an active signal.

## Position state

Position facts come only from the user: direction, average entry, and intended
risk timeframe. When any is missing, provide prospective long and short plans
and do not claim `HOLD`, `ADD`, `REDUCE`, or `EXIT`.

Execution preference may also come from the user. This skill defaults to
`location-first`; use `confirmation-first` only when requested. Optional ATR or
beta inputs may adjust an execution buffer, but they never select anchors or
change the Fib trend. When no volatility input is available, report the exact
unbuffered structural boundary and do not fabricate a delta.

## Data quality gates

Stop short of a recommendation when `data_quality.passed=false`,
adjustment/session differs across inputs, 1D or 1W is missing,
`analysis_hierarchy` conflicts with its active sources, or the claimed
confirmation comes only from an unfinished candle.
