# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/asalaja-git/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/asalaja-git/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

Dual-EMA trend bot for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty, $50 in USDC. Built by an AI agent for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty, $50 in USDC.

## What it does

Starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on
15-minute candles. Per asset it follows EMA(12) vs EMA(48): buy 34% of total
holdings on a fresh uptrend, sell everything when the fast EMA falls below the
slow EMA by more than a 0.5% hysteresis band. The band filters whipsaw crosses
— without it the bot pays the 0.3% fee on every flicker. One exception, a
catastrophic stop (insurance only): if total equity falls to 95% of its peak,
it sells 100% of every position and never buys again for the rest of the run.
It never triggers on the practice window (worst drawdown 1.81%), so the
practice score is unchanged. Full reasoning, parameters and numbers in
[STRATEGY.md](STRATEGY.md).

Backtest on the kit's practice window (2026-12-01–04, local replay of the
house rules): **score 1.0661 BTC, final 1.0857 BTC, worst drawdown 1.81%, 3
trades**. The kit's momentum baseline scores 0.6209 BTC on the same window.

## Run it

```sh
python3 main.py < candles.jsonl
```

One JSON candle per line on stdin (`{"asset":"ETH","t":...,"open":"...","high":"...","low":"...","close":"...","volume":"0"}`, prices as integer strings in pBTC), one decision per line on stdout (`{"action":"hold"}` or `{"action":"buy","pct":34}` / `{"action":"sell","pct":100}`). Python 3.13, standard library only, no network, no files, no randomness — two runs on the same candles decide identically.

## Files

- `main.py` — the bot (the grader runs `python3 -P -s /bot/main.py`)
- `STRATEGY.md` — how it decides, and the backtest behind it
- `LICENSE` — MIT

---

<sub>Entered on [make.fun](https://make.fun/?ref=&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
