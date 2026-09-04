# Fibonacci market-structure datasource algorithm

## Scope

The executable consumes chronological TradingView OHLCV bars and produces a
deterministic, recommendation-free map of recent Fibonacci swing legs for each
requested timeframe. Every timeframe is calculated independently.

The default output contains:

- raw source and current-bar facts;
- confirmed pivots and normalized alternating swing legs;
- BOS-backed primary legs and same-direction macro composites;
- a ranked ledger of active confirmed anchor candidates, with selection reasons;
- a deterministic active map of confirmed support and resistance sources;
- state-only extension alerts when a confirmed `T` is exceeded before a
  replacement endpoint confirms; provisional prices remain diagnostic-only;
- exact Fib levels, adjacent zones, and invalidation/continuation boundaries.

This is an explicit interpretation of the course material, not recovered
TradingView source code. The lessons did not define mechanical anchor rules, so
pivot width, ATR filtering, and history length remain visible configuration.
There are no symbol-specific overrides.

## Default configuration

```text
strict pivot left/right 3 / 3 source-timeframe wick extremes
weekly trend pivot      2 wick bars left / 2 wick bars right
weekly internal turn    1 completed close left / 1 completed close right
ATR                    Wilder ATR(14)
minimum swing          1.5 ATR
BOS buffer             0.1 ATR beyond a confirmed pivot, on close
SMZ                    0.618–0.786
IB/IS                  0.786–0.826
Optimal Trade Entry    0.826 boundary
recent legs emitted    5, plus required current legs
anchor ambiguity       retain candidates within 8 score points of rank 1
role retention         retain key structural roles within 25 score points
candidate cap          6 retained anchors per direction/timeframe
origin lookback        300 4H / 260 1D / 104 1W / 60 1M bars
```

Supported scans use raw `4H`, `1D`, `1W`, and `1M` bars. No lower timeframe is
resampled to manufacture a higher timeframe.

For live scans, `last_bar_may_be_open` is calculated from the bar timestamp,
timeframe, and US regular-session close plus a 15-minute finalization delay.
A Friday daily/weekly candle is therefore completed on Saturday, while the
same month's monthly candle remains provisional. `--as-of` scans are always
treated as completed point-in-time inputs.

## Pivot confirmation

The strict pivot stream is used for weekly macro/external structure and the
normal daily/monthly detector. A
candidate high at index `i` is confirmed only after `pivot_right` later bars
exist. Its high must be greater than all left-side highs and greater than or
equal to all right-side highs. The low rule is mirrored. With the default
configuration this is a three-left/three-right wick fractal.

Weekly trend structure has an independent two-left/two-right wick-fractal
stream inside the 104-week decision lookback. It cannot change the strict macro selection. Candidate endpoints are
grouped by confirmed `T`: the latest structurally significant endpoint is the
governing trend family, and the latest protected two-by-two `S` in that family
becomes the trend anchor. A family identical to the newest internal controller
is skipped when another confirmed trend family exists. The trend role records
its two-by-two confirmation separately even when the same S/T pair also exists
in the strict or close-confirmed source stream.

Weekly internal structure also has a deliberately more responsive nested
stream. A completed weekly close is a candidate turn when it is below/above
the prior completed weekly close and no worse than the next completed weekly
close. The next completed week confirms it. The close validates that the turn
exists; it is not the Fib price. The Fib `S` or `T` is the lowest low or highest
high across the candidate week and its one-week confirmation window. The wick
can therefore occur on the confirmation candle. An unfinished week cannot
validate a turn or supply an actionable endpoint.

After an internal leg confirms, its close structure is invalidated by the
first completed weekly close beyond its `S.validation_close`: below for a bull
and above for a bear. This does not wait for another pivot or right-side
confirmation. The wick `S` remains a separate Fib-origin invalidation level;
survival of that wick does not keep a close-invalidated internal controller
actionable.

The ATR excursion filter requires a candidate pivot to be at least
`minimum_swing_atr × ATR(i)` away from the latest confirmed opposite pivot.
ATR warm-up uses only current and earlier bars.

Confirmed pivots are normalized before legs are formed:

- consecutive highs collapse to the higher high;
- consecutive lows collapse to the lower low;
- the retained sequence therefore alternates low/high/low/high.

Each adjacent normalized pair becomes a confirmed leg. A low followed by a
high is bullish; a high followed by a low is bearish.

## Developing leg

After the last confirmed normalized pivot, the algorithm searches only later
bars for the most extreme price in the expected direction:

- after a low, use the highest subsequent high;
- after a high, use the lowest subsequent low.

The provisional endpoint is retained only in raw diagnostic leg history when it
is directional and meets the same minimum-ATR excursion. It never emits an
actionable zone. Standard output reports only `extending`, whether a replacement
candidate exists, and the number of right-side bars required; it hides the
candidate's numeric `S`, `T`, and ranges.

The scanner also extends the latest confirmed tactical leg in each direction
when a later price extreme continues beyond its `T`. This produces a
`developing` primary extension without replacing the adjacent developing leg.
For example, a weekly chart can retain both the most recent lower high and the
older protected weekly high as provisional bearish anchors to the same current
low.

## Structural hierarchy

The raw hierarchy has three scopes:

```text
tactical  adjacent normalized pivots
primary   one accepted break-of-structure setup
macro     consecutive same-direction BOS setups collapsed to their protected
          origin and furthest confirmed target
```

Every BOS setup remains available as a primary leg. A macro leg is added only
for a run containing at least two same-direction setups. Macro composites can
extend when a later same-direction BOS confirms; this is path-dependent
evolution, not use of future bars.

An accepted target must occur after `S` and extend in price from `S`: above it
for bullish structure and below it for bearish structure. Merely clearing the
older pivot broken by BOS is not sufficient.

On `1W`, the two-left/two-right wick stream produces the trend layer, while the
relaxed completed-close pivots produce an additional nested internal stream
within the 104-week internal lookback. Neither can redefine the strict weekly
macro cycle. At the cross-timeframe decision layer,
same-direction internal legs that terminate at the same confirmed `T` form one
family. Only the latest protected `S` remains decision-active; older starts are
kept as suppressed diagnostics and become eligible again only if the newer
`S` invalidates. Legs with different confirmed endpoints remain parallel.

## Raw leg retention

The datasource does not let a trend classifier delete the opposite side of the
map. For every timeframe it emits the union of:

1. the configured number of most recent normalized legs;
2. the latest confirmed bullish leg;
3. the latest confirmed bearish leg;
4. the current developing leg, when one exists.

This guarantees recent support and resistance anchors even when one of them
would otherwise fall just outside the `--recent` window.

The separate `detected_structure.trend` field comes from confirmed breaks of
structure. It is context only; it does not choose or suppress swing legs.

## Active anchor candidate generation

The active map is not chosen by taking only the most recent target. It builds
an auditable candidate set independently for bullish and bearish structure.
Only confirmed anchors with valid directional geometry, no completed
source-timeframe close beyond the role's protected `S` boundary, no completed
continuation beyond `T`, and no
skipped confirmed directional extreme are eligible. A bullish pair is rejected when a higher confirmed high
exists between `S` and `T`; a bearish pair is rejected when a lower confirmed
low exists between them. When confirmed legs share direction and the same
protected `S`, only the farthest confirmed `T` remains actionable; nearer
endpoints are `consumed` and cannot count as confluence.

The cross-timeframe decision map applies the complementary rule: when weekly
internal legs share direction and the same `T`, it retains the latest protected
`S`. Older same-endpoint starts remain structurally auditable but are excluded
from active zones, signals, conflicts, and confluence. This prevents a sequence
of superseded higher lows or lower highs from manufacturing confluence.

Candidates can carry more than one structural role:

```text
recent_continuation  newest active confirmed tactical S→T pair
bos_origin           protected origin of a primary BOS leg
regime_origin        protected origin of a same-direction macro BOS run
structural_alternate another active, geometrically distinct confirmed pair
```

For the newest confirmed tactical `T`, eligible recent primary and macro
origins are also projected to that same target. This is how the datasource can
retain the swing that caused the move while updating its endpoint to the
latest confirmed extreme. An origin is not projected to a lower high in a
bullish leg or a higher low in a bearish leg when a more directional extreme
already occurred in between. It never moves `S` forward merely because a newer
minor pivot appeared. Primary origins older than the timeframe-specific
lookback are not extended; a macro origin remains eligible as the regime
reference.

Identical direction/S/T pairs are merged, preserving all contributing leg ids,
hierarchies, and roles. Every remaining pair receives a 0–100 structural score:

```text
confirmed active lifecycle 10
BOS causality             25
pivot prominence          15
displacement              15
directional efficiency    10
structural hierarchy      10
recency                   10
leg persistence            5
```

The score is a deterministic structural-quality heuristic, not a probability.
Zone freshness is deliberately excluded and reported separately as
`execution_quality_0_100`, so an old or breached test cannot change which
anchors define structure. The score does not answer which valid zone is closest
to current price. The selector ranks candidates on four separate surfaces:

- global structural quality;
- tactical scope, prioritizing the latest confirmed continuation;
- structural scope, prioritizing the protected BOS origin;
- macro scope, prioritizing the protected regime origin.

Price-distance decision relevance is ranked independently. The retained set
includes every scope primary, the global structural-quality primary, the
nearest correctly positioned support/resistance candidate, and close
alternates within the ambiguity margin, capped at six candidates per direction.

This deliberately exposes structurally plausible alternatives instead of
pretending discretionary anchor choice always has a single answer. Every
candidate includes its score breakdown and reason codes. BX, FVB, and volume
cannot create, delete, rank, or move an anchor; they belong to a later analysis
layer.

For weekly internal candidates, `anchor_method` identifies the two confidence
levels. Absence of the field means the strict wick-fractal detector;
`weekly-close-confirmed-wick-extremes` means the relaxed nested detector. Its
`validation.S` and `validation.T` records expose the close used to recognize
the turn separately from the wick timestamp and price used for Fib geometry.
Candidate deduplication retains strict, 2/2 trend, and 1/1 internal evidence
separately when the same wick pair qualifies under multiple methods.

## Lifecycle and active-map selection

Raw tactical and structural history is retained. Each leg's lifecycle is then
replayed from the bar where the leg became knowable, using completed
source-timeframe candles only:

```text
structural_status  active | invalidated
zone_status        pristine | tested | tested-multiple | deep-breached |
                   ib-reclaimed | smz-reclaimed | fully-reclaimed |
                   invalidated
anchor_status      confirmed | provisional-confirmation | developing
market_structure_status
                   active | close-invalidated
```

A completed source-timeframe close beyond `S` permanently invalidates the leg
even if its wick first crossed the level and price later returned. A completed
close beyond `.826` is recorded separately as zone failure, and a completed
close beyond `T` consumes the old endpoint. A later completed close restores
the zone progressively: beyond `.826` is `ib-reclaimed`, beyond `.786` is
`smz-reclaimed`, and beyond `.618` is `fully-reclaimed`. If another `.826`
breach follows, the current status returns to `deep-breached`. Touch count
records distinct entries into `.618–.826`, not the number of overlapping
candles.

`causal_reaction` starts on the bar after endpoint confirmation, never on the
confirmation bar itself. It records the first/latest post-confirmation touch,
deepest retracement ratio and named zone, completed exits back through `.618`
in the expected direction, subsequent continuation through `T`, and bars since
the latest exit. Its status is `unreacted`, `testing`, `defended`, `rejected`,
`ib-reclaimed`, `smz-reclaimed`, `fully-reclaimed`, `deep-zone-failed`, or
`failed`. This distinguishes a zone that actually preceded a bounce/rejection
from a Fib drawn after the reaction.

For each timeframe, `active_map` uses the retained scope, structural-quality,
and decision-relevance candidates in each direction, then deduplicates
identical direction/S/T anchors. Every selected source links back to its
structural rank, scope ranks, decision rank, class, roles, score, and reasons.
Developing or provisionally confirmed sources cannot displace confirmed
sources. After a confirmed endpoint breaks, its zones disappear immediately;
`extension_state` reports the direction without provisional prices until the
replacement endpoint confirms.

`structure_layers` retains tactical, structural, and macro diagnostics. The
actionable `analysis_hierarchy` separates weekly structure explicitly:

```text
weekly_structure_ancestry             one 3/3 macro, 2/2 trend, and 1/1-close
                                      internal controller per direction; null
                                      when unconfirmed
weekly_external.bullish/bearish      strict governing cycle
weekly_internal.bullish/bearish      strict internal primary, or null
weekly_internal.nested               active close-confirmed internal controller
weekly_internal.active               pruned trend+internal decision union
weekly_internal.suppressed           older same-T starts, diagnostic only
daily_tactical                       entry/rejection timing
monthly_context                      direction only by default
```

`weekly_structure_ancestry` is the normal structural output. `macro` preserves
the broad governing cycle, `trend` preserves the later primary weekly leg, and
`internal` exposes only the newest active close-confirmed controller. Older
nested higher lows/lower highs remain diagnostic after the controller advances;
the algorithm does not fall back to them when the newest controller is
close-invalidated. The legacy strict slots remain confidence context and never relabel
a relaxed source as strict. Weekly bullish and bearish structures remain
parallel until each one's own `S` fails.

`macro_context.weekly_external` always preserves the external trend anchor,
zones, lifecycle, and structural invalidation. It does not enter the immediate
map or confluence while an intact same-direction internal zone governs. It is
promoted when the current bar tests the external zone or no intact internal
zone remains.

A confirmed `.826` failure moves a bullish zone to
`failed-support-overhead` or a bearish zone to
`reclaimed-resistance-below`. These remain factual role transitions and are not
listed as active support or resistance while `deep-breached`. A completed
source-timeframe close back through `.826` restores the zone at the explicitly
lower-confidence `ib-reclaimed` stage; `.786` and `.618` then promote it to
`smz-reclaimed` and `fully-reclaimed`. A developing candle crossing any
boundary does not change the lifecycle.

Overlapping zones are clustered. `range` is the full transitive union for
auditability; `display_ranges` contains only the subrange with the maximum
simultaneous source overlap, preventing a chain of overlaps from becoming one
misleadingly wide rectangle. `zone_overlaps` additionally partitions the union
at every SMZ/IB/IS boundary and names the exact subzones contributing to each
segment; `decision_overlap` selects the segment nearest current price. Identical
S/T anchors across timeframes count once in the cross-timeframe map, retaining
the highest timeframe.

## Fibonacci geometry

For starting anchor `S`, ending anchor `T`, and retracement ratio `r`:

```text
P(r) = T + r × (S − T)
```

```text
bullish: S = confirmed swing low,  T = later swing high
bearish: S = confirmed swing high, T = later swing low

SMZ       = sorted(P(.618), P(.786))
IB or IS  = sorted(P(.786), P(.826))
OTE       = P(.826)
```

`SMZ` is the wider first retracement zone. `IB` labels the narrower/deeper core
of a bullish support leg; `IS` labels the narrower/deeper core of a bearish
resistance leg. SMZ and IB/IS are adjacent zones. OTE is the `.826` boundary
of IB/IS, not another range.

The emitted Fib labels follow the chart geometry:

```text
Fib 0 = T
Fib 1 = S
```

## Current observations and boundaries

For every leg the scanner reports current close relation and current high/low
overlap for SMZ and IB/IS.

The state is factual at the scan timestamp:

```text
inside-ib / inside-is
inside-smz
between-structural-boundaries
continuation-confirmed
structure-invalidated
```

Boundary interpretation:

```text
bullish deep-zone failure     completed close below P(.826)
bullish structure invalidated completed close below S
bullish continuation          completed close above T

bearish deep-zone failure     completed close above P(.826)
bearish structure invalidated completed close above S
bearish continuation          completed close below T
```

## Deterministic signal stages and risk references

The active map labels location and confirmation without turning every touch
into a trade:

```text
bullish SMZ entered   STRONG_SUPPORT_REACHED
bullish IB entered    IB_ENTRY_WATCH
daily bullish BOS     BUY_CONFIRMED
bullish .826 failed   SUPPORT_ZONE_FAILED
bullish S failed      BULL_STRUCTURE_INVALIDATED

bearish SMZ entered   STRONG_RESISTANCE_REACHED
bearish IS entered    IS_ENTRY_WATCH
daily bearish BOS     TRIM_OR_SHORT_CONFIRMED
bearish .826 failed   RESISTANCE_ZONE_FAILED
bearish S failed      BEAR_STRUCTURE_INVALIDATED
```

`BUY_CONFIRMED` requires a confirmed daily reaction low after the parent zone
touch and a completed daily close through the relevant lower high.
`TRIM_OR_SHORT_CONFIRMED` mirrors this with a reaction high and a break below
the relevant higher low. The event remains under `entry_confirmation` for
audit and position management, but the source signal uses the confirmed label
only while that break is the latest completed daily bar. Later snapshots label
it `historical-confirmation` and return to the current location/failure signal.
SMZ/IB/IS overlap from an open bar is marked provisional and still requires
confirmation.

Every actionable source keeps three different risk facts:

```text
tactical_stop          confirmed daily reaction low/high, available after BOS
zone_failure           parent P(.826) on completed parent-timeframe close
structural_invalidation parent S on completed parent-timeframe close
```

The algorithm does not substitute a fixed percentage stop for these structural
levels.

The datasource exposes `P(.826)`, `S`, and `T` as reference levels. It does not
convert them into a stop order or trading recommendation. Wicks show overlap;
close-based conclusions must use a completed candle from the leg's timeframe.

Live scans mark `source.last_bar_may_be_open=true`. Historical `--as-of` scans
mark it `false`. Consumers must not treat an open 4H/daily/weekly/monthly bar as
a confirmed close-through, invalidation, or continuation.

## Determinism and repainting boundary

Confirmed pivot and confirmed-leg anchors are prefix-stable: rerunning on the
same historical prefix returns the same confirmed events. Right-side pivot
confirmation intentionally delays publication and prevents hindsight anchors.

Developing endpoints can move because they are explicitly provisional. The
current source bar can also change until it closes. Both conditions are exposed
in the output rather than hidden.

## Default scanner contract

```text
fetch exact timeframe OHLCV
calculate Wilder ATR without future bars
confirm and ATR-filter strict wick pivots
confirm an isolated 2-left/2-right weekly trend pivot stream
confirm nested weekly turns from completed closes and take Fib S/T from wicks
normalize consecutive same-kind pivots
form every adjacent confirmed bullish/bearish leg
append one qualifying developing leg
retain recent legs plus latest confirmed leg in each direction
build BOS primary legs, macro composites, and developing structural extensions
replay completed-candle lifecycle and permanently exclude S-invalidated legs
generate recent/BOS/regime candidate pairs and extend valid origins to latest T
reject pairs that skip a confirmed higher high or lower low
remove every confirmed endpoint after continuation beyond T
consume nearer confirmed T values that share direction and protected S
decision-suppress older weekly internal S values that share direction and T
score confirmed structural causality, prominence, displacement, efficiency,
hierarchy, recency, and persistence; score execution quality separately
retain each scope primary plus close or structurally distinct alternates
separate confirmed active sources from state-only extensions and failed roles
classify post-confirmation causal touches, defenses, rejections, and reclaims
build 3/3 macro, 2/2 trend, and 1/1-close internal weekly ancestry plus daily timing
keep weekly external context separate until its promotion condition is met
cluster decision-active hierarchy sources and expose exact subzone overlaps
calculate Fib .618/.786/.826 and adjacent IB/IS and SMZ zones
emit location/confirmation signals and distinct tactical/.826/S risk levels
```

The default JSON has no position-size or personalized order recommendation.
Its signal labels are deterministic lifecycle facts, and its risk levels are
references rather than executable orders.
`--include-analysis` invokes a separate experimental BOS-based consumer. Its
output is not part of the datasource contract and must not alter these anchors
or Fibonacci levels.
