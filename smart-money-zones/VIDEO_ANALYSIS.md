# Smart Money Zones lecture analysis

Analyzed on 2026-08-05 from the authenticated Teachable lessons:

- `Fibonacci Retracement` — 3:52
- `Smart Money Zones / Institutional Buy Zones` — 8:49
- `Trading Examples` — 3:39

The source videos were reviewed from the authenticated course. Video files and
extracted frames are intentionally not included in this repository.

## Executive summary

The method is a market-structure pullback strategy. It first identifies the active trend and a break of structure (BOS), draws a Fibonacci retracement across the latest completed directional leg, and waits for price to retrace into one of two adjacent deep-Fibonacci zones:

- Smart Money Zone: 0.618–0.786, the wider zone
- Institutional buying/selling zone: 0.786–0.826, the narrower/deeper zone
- Optimal Trade Entry: the 0.826 boundary, not a third zone

The opposite swing extreme is the initial target. The videos describe two stop models: a wider structural stop beyond the starting swing, or a tighter candle-close stop beyond the 0.826 edge of the institutional zone. BX buy/sell pressure is used as a discretionary confirmation and for managing the second half of a position.

## Market-structure rules

1. Work from the daily or weekly chart.
2. Mark recent highs and lows that have not been taken out.
3. Higher highs plus higher lows indicate an uptrend.
4. Lower highs plus lower lows indicate a downtrend.
5. Breaking a meaningful prior low/support is bearish BOS.
6. Breaking a meaningful prior high/resistance is bullish BOS.
7. A downtrend remains active until price makes a higher high. The bullish rule is mirrored: an uptrend remains active until price makes a lower low.

The instructor normally uses the most recent swing. He sometimes chooses a slightly older swing when he considers it more institutionally significant. This exception is discretionary and is not numerically defined.

## Fibonacci template

Enabled levels:

- 0
- 0.618
- 0.786
- 0.826
- 1

Presentation settings:

- Trend line off
- Extend left off
- Extend right off
- Background off
- White level lines
- Text positioned right and middle

Instructor labels:

- BOS / Stop Loss
- 0.826: Optimal Trade Entry
- 0.786: Golden Pocket
- 0.618: Golden Pocket
- Target

### Important 0/1 discrepancy

At 02:43–03:17 of the first video, the narration says that `0` is BOS and `1` is Target. The displayed bearish Fibonacci is geometrically the opposite: TradingView places `1` at the starting swing/BOS and `0` at the ending swing/target when the tool is drawn from swing high to swing low. The plotted 0.618, 0.786, and 0.826 prices also follow that geometry.

For implementation, use the price geometry and swing roles rather than relying on those two spoken labels.

Let:

- `S` = starting swing and stop/invalidation level
- `T` = ending swing and target level
- `r` = Fibonacci level

Then the retracement price is:

```text
P(r) = T + r × (S − T)
```

This produces the correct mirrored behavior:

- Bearish leg: `S = swingHigh`, `T = swingLow`
- Bullish leg: `S = swingLow`, `T = swingHigh`

## Zones

```text
smartMoneyZone    = prices between P(0.618) and P(0.786)
institutionalZone = prices between P(0.786) and P(0.826)
optimalTradeEntry = P(0.826)
```

The rectangles are adjacent, not nested. The course terminology assigns the
wider `.618–.786` rectangle to Smart Money and the narrower/deeper
`.786–.826` rectangle to Institutional Selling or Institutional Buying.
`frames/03-buy-zones.png` mirrors the same geometry below price for the bullish
case. The combined `.618–.826` entry area is not itself a third zone.

For a bearish setup these are institutional selling zones. For a bullish setup they become institutional buying zones.

The instructor says the conventional golden pocket is 0.5–0.618, but deliberately widens it to 0.618–0.786. His explanation is that widely known stops beyond 0.618 are often swept before the intended move. He explicitly presents this as his belief, not a proven statistical result.

## Trade workflow

### Bearish

1. Confirm bearish BOS or an intact downtrend.
2. Select the most recent meaningful swing high `S` and swing low `T`.
3. Draw the Fib from high to low.
4. Wait for price to retrace upward.
5. Treat 0.618–0.786 as the wider Smart Money resistance zone.
6. Treat 0.786–0.826 as the narrower Institutional Selling zone, with 0.826 as the Optimal Trade
   Entry boundary.
7. Invalidate above the starting swing/high.
8. Target the equal low or a lower low near `T`.

### Bullish

1. Confirm bullish BOS or an intact uptrend.
2. Select the most recent meaningful swing low `S` and swing high `T`.
3. Draw the Fib from low to high.
4. Wait for price to retrace downward.
5. Treat 0.618–0.786 as the wider Smart Money support zone.
6. Treat 0.786–0.826 as the narrower Institutional Buying zone, with 0.826 as the Optimal Trade
   Entry boundary.
7. Invalidate below the starting swing/low.
8. Target the equal high or a higher high near `T`.

No retracement into the zone means no trade; the instructor explicitly accepts missed moves.

## Risk models added by `Trading Examples`

### Structural stop

- Enter during the smart-money retracement.
- Place the stop beyond the starting swing/BOS level `S`.
- Target the equal high/low at `T`.
- The bearish Tesla example displays approximately 3.7:1 reward-to-risk.

### Tight candle-close stop

- Only enter inside the 0.786–0.826 institutional buying/selling zone.
- For a short, exit when the selected-timeframe candle closes above the outer 0.826 boundary.
- For a long, exit when the selected-timeframe candle closes below the outer 0.826 boundary.
- Keep the target at the prior equal high/low.
- The examples display roughly 10:1, 11:1, and 14:1 reward-to-risk.

The instructor explicitly says the tight version will have a lower win rate than the structural-stop version. The illustrated reward-to-risk values are chart examples, not independently validated performance statistics.

## Position management

For the bearish example:

- Take half the profit at an equal low.
- Hold the other half until BX begins showing bottoming/opposite pressure, described as higher lows on the BX histogram.

The bullish process is implied to be mirrored.

The third video shows one tight-stop short losing about 2% when structure changes, versus two cited winning examples near 25%. Position-sizing and account-risk rules are deferred to another paid course and are therefore not specified here.

## BX usage in the lecture

The lecture calls the lower histogram `BX Trender` and uses it qualitatively:

- Red bars: bearish selling pressure/accumulation
- Green bars: bullish buying pressure/accumulation
- A long positive sequence while price is flat can veto a short even when price reaches an institutional selling zone.
- The Tesla breakout example cites twelve consecutive weekly bars of bullish accumulation before resistance broke.

The lecture does not disclose the BX formula or indicator settings. The chart behavior is weekly and the speaker calls it `BX Trender`; this is not enough evidence to claim it is identical to the previously reconstructed `THT Multi Timeframe BX` monthly configuration.

## Tesla examples shown

- A bearish BOS follows a break under prior support around $240.
- Price later retraces into the sell/smart-money region and sells off toward the prior low.
- A later bearish leg offers two plausible starting highs. The instructor prefers the older ~$280 high over the more recent ~$267 high because he judges it institutionally stronger, while acknowledging both choices worked.
- One move never retraces into the zone; it is explicitly treated as a valid no-trade.
- In the final example, the sell zone is touched but the short is rejected because weekly BX shows sustained bullish accumulation while price holds flat. Price then breaks the prior high, creating bullish BOS.
- The bullish example draws from swing low to swing high. Tesla falls roughly 30% into the buy/smart-money region, then rises about 26% over 45 days.
- The speaker clarifies that 0.826 represents roughly 80% of the isolated swing distance, not an 80% investment return.
- The trading examples use daily candles and apply the tight invalidation rule on candle close rather than an intrabar wick.

## What is objective versus discretionary

Objective enough to encode:

- Swing direction and BOS once swing points are formally defined
- Fibonacci calculations
- Zone boundaries
- Stop and target placement relative to the selected swing pair
- Tight stop at a candle close beyond the 0.826 institutional boundary
- No-trade when price never enters the entry zone

Not fully specified by these videos:

- Exact swing/pivot detection rule
- How to rank a stronger institutional swing against a more recent one
- Required candle-close versus intrabar BOS confirmation
- Exact entry trigger or order type inside a zone
- Stop buffer beyond the swing
- Whether candle-close invalidation must always use the setup chart timeframe
- Position-sizing and maximum account risk
- BX formula, threshold, timeframe, and exact veto rule
- Fundamental veto criteria

Those gaps must be parameterized or validated separately before this can become a deterministic backtest.

## Key visual evidence retained outside this repository

- `frames/01-fib-settings-crop.png` — exact enabled Fib levels and style
- `frames/01-fib-chart-crop.png` — bearish Fib labels and target geometry
- `frames/02-zones-labels-crop.png` — institutional selling and smart-money rectangles
- `frames/02-bx-crop.png` — bullish BX accumulation preceding the breakout
- `frames/03-buy-zones.png` — mirrored bullish institutional and smart-money zones
- `frames/03-wide-stop-rr.png` — structural-stop reward-to-risk example
- `frames/03-tight-stop-10r.png` — tight candle-close stop example
- `frames/03-long-14r.png` — mirrored bullish tight-stop example

These filenames document the evidence used during analysis; the referenced
course images are not redistributed here.
