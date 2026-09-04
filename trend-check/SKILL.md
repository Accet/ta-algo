---
name: trend-check
description: Analyze one stock or index with confirmed Fibonacci market structure, weekly macro/trend/internal ancestry, daily internal/tactical anchors and triggers, support/resistance zones, targets, and symmetric long/short plans. Use for Fib-only trend, entry, add, trim, exit, and invalidation analysis; do not mix in FVB, BX, volume, or 4H evidence.
---

# Trend Check

Analyze confirmed Fibonacci structure while separating a risk-defined entry at
a favorable Fib location from a later reversal-confirmation entry. Never turn
an unfinished anchor into an actionable zone.

## Collect the datasource

Read [references/input-contract.md](references/input-contract.md). Unless the
user supplies a current normalized dataset, run:

```bash
python3 ~/.codex/skills/trend-check/scripts/collect_trend_data.py NASDAQ:SYMBOL > /tmp/trend-check.json
```

Match the chart adjustment (`splits` by default or `dividends`). Use 1D and 1W
for actionable structure. Use 1M direction only as secular context. Exclude 4H,
FVB, BX, and volume.

## Analyze in this order

Read [references/trend-regimes.md](references/trend-regimes.md) and
[references/decision-framework.md](references/decision-framework.md), then:

1. Read `fib_active_map.analysis_hierarchy.weekly_structure_ancestry` first.
   For each direction, `macro` is the broad cycle, `trend` is the later primary
   weekly leg, and `internal` is the newest confirmed close-based controller.
   Verify `role_confirmation` is 2-left/2-right for every populated trend;
   macro remains strict and internal remains 1-left/1-right close-confirmed.
   A null role means no confirmed anchor; never fill it from diagnostic history.
   Use legacy `weekly_external` and strict/nested slots only as confidence
   context. Then read both directions from
   `analysis_hierarchy.daily_tactical`. Present these as a separate **1D
   internal/tactical structure** layer; never omit that layer merely because
   the requested matrix or discussion is centered on weekly structure.
2. Use only confirmed sources from `fib_active_map.sources` for actionable
   zones and confluence. Same-direction weekly internal legs sharing `T` retain
   only the latest protected `S`; older starts appear under
   `suppressed_sources` for debug only. A broken `T` is removed immediately. If
   its replacement endpoint is unconfirmed, report `extension_state` without
   inventing a numeric anchor or zone. Never revive consumed or invalidated
   candidates from diagnostic arrays.
3. For every relevant weekly and daily source state exact `S`, `T`, SMZ
   `.618–.786`, deeper IB/IS `.786–.826`, `.826` zone failure, and `S`
   structural invalidation. Do this for both daily directions; explicitly state
   when one direction has no confirmed daily source.
4. Read support and resistance in parallel. The external weekly bull can remain
   valid while an internal weekly bear supplies the next rejection zone; mirror
   this for a bearish cycle and an internal bullish relief move.
5. Apply the datasource signal stages exactly as market facts:
   `STRONG_SUPPORT_REACHED`, `IB_ENTRY_WATCH`, `BUY_CONFIRMED`,
   `SUPPORT_ZONE_FAILED`, `BULL_STRUCTURE_INVALIDATED`, and their bearish
   mirrors. In the default location-first style, a confirmed active SMZ/IB
   touch can be a risk-defined early entry even though the reversal remains
   unconfirmed. Treat a reversal-confirmation entry as actionable now only when
   `entry_confirmation.is_current_trigger` is true; a
   `historical-confirmation` is context, not a fresh confirmation entry.
6. Build both long and short paths, ordered through every intervening opposing
   zone. Use Fib `0=T` only after nearer structure has resolved.
7. If a position is supplied, distinguish initial entry, add, partial trim,
   tactical exit, zone failure, and structural invalidation.

## Guardrails

- Use the wider SMZ `.618–.786`; IB/IS is the narrower, deeper `.786–.826`
  zone. OTE is the `.826` boundary.
- Weekly macro uses the strict default three-left/three-right wick fractal.
  Weekly trend uses an isolated two-left/two-right wick fractal and reports it
  under `role_confirmation`; it cannot rerank macro. Nested weekly internal
  turns use one completed weekly close on each side. For nested structures,
  the closes validate the turn while the lowest low/highest high across the
  candidate and confirmation weeks supplies the Fib `S/T`. Never substitute
  the validation close for the wick anchor.
- Keep confidence explicit. A nested source remains nested when the strict slot
  is null; never promote it to strict in prose. Report its validation close and
  wick Fib price when that distinction affects the call.
- For a nested internal source, the first completed weekly close below a
  bullish `S.validation_close` or above a bearish one close-invalidates the
  internal role immediately. Do not wait for another pivot. Keep the wick `S`
  as a separate Fib-origin boundary; it cannot keep the internal zone
  actionable after the validation-close break.
- Keep weekly-internal and daily-tactical lifecycles independent. The same
  wick `S/T` pair may be close-invalidated as a weekly internal controller yet
  remain active under daily lifecycle rules. In that case report it only in
  the 1D internal/tactical layer, do not describe it as surviving weekly
  support/resistance, and do not count the daily record as weekly confluence.
- Treat `weekly_structure_ancestry` as the normal hierarchy and
  `weekly_internal.active` as its decision-pruned trend+internal union. Do not
  list unassigned nested candidates or `weekly_internal.suppressed` in normal
  analysis, revive either manually, or count them as confluence. If the newest
  internal controller is close-invalidated or superseded, leave the role null
  instead of falling back to an older higher low/lower high.
- Always preserve the weekly external anchor as macro trend context, including
  its `S` invalidation. Show its full zone in the Immediate map only when
  `decision_usage.decision_eligible=true`; otherwise mention it as a distant
  contingency only when materially relevant.
- An ancestry role is structurally active, not proof that its old zone still
  acts as support/resistance. Place only correctly positioned zones in the
  Immediate map. Label `deep-breached` zones as failed role transitions, never
  as fresh confluence. After a completed reclaim, preserve the datasource's
  confidence ladder exactly: `.826`=`ib-reclaimed`, `.786`=`smz-reclaimed`,
  `.618`=`fully-reclaimed`. Do not describe a partial reclaim as pristine.
- Report `extension_state` only when a current unconfirmed replacement endpoint
  exists. An old broken endpoint without a replacement is not a market state.
- A farther confirmed `T` from the same protected `S` consumes the nearer leg.
  Consumed legs are diagnostic only and cannot count as confluence.
- A completed close beyond `.826` fails the zone but does not invalidate the
  structure. A completed source-timeframe close beyond `S` invalidates it.
- Treat an open-bar zone overlap as a provisional alert.
- Unless the user requests confirmation-first execution, use location-first
  framing. A high-quality confirmed SMZ/IB test can be an entry or add location
  before a break of structure, provided its parent structure is active, the
  stop rule is explicit, and enough reward remains before opposing structure.
- A zone entry is not a confirmed reversal. Label it `ZONE_LONG` or
  `ZONE_SHORT`, state that it is anticipatory, and retain the exact missing
  reversal trigger.
- A long is confirmed only after a confirmed daily reaction low and a completed
  break above the relevant lower high. A trim/short is confirmed only after a
  confirmed daily reaction high and a completed break below the relevant
  higher low.
- Keep risk references separate: confirmed 1D reaction low/high as a tactical
  stop, selected leg `S` as leg invalidation, parent `.826` as thesis-zone
  failure, and parent `S` as structural invalidation. For a location entry,
  offer the applicable tight and swing choices instead of silently choosing
  one.
- The default swing failure rule is two consecutive completed daily closes
  beyond the selected weekly `.826`. Apply a volatility buffer only when an
  ATR or beta-based rule is actually supplied or computable; never invent it.
  A close-based thesis exit is not a guaranteed broker stop fill.
- In location-first style, arrival at a fresh/deeper SMZ or IB/IS is itself a
  new setup event and can justify an add when position and risk facts are
  supplied. A breakout/retest is a secondary continuation add, not the default,
  and is valid only when adequate reward remains before resistance/support.
- Do not describe a zone as guaranteed to hold. State whether the call is an
  anticipatory location entry or a confirmed reversal entry.
- If position facts are missing, keep all actions prospective.

## Required output

Lead with the current conclusion, then return:

1. **Snapshot** — price, timestamp, adjustment, and open bars.
2. **Structure** — 1M context, then two visibly separate subsections:
   **1W macro/trend/internal** with one populated line per direction from
   `weekly_structure_ancestry`, including 3/3 macro, 2/2 trend, and 1/1-close
   internal confirmation; and **1D internal/tactical** with bullish and bearish
   `daily_tactical` lines. Every populated daily line must show exact `S/T`,
   SMZ, IB/IS, signal/lifecycle state, `.826`, and `S` invalidation; write
   `none confirmed` for a null direction. Add any state-only extension after
   those layers. Do not enumerate unassigned or suppressed anchors outside
   debug mode.
3. **Immediate map** — ordered resistance above and support below, with layer,
   anchors, SMZ, IB/IS, signal stage, and the exact `decision_overlap` segment;
   do not substitute the full connected-union range.
4. **Long plan** — execution style, SMZ/IB location entry, separate reversal-
   confirmation entry, add locations, ordered targets/trim zones, tactical
   stop, leg invalidation, `.826` thesis failure, and parent `S` invalidation.
5. **Short plan** — the exact mirror using bearish resistance and lower support
   targets.
6. **Position plan** — one action only when direction, average entry, and risk
   timeframe were supplied; otherwise say `position not supplied`.
7. **Alerts** — concise completed-close or zone-entry conditions.
8. **Recommended action** — one of `WAIT`, `WATCH_BOUNCE`, `ZONE_LONG`,
   `CONDITIONAL_LONG`, `WATCH_REJECTION`, `ZONE_SHORT`, or
   `CONDITIONAL_SHORT`. `ZONE_*` means anticipatory location entry;
   `CONDITIONAL_*` means reversal confirmed. For a supplied position use the
   matching `HOLD`, `ADD`, `REDUCE`, or `EXIT` long/short label.

For debug mode, append a compact **Suppressed anchors** section after the normal
decision output. It must not alter the recommendation.

Keep raw facts, interpretation, and recommendation visibly separate.
