# Market-structure datasource contract

## Purpose

The scanner is a deterministic data producer. Signal labels describe location,
confirmation, and failure stages; they are not personalized orders. A human or
agent applies position and risk policy without changing the anchors.

Recommended full scan:

```bash
python3 scan_fib_zones.py IREN --timeframes 4H 1D 1W 1M --json
```

## Top-level JSON

```text
parameters       requested timeframes, history size, adjustment and config
timeframe_data   one independent record per symbol and exact source timeframe
cross_timeframe_active_maps  confirmed active sources clustered by symbol
```

`analysis` is absent by default. It appears only with `--include-analysis` and
is outside this datasource contract.

## Timeframe record

```text
symbol
timeframe
source
  feed
  bars
  first_bar
  last_bar
  last_bar_may_be_open
current_bar      timestamp and raw OHLCV
detected_structure
  trend
  confirmed_pivots
  breaks_of_structure
  confirmed_setups
  normalized_swing_legs
  two_by_two_weekly_trend_legs
  close_confirmed_weekly_internal_legs
  hierarchical_structural_legs
configuration    pivot, ATR, BOS and Fibonacci parameters
legs             recent legs plus required bullish/bearish/developing legs
weekly_trend_legs independent 2-left/2-right weekly wick-fractal legs
weekly_internal_legs relaxed completed-close weekly turns with wick Fib prices
structural_legs  BOS primary legs, macro composites and developing extensions
anchor_candidates ranked active confirmed S/T choices and selection policy
completed_structure_events confirmed pivots and BOS events used for 1D triggers
active_map       filtered confirmed map plus state-only extension records
```

`detected_structure.trend` is a separate BOS-derived fact. It does not filter
the `legs` array.

Live `last_bar_may_be_open` is timeframe-aware. It is false after the relevant
regular session has completed, including Friday daily and weekly bars observed
on a weekend; it can differ across `1D`, `1W`, and `1M` in one snapshot.

## Anchor-candidate record

`anchor_candidates` is grouped by direction and contains the complete eligible
ranked ledger. Its policy reports the hard filters, ranking dimensions,
ambiguity margin, role-retention margin, and indicator boundary.

`anchor_candidates.excluded.skipped_directional_extreme_leg_ids` identifies
otherwise active legs rejected because a confirmed higher high (bullish) or
lower low (bearish) exists between their proposed anchors.
`endpoint_broken_leg_ids` records confirmed legs removed after price continued
beyond `T`. `consumed_same_origin_leg_ids` records nearer endpoints replaced by
a farther confirmed `T` from the same protected `S`. Neither group can enter the
active map or confluence.

Each candidate contains:

```text
candidate_id
representative_leg_id
direction
status
hierarchy / hierarchies
component_count
candidate_class      recent_continuation | bos_origin | regime_origin |
                     structural_alternate
roles                one or more structural provenance roles
scopes               tactical | structural | macro memberships
rank                 global structural-quality rank
scope_ranks          independent tactical / structural / macro ranks
scope_selection      primary | alternate | eligible | not-applicable per scope
selection            primary | alternate | eligible
structural_score_0_100
score_breakdown
decision_relevance   expected role, relation, distance, and independent rank
reason_codes
anchors / zones / reference_levels / lifecycle
source_leg_ids
contains_weekly_trend_source
weekly_trend_endpoint_pair
weekly_trend_validation
```

`directions.bullish` and `directions.bearish` expose global structural quality,
independent tactical/structural/macro scope summaries, nearest-price decision
relevance, retained alternates, and ambiguity. `eligible` candidates remain
available for audit but are not promoted to `active_map`.

## Leg record

Each leg contains:

- `leg_id`, `direction`, `status`, `hierarchy`, `component_count`, and
  publication `confirmed_index`;
- flags identifying the latest confirmed leg for its direction and the current
  developing leg;
- a factual state evaluated at the scan timestamp;
- `S` and `T` prices, timestamps, swing roles, and confirmation timestamps;
- distance in price, percent of `S`, and ATR multiples;
- exact Fib `0`, `.618`, `.786`, `.826`, and `1` prices;
- `SMZ` spanning `.618–.786`;
- adjacent narrower/deeper bullish `IB` or bearish `IS` spanning `.786–.826`;
- `OTE` as the `.826` boundary;
- current close relation and current-bar overlap against both zones;
- the `.826` deep-zone boundary, structural invalidation `S`, and continuation
  confirmation `T`.

Fib roles are explicit: Fib `0` is ending anchor `T`; Fib `1` is starting
anchor `S`.

On `1W`, `weekly_trend_legs` is calculated independently inside the 104-week
decision lookback with two wick pivots on the left and two completed wick
pivots on the right. It never supplies or
reranks the strict macro slot. A selected trend ancestry record exposes
`role_confirmation` with the qualifying 2/2 S/T pivots, their confirmation
timestamps, and the unchanged wick Fib coordinates.

When identical wick anchors qualify under more than one confirmation method,
the deduplicated candidate retains `role_evidence.macro/trend/internal`.
Ancestry materializes the evidence for the requested role while the decision
map and confluence continue counting the S/T pair once.

`weekly_internal_legs` separately supplements the strict pivot stream. Each
record has `anchor_method=weekly-close-confirmed-wick-extremes` and a
`validation` object:

```text
method / pivot_basis / fib_geometry / left_bars / right_bars
invalidation_rule
fib_origin_invalidation_rule
S / T
  validation_index / validation_timestamp / validation_close
  confirmed_at
  fib_extreme_index / fib_extreme_timestamp / fib_extreme_price
```

The completed close validates the turn. `fib_extreme_price`, also exposed as
the anchor price, is the wick used to calculate Fib levels. The wick may belong
to the right-side confirmation week. After confirmation, the first completed
weekly close beyond `validation.S.validation_close` sets
`market_structure_status=close-invalidated` and removes the internal role.
This is independent from a completed close beyond the wick `S`, which governs
the Fib-origin lifecycle. Lifecycle decisions at `.826`, wick `S`, and `T`
still require completed source-timeframe closes.

## State vocabulary

```text
inside-ib
inside-is
inside-smz
between-structural-boundaries
continuation-confirmed
structure-invalidated
```

The state describes the current close. Open-bar overlap remains useful as a
live observation, but any close-based inference must wait until that exact
source-timeframe candle is complete.

## Lifecycle record

Every leg exposes path-dependent completed-candle facts:

```text
structural_status
zone_status
anchor_status
entry_area_first_touched_at
entry_area_touch_count
entry_area_overlap_bar_count
fib_0_826_breached_at
latest_fib_0_826_breach_at
reclaim_stage
reclaimed_0_826_at
latest_reclaim_0_826_at
reclaimed_0_786_at
latest_reclaim_0_786_at
reclaimed_0_618_at
latest_reclaim_0_618_at
continuation_T_reached_at
structure_invalidated_S_at
causal_reaction
  zone_available_at
  first_touch_at / latest_touch_at / touch_count
  deepest_retracement_ratio / deepest_level
  first_expected_direction_exit_at / latest_expected_direction_exit_at
  expected_direction_exit_count / bars_since_expected_direction_exit
  post_touch_continuation_T_reached_at
  status
```

`structure_invalidated_S_at` is persistent. `zone_status` describes the most
recent breach/reclaim state rather than letting an old reclaim hide a newer
breach. `causal_reaction` begins after the anchor confirmation bar, so a zone
cannot receive credit for a bounce or rejection that occurred before it was
knowable.

## Active-map record

Each timeframe record contains:

```text
active_map
  sources             selected confirmed active sources
  structure_layers    tactical / structural / macro primaries and alternates
  supports            currently valid bullish clusters
  resistances         currently valid bearish clusters
  structure_surface   ordered ladders, governing zones, causal reactions
  decision_surface    nearest tactical and governing support/resistance
  role_transitions    confirmed .826-failed support/resistance with no completed reclaim
  conflicts           exact support/resistance intersections
  extension_state     direction/scope only; provisional numeric anchors hidden
  excluded_counts
```

`selected_anchor_candidate_ids` identifies the retained ranked candidates.
Each confirmed source has `anchor_candidate` provenance containing structural
rank, scope ranks/selections, decision relevance, class, roles, score, and
reason codes.

Cluster `range` is the auditable union of all connected sources.
`display_ranges` contains the maximum-overlap subrange suitable for a clean
chart rectangle. `strongest_overlaps` names the contributing source ids and
timeframes. `zone_overlaps` splits the range at every source's SMZ/IB/IS
boundary and identifies the exact contributing subzone for every segment;
`decision_overlap` is the segment nearest current price. Major strength requires
at least three simultaneous sources across two timeframes; two sources are
confluence.

The top-level `cross_timeframe_active_maps` separates structural context from
decision-active sources. `macro_context.weekly_external` always preserves the
strict external trend anchor and its lifecycle. `sources`, support/resistance
clusters, conflicts, and confluence contain only decision-eligible weekly
internal, daily tactical, and conditionally promoted external sources. Monthly
Fib zones remain diagnostic.

Within weekly internal structure, sources sharing direction and the same `T`
are a single decision family. The latest protected `S` remains active;
`suppressed_sources` retains older starts with `scope=weekly_internal`,
`superseded_by`, and the exact completed-close condition that can reactivate
that internal role. A source that also defines external structure remains
available independently under `macro_context`. Suppressed, consumed,
endpoint-broken, and invalidated candidates never enter confluence.

`analysis_hierarchy` exposes both directions in parallel:

```text
weekly_structure_ancestry
  bullish / bearish
    macro / trend / internal          one selected 3/3, 2/2, and 1/1-close
                                     controller per role or null
weekly_external.bullish / bearish    strict governing source or null
weekly_internal.bullish / bearish    strict internal source or null
weekly_internal.nested.bullish / bearish
                                     active relaxed internal controller
weekly_internal.active.bullish / bearish
                                     pruned trend+internal union
weekly_internal.suppressed.bullish / bearish
                                     same-T historical starts, debug only
daily_tactical.bullish / bearish     tactical timing source or null
monthly_context                      direction only
```

Consumers should use `weekly_structure_ancestry` for the normal macro, trend,
and internal hierarchy. They must not interpret a relaxed nested source as
strict merely because no strict source exists; the strict slot remains null in
that case. The selected internal controller is resolved before lifecycle
filtering; if it is close-invalidated, the algorithm leaves the internal role
null instead of
falling back to an older nested leg.

Each external macro-context record includes:

```text
decision_usage
  tier                  macro_context
  decision_eligible     true only when promoted
  confluence_eligible   same as decision_eligible
  reason                current-external-zone-test |
                        no-intact-same-direction-internal-zone |
                        intact-internal-structure-governs
```

Each actionable source also exposes:

```text
signal
  label / provisional / confirmation_required / trade_confirmed
entry_confirmation
  confirmed / status / is_current_trigger / triggered_at / reaction_pivot /
  broken_pivot / confirmation_close
risk_levels
  tactical_stop          confirmed 1D reaction low/high, or null
  zone_failure           parent .826 and timeframe
  structural_invalidation parent S and timeframe
```

Location labels are `STRONG_SUPPORT_REACHED`, `IB_ENTRY_WATCH`,
`STRONG_RESISTANCE_REACHED`, and `IS_ENTRY_WATCH`. Completed 1D structure can
promote them to `BUY_CONFIRMED` or `TRIM_OR_SHORT_CONFIRMED`. `.826` failures
emit `SUPPORT_ZONE_FAILED` or `RESISTANCE_ZONE_FAILED` while `S` remains the
separate structural invalidation.

`confirmed=true` records that the setup produced a valid historical daily
break. `is_current_trigger=true` only when that event is the latest completed
daily bar. Only the latter may emit a current `BUY_CONFIRMED` or
`TRIM_OR_SHORT_CONFIRMED` signal.

The trend collector adds a Fib-only `market_phase` record with 1M direction as
context, the strict 1W external cycle, separate strict and newest nested 1W
internal directions, 1D tactical phase, external premium/discount, and
distinct external/strict-internal/nested-internal/tactical invalidations. Its
effective weekly internal direction uses the newest nested source when one is
available, otherwise the strict source, without deleting either view. A newer
confirmed daily source takes precedence over an older state-only extension.
FVB, BX, volume, 4H, and monthly Fib zones are explicitly excluded.

## Recommendation boundary

No leg contains `position_size` or an executable `stop_loss`. Signals and risk
levels are structural facts for a later analysis layer; they are not orders.
