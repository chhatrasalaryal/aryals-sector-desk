"""Setup scorecard: replay every setup over the past sessions with the same rules as today's scan,
trade each signal with one fixed plan, and count what happened. Results are in R (1R = the money risked).

Trade plan used for every setup:
  * buy when price crosses the setup's buy level: next session only for Strong Start, 5 sessions for the
    other daily setups, 10 for weekly. Skip it if it opens more than 3% above the level, or breaks the stop first
  * stop at the setup's stop; if stop and buy level trade on the same day, count it as stopped (worst case); the
    best case, where only certain stops count, is worked out too
  * sell 1/3 at 3R (stop then moves to cost), 1/3 at 5R, the rest on a close below the 10 EMA
  * out after 40 sessions whatever happens; 0.3% of the position taken off for costs
Known limits: only stocks still listed today are tested, sector and grade are not, and Strong Start's
9:20 volume check needs intraday data. So real results should be somewhat different, usually a little worse.
"""
import os
from multiprocessing import Pool

import numpy as np
import pandas as pd

import setups as S

MIN_TURNOVER = 1e7
WARMUP = 252
COST = 0.003
MAX_HOLD = 40
WAIT = {"Strong Start": 1, "Cup & Handle": 10, "3 Weeks Tight": 10}


def simulate(o, h, l, c, e10, i, entry, stop, wait, strict=True):
    """One trade from a signal on bar i. Returns None (never filled) or
    (R, exit bar, stopped, still open, fill bar, risk as a share of the price)."""
    n = len(c)
    j = None
    # Daily prices do not show whether the buy-day low came before or after the buy. strict=True assumes after (stopped).
    # strict=False assumes before, unless it is certain: bought at the open, or closed below the stop.
    for t in range(i + 1, min(i + wait, n - 1) + 1):
        if h[t] >= entry:
            if o[t] > entry * 1.03:
                return None
            j = t
            break
        if l[t] <= stop:
            return None
    if j is None:
        return None
    fill = max(o[j], entry)
    risk = fill - stop
    if risk < 0.005 * fill:
        return None
    left, got, cur = 1.0, 0.0, stop
    t3, t5 = fill + 3 * risk, fill + 5 * risk
    b3 = b5 = False
    cost = COST * fill / risk
    for t in range(j, n):
        if l[t] <= cur and (t > j or strict or o[j] >= entry or c[j] <= cur):
            px = min(o[t], cur) if t > j else cur
            return got + left * (px - fill) / risk - cost, t, not b3, False, j, risk / fill
        if not b3 and h[t] >= t3:
            got += 3 / 3
            left -= 1 / 3
            b3 = True
        if b3 and not b5 and h[t] >= t5:
            got += 5 / 3
            left -= 1 / 3
            b5 = True
        if b3:
            cur = fill
            if c[t] < e10[t]:
                return got + left * (c[t] - fill) / risk - cost, t, False, False, j, risk / fill
        if t - j >= MAX_HOLD:
            return got + left * (c[t] - fill) / risk - cost, t, False, False, j, risk / fill
    return got + left * (c[-1] - fill) / risk - cost, n - 1, False, True, j, risk / fill


def one_stock(job):
    s, first, o, h, l, c, v, rs, top, adr, ok, week_end = job
    n = len(c)
    e10, e20, e50, e200 = (S.ema(c, k) for k in (10, 20, 50, 200))
    pc = np.roll(c, 1)
    pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr = S.sma(tr, 14) / c * 100
    hi52 = pd.Series(h).rolling(252, min_periods=1).max().to_numpy()
    lo52 = pd.Series(l).rolling(252, min_periods=1).min().to_numpy()
    up = np.r_[False, c[1:] > c[:-1]]
    uv, dv = (pd.Series(np.where(m, v, 0.0)).rolling(50, min_periods=1).sum().to_numpy() for m in (up, ~up))
    ud = uv / np.maximum(dv, 1)
    we = np.flatnonzero(week_end)
    starts = np.r_[0, we[:-1] + 1] if len(we) else we
    wh = np.array([h[a:b + 1].max() for a, b in zip(starts, we)])
    wl = np.array([l[a:b + 1].min() for a, b in zip(starts, we)])
    wc = c[we] if len(we) else c[:0]
    wpos = {int(b): k for k, b in enumerate(we)}
    busy, out = {}, []
    for i in range(max(60, WARMUP - first), n - 1):
        if not ok[i]:
            continue
        m = i + 1
        ind = {"e10": e10[:m], "e20": e20[:m], "e50": e50[:m], "e200": e200[:m], "atr": atr[i], "adr": adr[i],
               "ud": ud[i], "hi52": hi52[i], "lo52": lo52[i], "rs": rs[i], "top_mover": bool(top[i])}
        hits = [fn(o[:m], h[:m], l[:m], c[:m], v[:m], ind) for fn in S.DAILY]
        if i in wpos:
            k = wpos[i] + 1
            hits += [fn(o[:m], h[:m], l[:m], c[:m], v[:m], ind) for fn in S.WEEKLY]
            hits.append(S.three_weeks_tight(wh[:k], wl[:k], wc[:k], ind))
        for x in hits:
            if not x or busy.get(x["setup"], -1) >= i or x["stop"] >= x["entry"]:
                continue
            res = simulate(o, h, l, c, e10, i, x["entry"], x["stop"], WAIT.get(x["setup"], 5))
            if res:
                R, end, stopped, still, j, rk = res
                busy[x["setup"]] = end
                kind = simulate(o, h, l, c, e10, i, x["entry"], x["stop"], WAIT.get(x["setup"], 5), strict=False)[0]
                out.append((x["setup"], first + i, R, end - j, stopped, still, first + j, first + end, rk, kind))
    return out


def stats(t, weeks):
    """Averages, with a margin of error (95%, one-sided) that treats trades from the same week as one bunch."""
    n = len(t)
    if not n:
        return {"n": 0}
    R, wk = t.R.to_numpy(), weeks[t.i.to_numpy()]

    def margin(x):
        return 1.645 * float(np.sqrt((pd.Series(x - x.mean()).groupby(wk).sum() ** 2).sum()) / n)
    E = t.edge.to_numpy()
    gain, loss = R[R > 0].sum(), -R[R < 0].sum()
    return {"n": n, "win": round((R > 0).mean() * 100), "avg": round(R.mean(), 2), "avg_m": round(margin(R), 2),
            "edge": round(E.mean(), 2), "edge_m": round(margin(E), 2), "pf": round(gain / loss, 2) if loss > 0 else None,
            "best": round(t.R2.mean(), 2), "best_m": round(margin(t.R2.to_numpy()), 2),
            "stopped": round(t.stopped.mean() * 100), "hold": int(t.hold.median())}


def verdict(x):
    """Losing = clearly lost even in the best case. Works = made money AND clearly beat simply holding the average stock on the same days."""
    if x["n"] < 30:
        return "Too few"
    if x["avg"] > 0 and x["edge"] - x["edge_m"] > 0:
        return "Works"
    if x["best"] + x["best_m"] < 0:      # loses even when every doubtful buy day goes its way
        return "Losing"
    return "Unproven"


def build(prices):
    C = prices["Close"].dropna(how="all")
    idx = C.index
    H, L, V, O = (prices[k].reindex(idx) for k in ("High", "Low", "Volume", "Open"))
    N = len(idx)
    if N < WARMUP + 40:
        return None
    ok = ((C * V).rolling(20, min_periods=10).median() >= MIN_TURNOVER) & (C >= 10) & C.notna()
    M = C.where(ok)
    q = [(C.shift(63 * i) / C.shift(63 * (i + 1)) - 1).fillna(0) for i in range(4)]
    rs = ((0.4 * q[0] + 0.2 * (q[1] + q[2] + q[3])).where(ok).rank(axis=1, pct=True) * 98 + 1).round()
    top = ((C / C.shift(21) - 1).where(ok).rank(axis=1, pct=True) >= 0.8) | \
          ((C / C.shift(63) - 1).where(ok).rank(axis=1, pct=True) >= 0.8)
    adr = (H / L - 1).rolling(20, min_periods=5).mean() * 100
    ma20 = C.rolling(20, min_periods=20).mean()
    p20 = ((M > ma20).sum(axis=1) / (M.notna() & ma20.notna()).sum(axis=1).replace(0, np.nan) * 100).to_numpy()
    wk = idx.to_period("W-FRI")
    week_end = np.r_[wk[1:] != wk[:-1], False]
    weeks = np.array([w.ordinal for w in wk])

    jobs = []
    for s in C.columns:
        c = C[s].to_numpy(float)
        good = ~np.isnan(c)
        if good.sum() < 60 or not ok[s].iloc[WARMUP:].any():
            continue
        f = int(np.argmax(good))
        d = pd.DataFrame({"o": O[s], "h": H[s], "l": L[s], "c": C[s]}).iloc[f:].ffill().bfill()
        jobs.append((s, f, *(d[k].to_numpy(float) for k in "ohlc"), np.nan_to_num(V[s].to_numpy(float)[f:]),
                     rs[s].fillna(0).to_numpy()[f:], top[s].to_numpy()[f:], adr[s].fillna(0).to_numpy()[f:],
                     ok[s].to_numpy()[f:], week_end[f:]))
    with Pool(os.cpu_count() or 2) as pool:
        rows = [t for r in pool.imap_unordered(one_stock, jobs, chunksize=8) for t in r]
    if not rows:
        return None
    t = pd.DataFrame(rows, columns=["setup", "i", "R", "hold", "stopped", "open", "j", "end", "rk", "R2"])
    # what the average stock did over the same days, in the same R units: the edge is what is left
    mk = (1 + M.pct_change(fill_method=None).clip(-0.2, 0.2).mean(axis=1).fillna(0)).cumprod().to_numpy()
    t["edge"] = t.R - (mk[t.end] / mk[t.j - 1] - 1) / t.rk
    strong = p20[t.i.to_numpy()] >= 50
    out = []
    for name, g in t.groupby("setup"):
        x = stats(g, weeks)
        x.update(setup=name, verdict=verdict(x), open=int(g.open.sum()),
                 good=stats(g[strong[g.index]], weeks), weak=stats(g[~strong[g.index]], weeks),
                 recent=stats(g[g.i >= N - 63], weeks))
        out.append(x)
    out.sort(key=lambda x: (x["n"] < 30, -x["avg"]))
    return {"from": idx[WARMUP].strftime("%Y-%m-%d"), "to": idx[-1].strftime("%Y-%m-%d"), "sessions": N - WARMUP,
            "now": "good" if p20[-1] >= 50 else "weak", "setups": out}
