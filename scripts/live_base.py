"""Reference numbers for the Live page (docs/live.html).

The Live page gets today's prices from Upstox inside the viewer's own browser. To turn them into breadth,
new highs and sector scores it needs yesterday's side of each sum, which this file works out from the
end-of-day (Yahoo) prices: e.g. the sum of the last 19 closes, so 20-day average = (sum + price now) / 20.

Writes <chart dir>/_live.json, published on the "stock-data" branch. No Upstox prices are stored or
published anywhere; only Upstox's instrument codes (data/upstox_keys.json) are kept.
"""
import gzip
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.path.join(ROOT, "data", "upstox_keys.json")
INSTRUMENTS = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
INDEX_KEYS = {"Nifty 50": "NSE_INDEX|Nifty 50", "Nifty 500": "NSE_INDEX|Nifty 500",
              "Midcap 150": "NSE_INDEX|NIFTY MIDCAP 150", "Smallcap 250": "NSE_INDEX|NIFTY SMLCAP 250",
              "Nifty Bank": "NSE_INDEX|Nifty Bank", "India VIX": "NSE_INDEX|India VIX"}
COLS = ["k", "c", "s19", "s49", "s199", "c5", "h20", "l20", "h125", "l125", "h251", "l251", "v20"]


def parse_instruments(rows):
    """{symbol: ISIN} for NSE shares, preferring the normal EQ series, plus the set of index codes."""
    out, eq, idx = {}, set(), set()
    for x in rows:
        seg, key = x.get("segment"), x.get("instrument_key") or ""
        if seg == "NSE_INDEX":
            idx.add(key)
        elif seg == "NSE_EQ" and key.startswith("NSE_EQ|INE"):
            s, kind = str(x.get("trading_symbol", "")).strip(), x.get("instrument_type")
            if s and (s not in out or (kind == "EQ" and s not in eq)):
                out[s] = key.split("|")[1]
            if kind == "EQ":
                eq.add(s)
    return out, idx


def instrument_keys():
    """Fresh codes from Upstox; the saved copy if that download fails."""
    try:
        import requests
        res = requests.get(INSTRUMENTS, timeout=60)
        res.raise_for_status()
        body = res.content
        rows = json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
        eq, idx = parse_instruments(rows)
        if len(eq) > 1500:
            ix = {n: k for n, k in INDEX_KEYS.items() if k in idx}
            lost = sorted(set(INDEX_KEYS) - set(ix))
            if lost:
                print("::warning::Upstox has no code for:", ", ".join(lost))
            saved = {"eq": eq, "idx": ix}
            with open(KEYS, "w") as fh:
                json.dump(saved, fh, indent=0, sort_keys=True)
            return saved
        print("::warning::Upstox instrument list looks too short:", len(eq))
    except Exception as e:
        print("::warning::Upstox instrument list not downloaded:", repr(e))
    if os.path.exists(KEYS):
        with open(KEYS) as fh:
            return json.load(fh)
    return None


def num(x, n=2):
    x = float(x)
    return round(x, n) if np.isfinite(x) else None


def build(raw, main, keys):
    P = raw["prices"]
    C = P["Close"].dropna(how="all")
    idx = C.index
    H, L, V = (P[k].reindex(idx) for k in ("High", "Low", "Volume"))
    ok = C.columns[C.iloc[-1].notna() & (C.notna().sum() >= 60)]

    def total(n):       # needs every one of the last n closes, like a rolling mean does
        return C.iloc[-n:].sum(min_count=n) if len(C) >= n else C.iloc[-1] * np.nan

    def edge(df, n, how):
        w = df.iloc[-n:]
        return getattr(w, how)().where((w.notna().sum() == n)) if len(df) >= n else df.iloc[-1] * np.nan

    f = {"c": C.iloc[-1], "s19": total(19), "s49": total(49), "s199": total(199), "c5": C.iloc[-5],
         "h20": edge(H, 20, "max"), "l20": edge(L, 20, "min"), "h125": edge(H, 125, "max"), "l125": edge(L, 125, "min"),
         "h251": edge(H, 251, "max"), "l251": edge(L, 251, "min"), "v20": V.iloc[-20:].mean()}
    rows, nokey = {}, 0
    for s in ok:
        k = keys["eq"].get(s)
        if not k:
            nokey += 1
            continue
        rows[s] = [k] + [num(f[c][s], 0 if c == "v20" else 2) for c in COLS[1:]]

    # equal-weight sector index: how far it already stands from 4, 20 and 62 sessions before the last close
    members = {}
    for x in main["stocks"]:
        members.setdefault(x[2], []).append(x[0])
    rets = C.pct_change(fill_method=None)
    sec = {}
    for x in main["sectors"]:
        i = (1 + rets[members[x["name"]]].clip(-0.2, 0.2).mean(axis=1).fillna(0)).cumprod()
        sec[x["name"]] = [num(i.iloc[-1] / i.iloc[-n], 6) for n in (5, 21, 63)]

    ind = {}
    series = dict(raw["indices"])
    if raw.get("vix") is not None:
        series["India VIX"] = raw["vix"]
    for n, k in keys["idx"].items():
        s = series.get(n)
        s = s[s.index <= idx[-1]].dropna() if s is not None else None
        good = s is not None and len(s) >= 19
        ind[n] = [k, num(s.iloc[-1]) if good else None, num(s.iloc[-19:].sum()) if good else None]
    print(f"live base: {len(rows)} stocks, {nokey} without an Upstox code, {len(sec)} sectors, {len(ind)} indices")
    return {"d": idx[-1].strftime("%Y-%m-%d"), "cols": COLS, "rows": rows, "sec": sec, "idx": ind}


def write(raw, main, folder):
    keys = instrument_keys()
    if not keys:
        print("::warning::no Upstox codes yet; the Live page will wait for the next update")
        return
    text = json.dumps(build(raw, main, keys), separators=(",", ":"), allow_nan=False)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "_live.json"), "w") as fh:
        fh.write(text)
