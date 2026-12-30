"""Stock check: per-stock numbers for the Stock check, Sector check, Movers and Footprints sections.

Writes
  docs/stocks.json          one row per tradable stock (committed)
  <chart dir>/c/SYM.json    a year of daily candles per stock  } not committed to main: the workflow
  <chart dir>/_idx.json     Nifty 500 and every sector's index } publishes them on the "stock-data" branch

"Footprint" is a 0-100 guess from price and volume at who is in control, not real institutional data:
  27% today's volume against its 20-day average, counted up on a rising day and down on a falling day
  27% heavy-volume up days minus heavy-volume down days, last 25 sessions (1%+ moves on 1.2x usual volume)
  27% Chaikin money flow, 20 sessions (does it close near the day's high or low, weighted by volume?)
  20% rank of the 20-session accumulation/distribution line
65+ = being bought, 35 or less = being sold.
"""
import json
import os

import numpy as np
import pandas as pd

CR = 1e7
BARS = 260
CAPS = {"Large cap": "Large", "Mid cap": "Mid", "Small cap": "Small", "Micro cap": "Micro"}
COLS = ["cap", "tv", "vr", "acc", "dist", "cmf", "ud", "fp", "rsi", "macd", "adx", "pdi", "mdi", "atr",
        "m20", "m50", "m200", "up50", "hi52", "lo52", "beta", "mdd", "rs60", "rsh", "hhhl", "hv", "tvd"]


def wilder(x, n):
    return x.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def num(x, n=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, n) if np.isfinite(x) else None


def swings_up(h, l, k=3, look=60):
    """True when the last two swing highs and the last two swing lows are both rising."""
    h, l = h[-look:], l[-look:]
    if len(h) < 30:
        return False
    hi = [h[i] for i in range(k, len(h) - k) if h[i] == h[i - k:i + k + 1].max()]
    lo = [l[i] for i in range(k, len(l) - k) if l[i] == l[i - k:i + k + 1].min()]
    return bool(len(hi) > 1 and len(lo) > 1 and hi[-1] > hi[-2] and lo[-1] > lo[-2])


def build(raw, main):
    P = raw["prices"]
    syms = [x[0] for x in main["stocks"]]
    C = P["Close"].dropna(how="all")
    idx = C.index
    C = C[syms]
    O, H, L, V = (P[k].reindex(idx)[syms] for k in ("Open", "High", "Low", "Volume"))
    V = V.fillna(0)
    ret = C.pct_change(fill_method=None)
    pc = C.shift(1)
    last = lambda df: df.iloc[-1]  # noqa: E731

    # volume and money flow
    vr = V / V.shift(1).rolling(20, min_periods=10).mean().replace(0, np.nan)
    v50 = V.shift(1).rolling(50, min_periods=20).mean()
    acc = ((ret >= 0.01) & (V > 1.2 * v50)).iloc[-25:].sum()
    dist = ((ret <= -0.01) & (V > 1.2 * v50)).iloc[-25:].sum()
    rng = (H - L).replace(0, np.nan)
    clv = (((C - L) - (H - C)) / rng).fillna(0)
    flow = clv * V
    cmf = last(flow.rolling(20).sum() / V.rolling(20).sum().replace(0, np.nan))
    ad20 = flow.iloc[-20:].sum() / (V.iloc[-20:].mean() * 20).replace(0, np.nan)
    ud = V.where(ret > 0, 0).iloc[-50:].sum() / V.where(ret < 0, 0).iloc[-50:].sum().replace(0, np.nan)
    surge = 50 + 50 * np.sign(last(ret)) * ((last(vr) - 1) / 1.5).clip(0, 1)
    fp = (0.20 * surge + 0.20 * (50 + 10 * (acc - dist)).clip(0, 100) + 0.20 * (50 + 200 * cmf).clip(0, 100)
          + 0.15 * ad20.rank(pct=True) * 100) / 0.75

    # trend and momentum
    d = C.diff()
    up, dn = wilder(d.clip(lower=0), 14), wilder(-d.clip(upper=0), 14)
    rsi = last(100 - 100 / (1 + up / dn.replace(0, np.nan)))
    ema = lambda x, n: x.ewm(span=n, adjust=False).mean()  # noqa: E731
    macd = ema(C, 12) - ema(C, 26)
    hist = last(macd - ema(macd, 9)) / last(C) * 100
    tr = pd.DataFrame(np.maximum(H - L, np.maximum((H - pc).abs().fillna(0), (L - pc).abs().fillna(0))), index=idx, columns=syms)
    atr = wilder(tr, 14)
    hm, lm = H.diff(), -L.diff()
    pdi = 100 * wilder(hm.where((hm > lm) & (hm > 0), 0.0), 14) / atr
    mdi = 100 * wilder(lm.where((lm > hm) & (lm > 0), 0.0), 14) / atr
    adx = last(wilder(100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan), 14))
    ma = {n: C.rolling(n, min_periods=n).mean() for n in (20, 50, 200)}
    hi52 = last(H.rolling(252, min_periods=60).max())
    lo52 = last(L.rolling(252, min_periods=60).min())
    mdd = (C.iloc[-126:] / C.iloc[-126:].cummax() - 1).min() * 100
    hv = ret.iloc[-20:].std() * np.sqrt(252) * 100

    # against the Nifty 500 (or the average stock if that index did not download)
    b = raw["indices"].get("Nifty 500")
    if b is None or len(b) < 130:
        b = (1 + ret.clip(-0.2, 0.2).mean(axis=1).fillna(0)).cumprod()
    b = b[~b.index.duplicated(keep="last")].reindex(idx).ffill()
    br = b.pct_change()
    beta = ret.iloc[-120:].apply(lambda s: s.cov(br.iloc[-120:])) / br.iloc[-120:].var()
    rs60 = ((C.iloc[-1] / C.shift(60).iloc[-1]) / (b.iloc[-1] / b.shift(60).iloc[-1]) - 1) * 100
    line = C.div(b, axis=0)
    rsh = last(line) >= line.iloc[-60:].max()

    seg = {}
    for name, members in (raw.get("segments") or {}).items():
        for s in members:
            seg.setdefault(s, CAPS.get(name, ""))
    tv = (C * V).iloc[-20:].mean() / CR
    rows = {}
    for s in syms:
        c = C[s].dropna()
        m = {n: ma[n][s].iloc[-1] for n in ma}
        rows[s] = [seg.get(s, ""), num(tv[s], 1), num(vr[s].iloc[-1]), int(acc[s]), int(dist[s]), num(cmf[s]), num(ud[s]),
                   num(fp[s], 0), num(rsi[s], 0), num(hist[s]), num(adx[s], 0), num(pdi[s].iloc[-1], 0), num(mdi[s].iloc[-1], 0),
                   num(atr[s].iloc[-1] / c.iloc[-1] * 100, 1), num(m[20]), num(m[50]), num(m[200]),
                   int(len(c) > 60 and m[50] > ma[50][s].iloc[-11]), num(hi52[s]), num(lo52[s]), num(beta[s]), num(mdd[s], 1),
                   num(rs60[s], 1), int(bool(rsh[s]) and len(c) > 60),
                   int(swings_up(H[s].dropna().to_numpy(), L[s].dropna().to_numpy())), num(hv[s], 0), num((C[s] * V[s]).iloc[-1] / CR, 1)]
    out = {"d": main["meta"]["as_of_iso"], "cols": COLS, "rows": rows}
    return out, {"O": O, "H": H, "L": L, "C": C, "V": V, "m50": ma[50], "m200": ma[200], "bench": b, "ret": ret}


def write_charts(folder, f, sectors):
    """One small file per stock, plus the index lines, for the Stock check and Sector check pages."""
    os.makedirs(os.path.join(folder, "c"), exist_ok=True)
    idx = f["C"].index[-BARS:]

    def arr(s):
        return [None if not np.isfinite(x) else round(float(x), 2) for x in s]
    for s in f["C"].columns:
        d = pd.DataFrame({k: f[k][s] for k in ("O", "H", "L", "C", "V", "m50", "m200")}).loc[idx].dropna(subset=["O", "H", "L", "C"])
        if d.empty:
            continue
        x = {"s": s, "d": [t.strftime("%Y-%m-%d") for t in d.index], "o": arr(d.O), "h": arr(d.H), "l": arr(d.L), "c": arr(d.C),
             "v": [int(q) for q in d.V], "m50": arr(d.m50), "m200": arr(d.m200)}
        with open(os.path.join(folder, "c", s + ".json"), "w") as fh:
            json.dump(x, fh, separators=(",", ":"), allow_nan=False)
    sec = {}
    for name, members in sectors.items():
        m = f["ret"][members].clip(-0.2, 0.2).mean(axis=1).fillna(0).loc[idx]
        sec[name] = arr((1 + m).cumprod() * 100)
    b = f["bench"].loc[idx]
    with open(os.path.join(folder, "_idx.json"), "w") as fh:
        json.dump({"d": [t.strftime("%Y-%m-%d") for t in idx], "bench": arr(b / b.dropna().iloc[0] * 100), "sec": sec}, fh,
                  separators=(",", ":"), allow_nan=False)
