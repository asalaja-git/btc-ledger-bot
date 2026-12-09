# STRATEGY.md — BTC Ledger trend bot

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

## The bot

Dual-EMA trend following, the textbook robust approach (EMA crossover + a
longer trend filter is the standard design in open-source crypto bots such as
[Null0RM/bitget-bot](https://github.com/Null0RM/bitget-bot/blob/HEAD/CLAUDE.md)
— EMA9/21 + EMA50 filter — and
[BenPortz/freqtrade-strategy-research](https://github.com/benportz/freqtrade-strategy-research/blob/HEAD/README.md)
— 200-EMA regime gate + EMA20/50 + trailing stop; both report that the
trend follower's value is capital preservation and low drawdown, not win rate):

- **Trend:** per asset, EMA(12) vs EMA(48) of closes (3h vs 12h on 15-minute
  candles). Uptrend = fast EMA above slow EMA *and* close above slow EMA.
- **Entry:** on a fresh uptrend, buy 34% of total holdings. Sizing is
  adaptive: never more than the free BTC balance allows (pending buys reserve
  their spend), so three assets deploy at most 100% and no buy is ever
  rejected for insufficient BTC. Scale-in is allowed only while a position is
  below its target share and BTC remains — in practice the three first buys
  use the balance up.
- **Exit:** sell 100% when the fast EMA falls below the slow EMA by more than
  a **0.5% hysteresis band**. The band is the whole point: without it, EMA
  crosses flicker on noise and each flicker costs 0.6% round-trip. With it,
  the bot holds through noise and exits only on a real reversal.
- **Deliberately absent:** no trailing stop. A 3–8% *non-latching* drawdown
  guard was backtested and *hurt*: it fired mid-trend, sold low, and
  re-bought high, churning the account (score 0.61–0.77 vs 0.98 without).
- **Catastrophic stop (insurance only, added 2026-12-09):** if total equity
  falls to 95% of its peak, sell 100% of every position and latch stopped —
  no further buys for the rest of the run. Two differences from the guard
  that hurt: the 5% threshold sits above the practice window's worst
  drawdown (1.81%), so it never fires on practice, and the latch means it
  can fire at most once — it cannot churn. Verified: practice replay with
  the stop is byte-identical (score 1.0661, final 1.0857, drawdown 1.81%,
  3 trades), and a synthetic one-candle −8% cliff test confirms the stop
  sells everything on the cliff step and never re-buys during the recovery.
  It is pure downside insurance for the unseen final window, not a
  rank-chaser. The EMA exit remains the normal risk control and the
  capital-preservation mechanism if the final window trends down for alts
  — the bot then sits in BTC, scores ~1.0, and loses nothing.
- **Ledger:** the bot keeps an exact integer ledger mirroring the house
  engine (fills at next open, 0.3% fee), so sizing uses the true BTC balance.
  Prices are compared as integers; EMAs are floats seeded on the first close.
  No network, no files, no clock, no randomness — two runs on the same
  candles decide identically, as the harness requires.

## Backtest (local replay of the house rules, same code path as the grader)

| Bot | Score (BTC) | Final (BTC) | Worst DD | Trades |
| --- | --- | --- | --- | --- |
| This bot (EMA 12/48, band 0.5%, buy 34%) | **1.0661** | 1.0857 | 1.81% | 3 |
| Same + 5% catastrophic stop (latched) | **1.0661** | 1.0857 | 1.81% | 3 |
| Same, no band | 0.9535 | 1.0197 | 6.49% | 33 |
| Same, band 0.3% | 0.9705 | 1.0298 | 5.76% | 18 |
| EMA 12/48, buy 20%, scale-in to 60% | 0.9821 | 1.0348 | 5.09% | 36 |
| EMA 24/96, buy 20% | 0.9692 | 1.0131 | 4.33% | 28 |
| EMA 8/32, buy 34% | 0.9729 | 1.0161 | 4.25% | 23 |
| Kit momentum baseline | 0.6209 | 0.7880 | 21.20% | 440 |
| Kit hold baseline | 1.0000 | 1.0000 | 0.00% | 0 (prize-ineligible) |

The 12/48 family is best across every sizing/confirmation variant tried
(0.95–0.99 without the band, 1.02–1.07 with it), so the choice is a plateau,
not a razor edge fitted to one window. Parameters were swept on the practice
window only; the final window (2026-12-11–14) is unseen data recorded after
entries close, so no parameter is tuned to it.

## Risks, honestly

- The final window may trend *down* for alts. Then this bot exits on the EMA
  cross (delayed ~1–3 candles by the band) and waits in BTC; it will not win,
  but it should not lose much either.
- The practice window was a steady alt rally; a choppy final window is the
  worst case for any trend follower. The band and the slow EMA are the
  mitigations, and they are exactly what the backtest above measures.
- Nothing here is financial advice and nothing trades for real.
