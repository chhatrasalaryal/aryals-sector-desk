"""Sheetal's swing setups as scan rules (daily bars).

Each detector takes one stock's arrays (oldest -> newest) plus a few precomputed
indicators and returns None or a dict with entry / stop / notes.
These are scan approximations of the playbook, not order logic: always check
the chart before acting.
"""
import numpy as np


def ema(x, n):
    a = 2.0 / (n + 1)
    out = np.empty_like(x)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def sma(x, n):
    if len(x) < n:
        return np.full_like(x, np.nan)
    c = np.cumsum(np.insert(x, 0, 0.0))
    out = np.full_like(x, np.nan)
    out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def atr_pct(h, l, c, n=14):
    pc = np.roll(c, 1)
    pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    return float(np.mean(tr[-n:]) / c[-1] * 100)


def zigzag_contractions(h, l, pct=0.03):
    """Swing-high -> next swing-low drops (as fractions) on a pct zigzag."""
    drops = []
    trend, ext_hi, ext_lo = 0, h[0], l[0]
    for i in range(1, len(h)):
        if trend >= 0:
            if h[i] > ext_hi:
                ext_hi, ext_lo = h[i], l[i]
            elif l[i] < ext_hi * (1 - pct):
                trend, ext_lo = -1, l[i]
        if trend < 0:
            if l[i] < ext_lo:
                ext_lo = l[i]
            elif h[i] > ext_lo * (1 + pct):
                drops.append((ext_hi - ext_lo) / ext_hi)
                trend, ext_hi, ext_lo = 1, h[i], l[i]
    if trend < 0:
        drops.append((ext_hi - ext_lo) / ext_hi)
    return drops


def uptrend(c, ind):
    """Stage 2 and strong: price > 50 EMA > 200 EMA, 50 EMA rising, RS >= 70."""
    e50, e200 = ind["e50"], ind["e200"]
    return (len(c) > 60 and c[-1] > e50[-1] > e200[-1] and e50[-1] > e50[-21]
            and ind["rs"] >= 70)


# ---------------------------------------------------------------- Daily Flag
def daily_flag(o, h, l, c, v, ind):
    n = len(c)
    if n < 60:
        return None
    e10, e20, e50 = ind["e10"], ind["e20"], ind["e50"]
    if not (e10[-1] > e20[-1] > e50[-1] and c[-1] > e20[-1]):
        return None
    if ind["atr"] <= 3 or c[-1] * np.mean(v[-30:]) < 1e8:  # ATR > 3%, Rs 10 Cr turnover
        return None
    if c[-1] < 1.5 * ind["lo52"] or not ind["top_mover"]:
        return None
    # burst: 20-40% in 3-5 days, ending 2-25 bars ago
    for b in range(n - 3, max(n - 27, 6), -1):
        for k in (3, 4, 5):
            lo = np.min(l[b - k:b + 1])
            g = c[b] / c[b - k] - 1
            if 0.20 <= g <= 0.60:
                hi_idx = b + int(np.argmax(h[b:]))
                hi = h[hi_idx]
                pause = n - 1 - hi_idx
                if not 2 <= pause <= 25:
                    continue
                low_after = np.min(l[hi_idx:])
                pull = (hi - low_after) / hi
                if pull > 0.15 or (hi - low_after) > 0.5 * (hi - lo):
                    continue
                if abs(c[-1] / e10[-1] - 1) > 0.04:
                    continue
                rng3 = (np.max(h[-3:]) - np.min(l[-3:])) / c[-1] * 100
                if rng3 > 1.6 * ind["atr"]:
                    continue
                inside = h[-1] <= h[-2] and l[-1] >= l[-2]
                entry = h[-2] if inside else float(np.max(h[-3:]))
                stop = max(float(l[-1]), entry * 0.96)
                return {"setup": "Daily Flag", "entry": entry, "stop": stop,
                        "start": float(lo), "ladder": "flag",
                        "note": f"burst {g*100:.0f}% in {k}d, pause {pause}d, pullback {pull*100:.0f}%"
                                + (", inside day" if inside else ""),
                        "plus": int(inside) + int(rng3 < ind["atr"])}
    return None


# ----------------------------------------------------------------------- VCP
def vcp(o, h, l, c, v, ind):
    n = len(c)
    if n < 200:
        return None
    e50, e200 = ind["e50"], ind["e200"]
    if not (c[-1] > e50[-1] > e200[-1] and e50[-1] > e50[-21]):
        return None
    if c[-1] < 1.3 * ind["lo52"] or c[-1] < 0.75 * ind["hi52"]:
        return None
    win = min(120, n - 1)
    start = n - win + int(np.argmax(h[-win:]))
    base_len = n - 1 - start
    if base_len < 15:
        return None
    base_hi = h[start]
    depth = (base_hi - np.min(l[start:])) / base_hi
    if depth > 0.35:
        return None
    drops = zigzag_contractions(h[start:], l[start:])
    if len(drops) < 2:
        return None
    if any(drops[i] > drops[i - 1] * 1.1 for i in range(1, len(drops))) or drops[-1] > 0.10:
        return None
    if np.mean(v[-10:]) >= 0.9 * np.mean(v[-50:]):
        return None
    e = [ind["e10"][-1], ind["e20"][-1], e50[-1]]
    if (max(e) - min(e)) / c[-1] > 0.05 or c[-1] < min(e) * 0.99:
        return None
    entry = float(np.max(h[-10:]))
    stop = float(np.min(l[-10:]))
    if (entry - stop) / entry > 0.08:
        return None
    narrow = (h[-1] - l[-1]) < 0.8 * np.mean(h[-20:] - l[-20:]) or (h[-1] <= h[-2] and l[-1] >= l[-2])
    return {"setup": "VCP", "entry": entry, "stop": stop, "start": entry, "ladder": "std",
            "note": "contractions " + " > ".join(f"{d*100:.0f}" for d in drops[-4:]) + f"%, base {base_len} bars",
            "plus": int(narrow) + int(ind["adr"] >= 3.5) + int(ind["ud"] >= 1.2)}


# ------------------------------------------------------------ Flag / HT Flag
def flag(o, h, l, c, v, ind):
    n = len(c)
    if n < 60 or not uptrend(c, ind):
        return None
    v50 = np.mean(v[-50:])
    for p in range(n - 4, n - 22, -1):  # pole top, flag 3-20 bars long
        if h[p] < np.max(h[p:]):
            continue
        for maxlen, need, deep, label in ((40, 0.90, 0.25, "High Tight Flag"), (25, 0.25, 0.15, "Flag")):
            a0 = max(5, p - maxlen)
            a = a0 + int(np.argmin(l[a0:p]))
            if a >= p:
                continue
            gain = h[p] / l[a] - 1
            bars = p - a
            if gain < need or (label == "Flag" and gain / bars < 0.015):
                continue
            if l[a] > np.min(l[max(0, a - 5):a + 6]):  # real swing low
                continue
            fl = np.min(l[p + 1:]) if p + 1 < n else l[p]
            fdepth = (h[p] - fl) / h[p]
            if fdepth > deep or (h[p] - fl) > 0.5 * (h[p] - l[a]):
                continue
            if np.mean(v[p + 1:]) > 0.75 * np.mean(v[a:p + 1]) or np.mean(v[a:p + 1]) < 1.2 * v50:
                continue
            entry = float(np.max(h[-3:]))
            return {"setup": label, "entry": entry, "stop": float(fl), "start": float(l[a]),
                    "ladder": "std",
                    "note": f"pole +{gain*100:.0f}% in {bars} bars, flag {n-1-p} bars, {fdepth*100:.0f}% deep",
                    "plus": int(label == "High Tight Flag") + int(fdepth < 0.10)}
    return None


# --------------------------------------------------------------- Strong Start
def strong_start(o, h, l, c, v, ind):
    n = len(c)
    if n < 60:
        return None
    w = 60
    hi_idx = n - w + int(np.argmax(h[-w:]))
    hi = h[hi_idx]
    lo = np.min(l[max(0, hi_idx - w):hi_idx + 1])
    force = hi / lo - 1
    if force < 0.30 or c[-1] < 0.75 * hi:
        return None
    r = c[1:] / c[:-1] - 1
    dots = int(np.sum((r[-w:] >= 0.05) & (v[1:][-w:] >= 5e5)))
    if dots < 2 or c[-1] < ind["e20"][-1]:
        return None
    if (h[-1] - l[-1]) / c[-1] * 100 > 0.6 * ind["adr"]:
        return None
    return {"setup": "Strong Start", "entry": float(h[-1]), "stop": float(l[-1]), "start": float(lo),
            "ladder": "std",
            "note": f"buying force {force*100:.0f}%, {dots} purple dot(s), {(1-c[-1]/hi)*100:.0f}% off high"
                    " · needs gap-up + 10% of ADV by 9:20",
            "plus": int(dots >= 3) + int(force >= 0.5)}


# ------------------------------------------------------------ Cup & Handle
def cup_handle(o, h, l, c, v, ind):
    n = len(c)
    if n < 120 or not uptrend(c, ind) or c[-1] < 0.85 * ind["hi52"]:
        return None
    v50 = np.mean(v[-50:])
    for r in range(n - 6, n - 26, -1):  # right lip, handle 5-25 bars
        if h[r] < np.max(h[r:]):
            continue
        hdl_lo = np.min(l[r + 1:])
        if (h[r] - hdl_lo) / h[r] > 0.15 or np.mean(v[r + 1:]) > v50:
            continue
        for i in range(r - 30, max(r - 250, 60), -1):  # left lip
            if h[i] < np.max(h[max(0, i - 10):i + 11]):
                continue
            if h[r] < 0.9 * h[i] or h[r] > 1.05 * h[i]:
                continue
            bot = np.min(l[i:r + 1])
            depth = (h[i] - bot) / h[i]
            if not 0.12 <= depth <= 0.35:
                continue
            prior = h[i] / np.min(l[max(0, i - 80):i]) - 1
            if prior < 0.25:
                continue
            band = bot + 0.25 * (h[i] - bot)
            if np.sum(l[i:r + 1] <= band) < max(5, 0.12 * (r - i)):  # U, not V
                continue
            if hdl_lo < bot + 0.5 * (h[i] - bot):  # handle in upper half
                continue
            entry = float(np.max(h[r:]))
            if (entry - hdl_lo) / entry > 0.10:
                continue
            return {"setup": "Cup & Handle", "entry": entry, "stop": float(hdl_lo), "start": entry,
                    "ladder": "std",
                    "note": f"cup {r-i} bars, {depth*100:.0f}% deep, handle {n-1-r} bars",
                    "plus": int(depth <= 0.25) + int(np.mean(v[r + 1:]) < 0.7 * v50)}
        break
    return None


# -------------------------------------------------------- 3 weeks tight
def three_weeks_tight(wh, wl, wc, ind):
    if len(wc) < 40:
        return None
    m10, m30 = sma(wc, 10), sma(wc, 30)
    if not (wc[-1] > m10[-1] > m30[-1] and m30[-1] > m30[-5]):
        return None
    last = wc[-3:]
    if (last.max() - last.min()) / last.min() > 0.015:
        return None
    if wc[-1] < 0.85 * ind["hi52"]:
        return None
    entry, stop = float(np.max(wh[-3:])), float(np.min(wl[-3:]))
    if (entry - stop) / entry > 0.10:
        return None
    return {"setup": "3 Weeks Tight", "entry": entry, "stop": stop, "start": entry, "ladder": "std",
            "note": "3 weekly closes within 1.5%", "plus": int(ind["rs"] >= 85)}


# ------------------------------------------- pullback and breakout setups
def rsi14(c):
    """RSI(14) of the last bar (Wilder), from the last 120 bars."""
    d = np.diff(c[-120:])
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    a, b = np.mean(up[:14]), np.mean(dn[:14])
    for x, y in zip(up[14:], dn[14:]):
        a, b = (a * 13 + x) / 14, (b * 13 + y) / 14
    return 100.0 if b == 0 else 100 - 100 / (1 + a / b)


def _pullback(o, h, l, c, v, ind, days):
    """Dip to a rising 20- or 50-day average in an uptrend, on quiet volume, closing back above it."""
    n = len(c)
    if n < 220 or ind["rs"] < 70 or c[-1] * np.mean(v[-20:]) < 1e8:
        return None
    ma = np.mean(c[-days:])
    low3 = np.min(l[-3:])
    if not c[-1] > ma or low3 > ma * 1.02:
        return None
    m50, m200 = np.mean(c[-50:]), np.mean(c[-200:])
    if not c[-1] > m50 > m200 or ma <= np.mean(c[-days - 5:-5]) or c[-1] < 0.75 * ind["hi52"]:
        return None
    if v[-1] >= np.mean(v[-21:-1]) or not 40 <= rsi14(c) <= 65:
        return None
    entry = float(h[-1])
    stop = float(min(low3, ma) - 0.25 * ind["atr"] / 100 * c[-1])
    if entry <= stop or (entry - stop) / entry > 0.08:
        return None
    return {"setup": f"Pullback to {days}-day", "entry": entry, "stop": stop, "start": entry, "ladder": "std",
            "note": f"dipped to a rising {days}-day average on quiet volume, {(1 - c[-1] / ind['hi52']) * 100:.0f}% off high",
            "plus": int(ind["rs"] >= 85) + int(np.mean(v[-3:]) < 0.7 * np.mean(v[-50:]))}


def pullback20(o, h, l, c, v, ind):
    return _pullback(o, h, l, c, v, ind, 20)


def pullback50(o, h, l, c, v, ind):
    return _pullback(o, h, l, c, v, ind, 50)


def breakout50(o, h, l, c, v, ind):
    """Close above the highest price of the last 50 sessions on 1.5x volume, near the 52-week high."""
    n = len(c)
    if n < 220 or c[-1] <= np.max(h[-51:-1]) or c[-1] * np.mean(v[-20:]) < 1e8:
        return None
    if v[-1] < 1.5 * np.mean(v[-21:-1]) or c[-1] < 0.9 * ind["hi52"] or ind["rs"] < 70:
        return None
    if not c[-1] > np.mean(c[-50:]) > np.mean(c[-200:]) or h[-1] == l[-1]:
        return None
    if (c[-1] - l[-1]) / (h[-1] - l[-1]) < 2 / 3:
        return None
    entry = float(h[-1])
    stop = float(c[-1] * (1 - 1.5 * ind["atr"] / 100))
    if (entry - stop) / entry > 0.10:
        return None
    return {"setup": "50-day breakout", "entry": entry, "stop": stop, "start": entry, "ladder": "std",
            "note": f"closed above its 50-day high on {v[-1] / np.mean(v[-21:-1]):.1f}x volume",
            "plus": int(ind["rs"] >= 85) + int(v[-1] >= 2.5 * np.mean(v[-21:-1]))}


DAILY = [daily_flag, vcp, flag, strong_start, pullback20, pullback50, breakout50]
WEEKLY = [cup_handle]


def ladder(s):
    """Target ladder from the playbook. Returns list of (label, price)."""
    e, st = s["entry"], s["stop"]
    risk = e - st
    if risk <= 0:
        return []
    if s["ladder"] == "flag":  # Daily Flag: book 1/3 at 3R, 1/3 at 5R
        return [("3R", e + 3 * risk), ("5R", e + 5 * risk)]
    start = s.get("start") or e
    raw = [("T1", max(e * 1.08, e + 2 * risk)), ("T2", e * 1.20),
           ("T3", start * 1.40), ("T4", start * 1.50)]
    out = []
    for lab, p in raw:
        if p <= e * 1.02:
            continue
        if out and abs(p / out[-1][1] - 1) < 0.02:
            out[-1] = (out[-1][0] + "/" + lab, max(p, out[-1][1]))
            continue
        if out and p < out[-1][1]:
            continue
        out.append((lab, p))
    return out
