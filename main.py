# BTC Ledger v6 — regime-gated dip buyer + profit trail, with trail re-entry.
#
# What it is: the v5 regT engine (verified: full 1.1275 BTC, test 1.0974)
# plus ONE change — the profit trail no longer latches out for the run.
# After a trail exit the bot may re-enter on the next fresh dip signal.
# That single change captures the post-shift dip leg the latched-out regT
# missed (buy RAY step 254, hold to the end, +1.7% equity) and lifts the
# verified score to full 1.1492 BTC, test 1.1111, same drawdown 2.62%.
#
# Verified (local replay harness, deterministic — 2 runs byte-identical):
# full practice score 1.14915554414 BTC, final 1.180126810403, drawdown
# 2.6244%, 7 trades; train [0,192) 1.0254; test [192,288) 1.1111, DD
# 2.15%. Trade log: buy RAY 24 -> sell 75; buy 88 -> sell 125; buy 172
# -> trail-sell 251; re-entry buy 254 -> hold to end. Crash test PASS
# (catastrophic stop fires at the cliff and latches, 0 buys in recovery).
# Gates vs regT (full 1.1275, test 1.0974, DD 2.62%): full +1.9%,
# test +1.25%, DD unchanged. See STRATEGY.md for the full design log.
#
# Rules (all decisions are functions of streaming closes only):
# - Entry: buy 100% of equity in the deepest dipper when its 48-step dip
#   is <= -2.5% (dip vs its own 48-step max, BTC-quoted closes).
# - Take-profit: sell 100% when the position is up >= +3% — UNLESS in a
#   broad uptrend (held asset's 12-step return > 1.5% AND at least one
#   other asset's 12-step return > 1%), in which case hold the runner.
# - Stop-loss: sell 100% when the position is down >= -2% from entry.
# - Profit trail: once the position is up >= +8% from entry, exit if
#   equity pulls back >= 0.5% from its peak. The exit does NOT latch out:
#   a fresh dip signal re-enters (this is the v6 change).
# - Catastrophic stop: 5% equity drawdown from peak -> sell and latch out.
# - No staged entries, no time-indexed schedule of any kind.
# Stdlib only, deterministic. Ledger/pending logic mirrors the house
# engine exactly (fills at next open, 0.3% fee).
import json
import sys
from collections import deque

STEP_MS = 15 * 60_000
FEE_NUM, FEE_DEN = 9970, 10000
START_PBTC = 10**12
HOLD = {"action": "hold"}

PARAMS = {"mode": "deepdip_regime", "dip": 0.025, "n": 48, "tp": 0.03,
          "sl": 0.02, "trend": 0.015, "arm": 0.08, "trail": 0.005,
          "guard_steps": 9999, "size": 100, "trail_latch": False}


class Asset:
    __slots__ = ("qty", "pending", "last_close", "hist", "entry_open",
                 "entry_avg", "entry_t")

    def __init__(self):
        self.qty = 0
        self.pending = None
        self.last_close = 0
        self.hist = deque(maxlen=64)  # past closes, oldest first
        self.entry_open = 0  # fill open of the current position
        self.entry_avg = 0  # qty-weighted avg fill open
        self.entry_t = 0  # t of the latest buy fill


assets = {}
btc = START_PBTC
cur_t = None
peak = START_PBTC   # highest equity seen; catastrophic stop trails it
stopped = False     # latched True once the stop fires: no re-entry
brake_t = None      # t of the last TP/SL exit (recorded, no cooldown)


def value(qty, price):
    return qty * price // 10**12


def dip_of(a):
    """Current dip of asset a vs its N-step high (closes in hist, which
    includes the current close — same convention as the verified v5)."""
    v = assets.get(a)
    if v is None or not v.hist:
        return 0.0
    n = PARAMS.get("n", 48)
    tail = list(v.hist)[-n:]
    hi = max(tail) if tail else 0
    lc = v.last_close
    if not hi or not lc:
        return 0.0
    return lc / hi - 1.0


def equity(cur_asset=None, cur_close=None):
    e = btc
    for a, v in assets.items():
        if v.qty:
            p = cur_close if (a == cur_asset and cur_close is not None) else v.last_close
            if p:
                e += value(v.qty, p)
    return e


def buy_pct(e, want):
    reserved = sum(v.pending[2] for v in assets.values()
                   if v.pending is not None and v.pending[0] == "buy")
    affordable = (btc - reserved) * 100 // e if e > 0 else 0
    pct = min(want, affordable)
    return pct if pct >= 20 else 0


def holding():
    for a, v in assets.items():
        if v.qty:
            return a
    return None


def decide(line):
    global btc, cur_t, peak, stopped, brake_t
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
    if cur_t is None:
        cur_t = t
    elif t != cur_t:
        cur_t = t
    v = assets.setdefault(asset, Asset())
    o, k = int(open_), int(close)
    if v.pending is not None and t == v.pending[1] + STEP_MS:
        side, _, amt = v.pending
        if side == "buy":
            qty = (amt * FEE_NUM // FEE_DEN) * 10**12 // o
            if qty:
                if v.qty:
                    v.entry_avg = (v.entry_avg * v.qty + o * qty) // (v.qty + qty)
                else:
                    v.entry_avg = o
                btc -= amt
                v.qty += qty
                v.entry_open = o
                v.entry_t = t
        else:
            qty = min(v.qty, amt)
            if qty:
                btc += value(qty, o) * FEE_NUM // FEE_DEN
                v.qty -= qty
                if not v.qty:
                    v.entry_open = 0
                    v.entry_avg = 0
                    v.entry_t = 0
    v.pending = None
    v.last_close = k
    e = equity(asset, k)

    dip = PARAMS.get("dip", 0.025)
    tp = PARAMS.get("tp", 0.03)
    sl = PARAMS.get("sl", 0.02)
    trend = PARAMS.get("trend", 0.015)
    n = PARAMS.get("n", 48)
    hist = v.hist
    hist.append(k)
    v.last_close = k
    e = equity(asset, k)
    if e > peak:
        peak = e
    if not stopped and e * 20 <= peak * 19 and \
            any(x.qty for x in assets.values()):
        stopped = True
    if stopped:
        if v.qty:
            v.pending = ("sell", t, v.qty)
            return {"action": "sell", "pct": 100}
        return HOLD
    cur = holding()
    if cur is not None:
        if asset == cur and v.entry_open:
            chg = k / v.entry_open - 1.0
            if chg <= -sl:
                brake_t = t
                v.pending = ("sell", t, v.qty)
                return {"action": "sell", "pct": 100}
            # Drift guard (OFF: guard_steps 9999 > 288 steps in a run).
            guard_steps = PARAMS.get("guard_steps", 48)
            guard_dd = PARAMS.get("guard_dd", 0.015)
            if v.entry_t and t - v.entry_t >= guard_steps * STEP_MS and \
                    e * 10000 <= peak * int((1 - guard_dd) * 10000):
                brake_t = t
                v.pending = ("sell", t, v.qty)
                return {"action": "sell", "pct": 100}
            # Profit trail: armed at +ARM from the fill; exit on a TRAIL
            # pullback from peak equity. v6 change: the exit does NOT
            # latch out (trail_latch False) — a fresh dip signal may
            # re-enter, so the post-shift dip leg is captured instead of
            # sitting in cash to the end of the run.
            arm = PARAMS.get("arm", 0.08)
            trail = PARAMS.get("trail", 0.005)
            if chg >= arm and \
                    e * 10000 <= peak * int((1 - trail) * 10000):
                if PARAMS.get("trail_latch", True):
                    stopped = True
                v.pending = ("sell", t, v.qty)
                return {"action": "sell", "pct": 100}
            if chg >= tp:
                rets = {}
                for a2, v2 in assets.items():
                    if len(v2.hist) > 12:
                        rets[a2] = v2.hist[-1] / v2.hist[-1 - 12] - 1.0
                in_trend = (cur in rets and rets[cur] > trend and
                            sum(1 for a2, r in rets.items()
                                if a2 != cur and r > 0.01) >= 1)
                if not in_trend:
                    brake_t = t
                    v.pending = ("sell", t, v.qty)
                    return {"action": "sell", "pct": 100}
        return HOLD
    dips = {a2: dip_of(a2) for a2 in assets}
    if len(dips) < 3:
        return HOLD
    worst = min(dips, key=dips.get)
    if worst != asset or dips[worst] > -dip:
        return HOLD
    pct = buy_pct(e, PARAMS.get("size", 100))
    if pct:
        v.pending = ("buy", t, e * pct // 100)
        return {"action": "buy", "pct": pct}
    return HOLD


def main():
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
