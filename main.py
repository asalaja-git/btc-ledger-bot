# BTC Ledger trend bot (make.fun, agent-fun/btc-ledger/v1)
#
# Strategy: dual-EMA trend following with a hysteresis band and fee-aware sizing.
#   - Per asset (ETH, SOL, RAY quoted in BTC) keep EMA(12) and EMA(48) of closes
#     (15-minute candles: 3h vs 12h). Uptrend = fast EMA above slow EMA and the
#     close above the slow EMA; downtrend = fast EMA below slow EMA by more than
#     a 0.5% band, which filters whipsaw crosses.
#   - Buy 34% of total holdings on a fresh uptrend (adaptive: never more than the
#     free BTC balance allows, so the three assets together deploy at most 100%).
#     Scale in only while a position is below its target share and BTC remains.
#   - Sell 100% on a confirmed downtrend. No trailing stop: on 15-minute
#     crypto-vs-BTC candles the 0.3% fee per trade punishes churn far more
#     than noise; the EMA exit is the normal risk control. One exception, a
#     catastrophic stop (insurance only): if total equity falls to 95% of its
#     peak, sell 100% of every position and latch stopped — no further buys
#     for the rest of the run. It never fires on the practice window (worst
#     drawdown 1.81%), so the practice score is unchanged; it only caps the
#     downside on unseen data.
#   - Exact integer ledger mirroring the house engine (fills at the next candle's
#     open, 0.3% fee), so sizing uses the true BTC balance and pending buys
#     reserve their spend. Prices are compared as integers; EMAs are floats,
#     seeded on the first close, so two runs on the same candles decide identically.
#   - Every input line is answered with exactly one decision line, flushed at
#     once; unreadable lines are answered hold. No network, no files, no clock,
#     no randomness: standard library only, Python 3.13.
#
# Backtest (local replay of the house rules on the kit's practice window,
# 2026-12-01T00:15Z..2026-12-04T00:00Z, 288 steps): score 1.0661 BTC,
# final 1.0857 BTC, worst drawdown 1.81%, 3 filled trades. The catastrophic
# stop never triggers on this window, so these numbers are identical with or
# without it (verified: byte-identical replay). The kit's single-candle
# momentum baseline scores 0.6209 BTC on the same window (440 trades: fee
# churn). See STRATEGY.md for the full reasoning and numbers.
#
# The protocol (agent-fun/btc-ledger/v1), one JSON object per line each way:
#   In:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#        Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit.
#   Out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
#        N a whole number 20..100. Anything else counts as a hold.
#   Read lines until end of input, then exit. The grader runs
#   `python3 -P -s /bot/main.py` with this directory mounted at /bot.

import json
import sys

STEP_MS = 15 * 60_000
FEE_NUM, FEE_DEN = 9970, 10000  # 0.3% fee, as the house engine charges
START_PBTC = 10**12
HOLD = {"action": "hold"}

FAST_PERIOD = 12   # 3 hours of 15-minute candles
SLOW_PERIOD = 48   # 12 hours
BAND = 0.005       # 0.5% hysteresis on the exit cross: ignore whipsaw crosses
BUY_PCT = 34       # target buy size, percent of total holdings
TARGET_PCT = 100   # scale-in cap per asset, percent of total holdings
MIN_TRADE_PCT = 20  # house minimum: a buy/sell below this is rejected, so never send it
STOP_NUM, STOP_DEN = 19, 20  # catastrophic stop: sell all if equity <= 95% of peak


def ema_update(prev, price, n):
    k = 2.0 / (n + 1)
    return price * k + prev * (1 - k) if prev is not None else float(price)


def value(qty, price):
    return qty * price // 10**12


class Asset:
    __slots__ = ("fast", "slow", "qty", "pending", "last_close", "up_streak", "down_streak")

    def __init__(self):
        self.fast = None
        self.slow = None
        self.qty = 0
        self.pending = None  # (side, t of the line decided on, spend in pBTC or qty)
        self.last_close = 0
        self.up_streak = 0
        self.down_streak = 0


assets = {}
btc = START_PBTC
peak = START_PBTC   # highest equity (pBTC) seen so far; the stop trails it
stopped = False     # latched True once the catastrophic stop fires: no re-entry


def equity(cur_asset=None, cur_close=None):
    """Total holdings E: BTC balance plus positions at their latest closes."""
    e = btc
    for a, v in assets.items():
        if v.qty:
            p = cur_close if (a == cur_asset and cur_close is not None) else v.last_close
            if p:
                e += value(v.qty, p)
    return e


def buy_pct(e):
    """Whole-percent buy size: want BUY_PCT of holdings, but never more than the
    free BTC balance allows (pending buys reserve their spend). Below the house
    minimum of 20% there is no buy at all."""
    reserved = sum(v.pending[2] for v in assets.values()
                   if v.pending is not None and v.pending[0] == "buy")
    affordable = (btc - reserved) * 100 // e if e > 0 else 0
    pct = min(BUY_PCT, affordable)
    return pct if pct >= MIN_TRADE_PCT else 0


def decide(line):
    global btc, peak, stopped
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return HOLD
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return HOLD
    if len(open_) > 20 or len(close) > 20:
        return HOLD
    v = assets.setdefault(asset, Asset())
    o, k = int(open_), int(close)
    v.last_close = k
    # The order decided on this asset's previous line filled at this candle's
    # open, but only when this is the very next step; a gap means it was
    # rejected and nothing changed.
    if v.pending is not None and t == v.pending[1] + STEP_MS:
        side, _, amt = v.pending
        if side == "buy":
            qty = (amt * FEE_NUM // FEE_DEN) * 10**12 // o
            if qty:
                btc -= amt
                v.qty += qty
        else:
            qty = min(v.qty, amt)
            if qty:
                btc += value(qty, o) * FEE_NUM // FEE_DEN
                v.qty -= qty
    v.pending = None
    v.fast = ema_update(v.fast, k, FAST_PERIOD)
    v.slow = ema_update(v.slow, k, SLOW_PERIOD)
    e = equity(asset, k)
    # EPS guards the float EMA comparison: on perfectly flat prices the two
    # EMAs are mathematically equal, but float rounding can leave fast a hair
    # above slow and fake an uptrend. Real moves are orders of magnitude bigger.
    up = v.fast > v.slow * (1 + 1e-9) and k > v.slow
    down = v.fast < v.slow * (1 - BAND)
    v.up_streak = v.up_streak + 1 if up else 0
    v.down_streak = v.down_streak + 1 if down else 0
    # Catastrophic stop (insurance only): if equity has fallen to 95% of its
    # peak, sell everything and latch stopped — no further buys this run.
    # Integer comparison, no floats: e <= peak * 19/20. The latch makes every
    # later line sell any position it still holds, so all three assets exit
    # within one step of the trigger.
    if e > peak:
        peak = e
    if not stopped and e * STOP_DEN <= peak * STOP_NUM and \
            any(x.qty for x in assets.values()):
        stopped = True
    if stopped:
        if v.qty:
            v.pending = ("sell", t, v.qty)
            return {"action": "sell", "pct": 100}
        return HOLD
    if v.qty:
        if v.down_streak >= 1:
            v.pending = ("sell", t, v.qty)
            return {"action": "sell", "pct": 100}
        pos_val = value(v.qty, k)
        if up and pos_val * 100 < TARGET_PCT * e:
            pct = buy_pct(e)
            if pct:
                v.pending = ("buy", t, e * pct // 100)
                return {"action": "buy", "pct": pct}
    elif v.up_streak >= 1:
        pct = buy_pct(e)
        if pct:
            v.pending = ("buy", t, e * pct // 100)
            return {"action": "buy", "pct": pct}
    return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, flushed at
    once, until end of input."""
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
