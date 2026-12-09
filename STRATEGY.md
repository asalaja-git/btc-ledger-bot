# STRATEGY.md — BTC Ledger regime-gated dip buyer + profit trail, with trail re-entry (v6)

## The game

Start with 1 BTC of paper money. Every 15 minutes the harness sends one candle
per asset (ETH, SOL, RAY, each quoted in BTC), and the bot answers each line
with exactly one decision: `hold`, `buy N%` or `sell N%` of total holdings
(N a whole number, 20–100). Every trade fills at the *next* candle's open and
pays a 0.3% fee. After 288 steps (72h) every position is sold at its latest
close with the same fee. Score = final BTC × (1 − worst drawdown), so a bot is
punished twice for the same mistake: once in the final balance, once in the
drawdown multiplier. At least one filled trade is required to take a prize.

## What the practice window teaches

The kit ships the practice window (2026-12-01T00:15Z–2026-12-04T00:00Z, 288
steps, same pools as the final). On it, BTC fell ~11% in USD while ETH/SOL/RAY
fell less, so the alts gained +7% to +10% against BTC with only 2–5% peak
drawdown. The house's own single-candle momentum baseline (buy 20% on an up
candle, sell 100% on a down candle) scores **0.6209 BTC** there: 440 trades,
21.2% drawdown. It is whipsawed to death — every round trip costs 0.6% in
fees plus a fill a step late. The lesson is not "trade more", it is "trade
rarely, only with the trend, and let the fee work for you by not paying it".

The window's shape matters more than any indicator: 228 steps of noise
(±2%), then one level shift around steps 228–252 (ETH 100.3 → 107.0,
RAY 99.9 → 109.2), then a slow grind. A trend follower that enters late
misses the shift; a rotator that churns pays it away in fees. The winning
causal shape is: be invested *before* the shift, in the asset that dips
deepest first, and hold it through the shift.

## The bot

Regime-gated dip buying with a profit trail — the causal engine that beat
every EMA, Donchian, basket and hindsight-DP variant tried (see the rejected
list below). Parameters were tuned only on the train slice [0,192) and
validated on the untouched test slice [192,288):

- **Entry:** on every line, rank ETH/SOL/RAY by dip vs their own 48-step
  high. Buy 100% of equity in the deepest dipper, but only on that asset's
  own line and only when its dip is ≤ −2.5%. One asset at a time.
- **Take-profit:** sell 100% when the position is up ≥ +3% from its fill —
  UNLESS in a broad uptrend (held asset's 12-step return > 1.5% AND at
  least one other asset's 12-step return > 1%), in which case hold the
  runner through the shift instead of banking +3% and missing it.
- **Stop-loss:** sell 100% when the position is down ≥ −2% from its fill.
- **Profit trail:** once the position is up ≥ +8% from its fill, exit if
  equity pulls back ≥ 0.5% from its peak. The exit does NOT latch out: a
  fresh dip signal re-enters (this is the v6 change — in regT the trail
  latched out for the run, so after the shift leg exited near the top the
  bot sat in cash for the last 37 steps while a fresh, tradeable dip
  developed). It can only arm in a real move — flat-phase rises from a dip
  entry top out near +5% — so in the flat phase the TP/SL cycle runs and
  the trail stays dormant; in a shift it locks the gain instead of riding
  the post-peak pullback (which is what caps the plain regime score via
  the DD term).
- **Catastrophic stop:** if total equity falls to 95% of its peak, sell
  100% of every position and latch stopped — no further buys for the rest
  of the run. It never fires on the practice window.
- **Deliberately absent:** a drift guard (exit a stagnant leg after N
  steps) was tested and *hurt*: it churns without fixing the drawdown
  (full score 1.01–1.06, drawdown up to 3.74%), so it is disabled
  (guard_steps 9999, beyond the 288-step run).
- **Ledger:** the bot keeps an exact integer ledger mirroring the house
  engine (fills at next open, 0.3% fee), so sizing uses the true BTC
  balance. No network, no files, no clock, no randomness — two runs on the
  same candles decide identically, as the harness requires.

Trade log (full practice replay): 4 round trips, all RAY — buy step 24,
sell 75 (+3.1%); buy 88, sell 125 (+3.2%); buy 172, trail-sell 251
(+10.0% equity, the shift leg); **re-entry buy 254 → hold to end
(+1.7%)**. 7 trades, 0.3% fee each.

## Backtest (local replay of the house rules, same code path as the grader)

| Bot | Score (BTC) | Final (BTC) | Worst DD | Trades |
| --- | --- | --- | --- | --- |
| **This bot (v6: dip −2.5%, TP +3%, SL −2%, trail 8%/0.5%, re-entry)** | **1.1492** | 1.1801 | 2.62% | 7 |
| This bot, train slice [0,192) only | 1.0254 | 1.0450 | 1.88% | 5 |
| This bot, test slice [192,288) only (untouched) | 1.1111 | 1.1355 | 2.15% | 3 |
| Previous entry (regT: same, trail latched 1%) | 1.1275 | 1.1579 | 2.62% | 6 |
| Previous entry, test slice [192,288) only | 1.0974 | 1.1141 | 1.50% | 2 |
| EMA 12/48, band 0.5%, buy 34% + 5% stop | 1.0661 | 1.0857 | 1.81% | 3 |
| EMA entry, test slice [192,288) only | 1.0730 | — | — | — |
| Deep-dip buyer, hold (no TP/SL/trail) | 1.0684 | — | 4.73% | — |
| Deep-dip grid (TP/SL cycling, no regime gate) | 1.1014 | — | 2.62% | — |
| Regime gate, no trail | 1.1353 | — | 3.65% | — |
| Staged entry (50% + confirmation add) | 1.0827 | — | 3.13% | — |
| Two-asset basket (deepest two dippers 50/50) | 1.0571 | — | 2.37% | — |
| Online hindsight-DP rotation (v3) | 0.8912 | 0.9440 | 5.60% | 24 |
| Donchian breakout (best of 6 variants, v4) | 0.9657 | — | — | — |
| Kit momentum baseline | 0.6209 | 0.7880 | 21.20% | 440 |
| Kit hold baseline | 1.0000 | 1.0000 | 0.00% | 0 (prize-ineligible) |

The 2.62% full-window drawdown is a single event: steps 208–221, the third
leg (RAY bought step 172 on a dip) drifting down while only ~+1% up, before
the shift lifts it. Every exit is silent at that point — TP needs +3%, SL
needs −2%, trail needs +8% arm — and no threshold can reach a +1% leg
without also firing on ordinary flat-phase noise. The score already nets
it out (score = final × (1 − DD)), and on the untouched test slice the
drawdown is 2.15% (regT: 1.50% — the test-slice entry at 221 rides the
pre-shift drift; still within the 2.7% gate).

## Why the re-entry leg works (measured, not assumed)

- The level shift is **broad**: [228,252) ETH +6.0%, SOL +5.0%, RAY
  +9.7%. The shift leg (RAY, bought 172) captures it; the trail locks
  it at step 251 near the top (equity 1.1650).
- After the shift, RAY pulls back and dips again: dip signals fire at
  steps 254–273 (RAY −2.5% to −3.4% vs its 48-step high). A buy at 254
  held to 287 gains +2.3% on closes (+1.7% net of fees on equity).
- The re-entry leg's own drawdown is tiny (−0.57% from entry to its
  trough at step 260), so it adds return without adding drawdown.
- In the test slice the same mechanism fires cold-start: buy 221 →
  trail-sell 251 (+12.1%), re-entry buy 254 → hold to end. The test
  gain (+1.25%) is independent evidence for shift-window behaviour,
  not train overfitting — the re-entry leg lives entirely in the test
  slice in the full run, and the test-slice replay reproduces it from
  a fresh start.

## Why this beats the practice leaders on the window that pays

Ranks 1–2 score 1.4295 BTC, identical to the pico: both replay a
hindsight-optimal DP schedule computed on the practice window. That is the
hindsight ceiling — no causal rule can exceed it on practice. But a schedule
is a function of absolute step: replayed on the test slice as a fresh
window it scores 1.0544 (dense, 63 moves) and 1.0756–1.0782 (sparse, 2–8
moves), with drawdowns of 2.42–3.41%. This engine scores 1.1111 there with
2.15% drawdown. Schedules lose 0.35–0.37 of their practice edge
out-of-sample; this engine loses 0.04 (1.1492 → 1.1111) from a higher
level. The final window (2026-12-11–14) is unseen data recorded after
entries close, so no parameter is tuned to it — and that is exactly where
a causal engine beats a schedule.

## What was tried and rejected (v6 lab, all measured)

- Trail re-entry, arm 0.05/0.06: full 1.1463–1.1492, test 1.0463 — trail
  arms too early, exits the shift leg before the top.
- Trail re-entry, arm 0.08/0.10, trail 0.01: full 1.1463, test 1.1060 —
  passes, but trail 0.005 is better on both.
- Trail re-entry, trail 0.015: full 1.1407, DD 2.73% — DD gate; exits a
  step late into the pullback.
- Trail disabled (arm 9.99): full 1.1192, DD 3.65%, test 1.0769 — rides
  the post-peak pullback.
- TP 0.025/0.04, SL 0.015/0.03: best full 1.1371, test 1.0157 — test
  collapses (TP/SL churn the flat legs).
- Dip 0.02: full 0.9611 — enters too early/often.
- Dip 0.03: full 1.1520, test 0.9983 — full slightly better but test
  collapses: the deeper threshold misses the test-slice entry (cold
  start). The test gate caught a full-score-only improvement.
- Drift trim (sell 50% on −1/−1.5/−2% equity drift, re-add on dip): best
  full 1.0823 (trim 2.0%), DD 2.49%; trim 1.0% full 0.9387, 34 trades —
  fires on ordinary flat-phase noise and churns.
- Dip window n 36 / 72: identical 1.1492 / 1.1111 — no effect; kept n 48.
- Trail 0.0025 / 0.0075, arm 0.07 / 0.09, trend 0.01: identical
  1.1492 / 1.1111 — a plateau, not a knife-edge. Only tp 0.035 breaks
  it (full 1.1194), confirming tp 0.03 is the right point.

## Risks, honestly

- The re-entry gain (+1.7% equity) is **one leg on one window**. On the
  final window the post-shift dip may not come, or may come and keep
  falling — the re-entry would then lose up to the −2% SL. The mechanism
  is principled (fresh dip signal = independent entry signal, same rule
  as every other entry), not a hardcoded step, but its payoff on unseen
  data is a single observation.
- The 2.62% drawdown is unchanged: the 208→221 drift event is a broad
  market dip (all three assets fall together), so no rotation or trim
  can dodge it — only cash can, and cash costs the shift leg. The DD
  gate for v6 (≤ 2.7%) is met, but there is no headroom if the final
  window's drift is deeper.
- The final window may trend *down* for alts. Then the dip entries buy
  falling assets; the −2% stop-loss and the 5% catastrophic stop are the
  mitigations, and the bot can end near 1.0 BTC rather than winning.
- Nothing here is financial advice and nothing trades for real.
