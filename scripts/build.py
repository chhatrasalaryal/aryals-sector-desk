"""Build site/data.json for Aryals Sector Desk.

    python scripts/build.py            # live data (GitHub Actions)
    python scripts/build.py --sample   # synthetic data, for testing the page
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import setups as S  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IST = timezone(timedelta(hours=5, minutes=30))
MIN_TURNOVER = 1e7      # Rs 1 Cr median daily traded value to count as tradable
MIN_SECTOR = 6          # stocks needed to rank a sector
RANK_DAYS = 60          # sessions of sector rank history


def pct_rank(s):
    return s.rank(pct=True)


def r(x, n=2):
    try:
        x = float(x)
        return None if not np.isfinite(x) else round(x, n)
    except (TypeError, ValueError):
        return None


def ew_index(rets, cols):
    """Equal-weight index from daily returns of the given columns."""
    m = rets[cols].clip(-0.2, 0.2).mean(axis=1, skipna=True).fillna(0)
    return (1 + m).cumprod()


def ret(series, n):
    s = series.dropna()
    if len(s) <= n:
        return np.nan
    return (s.iloc[-1] / s.iloc[-1 - n] - 1) * 100


def vix_read(s, last):
    """India VIX: today, change, and how it compares with its own last year."""
    if s is None:
        return None
    s = s[s.index <= last].dropna()
    if len(s) < 60:
        return None
    y = s.iloc[-252:]
    return {"d": s.index[-1].strftime("%Y-%m-%d"), "last": r(s.iloc[-1]), "chg": r((s.iloc[-1] / s.iloc[-2] - 1) * 100, 1),
            "r1w": r((s.iloc[-1] / s.iloc[-6] - 1) * 100, 1), "pct": r((y < s.iloc[-1]).mean() * 100, 0)}


def analyze(raw):
    P = raw["prices"]
    C, H, L, V, O = P["Close"], P["High"], P["Low"], P["Volume"], P["Open"]
    C = C.dropna(how="all")
    idx = C.index
    H, L, V, O = H.reindex(idx), L.reindex(idx), V.reindex(idx), O.reindex(idx)
    last = idx[-1]
    names, sectors = raw["names"], raw["sectors"]

    fresh = C.columns[C.iloc[-1].notna() & (C.notna().sum() >= 60)]
    turnover = (C * V).rolling(20, min_periods=10).median().iloc[-1]
    liquid = [s for s in fresh if turnover.get(s, 0) >= MIN_TURNOVER and C[s].iloc[-1] >= 10]
    Cl = C[liquid]
    rets = Cl.pct_change(fill_method=None)

    # ---------------------------------------------------------- per-stock stats
    def nret(n):
        return (Cl.iloc[-1] / Cl.shift(n).iloc[-1] - 1) * 100

    st = pd.DataFrame(index=liquid)
    st["c"] = Cl.iloc[-1]
    for k, n in (("r1d", 1), ("r1w", 5), ("r1m", 21), ("r3m", 63), ("r6m", 126)):
        st[k] = nret(n)
    hi52 = H[liquid].rolling(252, min_periods=60).max().iloc[-1]
    lo52 = L[liquid].rolling(252, min_periods=60).min().iloc[-1]
    st["pfh"] = (st["c"] / hi52 - 1) * 100
    st["adr"] = ((H[liquid] / L[liquid] - 1).iloc[-20:].mean()) * 100
    # RS rating (IBD style): 40% last quarter, 20% each of the three before
    q = [(Cl.shift(63 * i).iloc[-1] / Cl.shift(63 * (i + 1)).iloc[-1] - 1) for i in range(4)]
    raw_rs = 0.4 * q[0].fillna(0) + 0.2 * (q[1].fillna(0) + q[2].fillna(0) + q[3].fillna(0))
    st["rs"] = (pct_rank(raw_rs) * 98 + 1).round()
    st["sector"] = [sectors.get(s, "Other") for s in liquid]

    # ------------------------------------------------------------------ breadth
    def above(n):
        m = Cl.rolling(n, min_periods=n).mean()
        valid = m.notna() & Cl.notna()
        return ((Cl > m) & valid).sum(axis=1) / valid.sum(axis=1).replace(0, np.nan) * 100

    a20, a50, a200 = above(20), above(50), above(200)
    hist_days = 260
    breadth_hist = [{"d": d.strftime("%Y-%m-%d"), "p50": r(a50[d], 1), "p20": r(a20[d], 1)}
                    for d in idx[-hist_days:]]

    # daily breadth table: every NSE stock with a price that day
    r1all = C.pct_change(fill_method=None)
    r5all = C / C.shift(5) - 1
    counts = {"u45": (r1all >= 0.045).sum(axis=1), "d45": (r1all <= -0.045).sum(axis=1),
              "u20": (r5all >= 0.20).sum(axis=1), "d20": (r5all <= -0.20).sum(axis=1)}
    for n_ in (20, 50, 200):
        m = C.rolling(n_, min_periods=n_).mean()
        ok = m.notna() & C.notna()
        counts[f"a{n_}"] = ((C > m) & ok).sum(axis=1)
        counts[f"b{n_}"] = ((C <= m) & ok).sum(axis=1)
    breadth_table = [dict({"d": d.strftime("%Y-%m-%d")}, **{k: int(v[d]) for k, v in counts.items()})
                     for d in reversed(idx[-250:])]

    Hl, Ll = H[liquid], L[liquid]
    hl_today, hl_hist = {}, []
    for key, n in (("m1", 21), ("m6", 126), ("y1", 252)):
        nh = (Hl >= Hl.rolling(n, min_periods=n).max()) & Hl.notna()
        nl = (Ll <= Ll.rolling(n, min_periods=n).min()) & Ll.notna()
        hl_today[key] = [int(nh.iloc[-1].sum()), int(nl.iloc[-1].sum())]
        if key == "m1":
            hs, ls = nh.sum(axis=1), nl.sum(axis=1)
            hl_hist = [{"d": d.strftime("%Y-%m-%d"), "h": int(hs[d]), "l": int(ls[d])} for d in idx[-60:]]

    Vl = V[liquid]
    big_up = ((rets >= 0.04) & (Vl > Vl.shift(1))).sum(axis=1)
    big_dn = ((rets <= -0.04) & (Vl > Vl.shift(1))).sum(axis=1)
    updown = [{"d": d.strftime("%Y-%m-%d"), "up": int(big_up[d]), "dn": int(big_dn[d])} for d in idx[-20:]]

    # ------------------------------------------------------------------ indices
    bench = ew_index(rets, liquid)
    indices = []
    for name, s in raw["indices"].items():
        s = s[s.index <= last]
        indices.append({"name": name, "last": r(s.iloc[-1]), "r1d": r(ret(s, 1)), "r1w": r(ret(s, 5)),
                        "r1m": r(ret(s, 21)), "pfh": r((s.iloc[-1] / s.iloc[-252:].max() - 1) * 100),
                        "above20": bool(s.iloc[-1] > s.iloc[-20:].mean())})
    indices.append({"name": "All NSE (equal wt)", "last": None, "r1d": r(ret(bench, 1)),
                    "r1w": r(ret(bench, 5)), "r1m": r(ret(bench, 21)),
                    "pfh": r((bench.iloc[-1] / bench.iloc[-252:].max() - 1) * 100),
                    "above20": bool(bench.iloc[-1] > bench.iloc[-20:].mean())})

    import breadth_read as BR
    n50 = next((i for i in indices if i["name"] == "Nifty 50"), None)
    try:
        bread = BR.build(counts, bench, n50["pfh"] if n50 else None)
    except Exception as e:  # never let the commentary break the build
        print("breadth read skipped:", e)
        bread = None

    # ------------------------------------------------------------------ sectors
    groups = st.groupby("sector").groups
    groups = {k: list(v) for k, v in groups.items() if len(v) >= MIN_SECTOR and k != "Other"}
    sec_idx = {k: ew_index(rets, v) for k, v in groups.items()}
    m50 = Cl.rolling(50, min_periods=50).mean()

    def rs_at(off):
        """RS rating as it stood `off` sessions ago."""
        q_ = [(Cl.shift(off + 63 * i).iloc[-1] / Cl.shift(off + 63 * (i + 1)).iloc[-1] - 1).fillna(0) for i in range(4)]
        return pct_rank(0.4 * q_[0] + 0.2 * (q_[1] + q_[2] + q_[3])) * 98 + 1

    def sector_table(off):
        """Sector stats as of `off` sessions ago (0 = today)."""
        rows = {}
        rs_ = st["rs"] if off == 0 else rs_at(off).round()
        for k, mem in groups.items():
            si = sec_idx[k].iloc[:len(sec_idx[k]) - off]
            cl = Cl[mem].iloc[:len(Cl) - off]
            m = m50[mem].iloc[:len(m50) - off]
            ok = m.iloc[-1].notna()
            p50 = (cl.iloc[-1][ok] > m.iloc[-1][ok]).mean() * 100 if ok.any() else np.nan
            near = (st.loc[mem, "pfh"] > -25).mean() * 100 if off == 0 else np.nan
            rows[k] = {"r1d": ret(si, 1), "r1w": ret(si, 5), "r1m": ret(si, 21), "r3m": ret(si, 63),
                       "p50": p50, "near": near, "rs": rs_[mem].median()}
        df = pd.DataFrame(rows).T.astype(float)
        score = (0.30 * pct_rank(df["r3m"]) + 0.25 * pct_rank(df["r1m"]) + 0.10 * pct_rank(df["r1w"])
                 + 0.20 * pct_rank(df["p50"]) + 0.15 * pct_rank(df["rs"]))
        df["score"] = (score / score.max() * 100).round()
        df["rank"] = df["score"].rank(ascending=False, method="first")
        return df

    sec_now, sec_prev = sector_table(0), sector_table(5)
    sec_now = sec_now.sort_values("score", ascending=False)
    top7 = list(sec_now.index[:7])

    def leaders(mem, k=3):
        sub = st.loc[mem].sort_values(["rs", "r1m"], ascending=False).head(k)
        return [{"s": s, "rs": int(x.rs), "r1m": r(x.r1m, 1), "pfh": r(x.pfh, 1)} for s, x in sub.iterrows()]

    sectors_out = []
    for k, x in sec_now.iterrows():
        sectors_out.append({"name": k, "n": len(groups[k]), "score": int(x.score), "rank": int(x["rank"]),
                            "rank_prev": int(sec_prev.loc[k, "rank"]) if k in sec_prev.index else None,
                            "r1d": r(x.r1d), "r1w": r(x.r1w), "r1m": r(x.r1m), "r3m": r(x.r3m),
                            "p50": r(x.p50, 0), "near": r(x.near, 0), "rs": r(x.rs, 0),
                            "leaders": leaders(groups[k])})

    # rank of every sector on each of the last 60 sessions, oldest first
    offs = [o_ for o_ in range(RANK_DAYS - 1, -1, -1) if len(Cl) - o_ > 70]
    past = {o_: (sec_now if o_ == 0 else sec_prev if o_ == 5 else sector_table(o_))["rank"] for o_ in offs}
    rank_hist = {"d": [idx[-1 - o_].strftime("%Y-%m-%d") for o_ in offs],
                 "r": {k: [int(past[o_][k]) for o_ in offs] for k in sec_now.index}}

    # ---------------------------------------------------------------------- RRG
    rrg = []
    for k in sec_now.index:
        rsl = sec_idx[k] / bench
        ratio = 100 * rsl / rsl.rolling(50).mean()
        mom = 100 * ratio / ratio.shift(5)
        pts = [[r(ratio.iloc[-1 - 5 * i], 2), r(mom.iloc[-1 - 5 * i], 2)] for i in range(5, -1, -1)]
        if all(p[0] is not None and p[1] is not None for p in pts):
            rrg.append({"name": k, "pts": pts})

    # ------------------------------------------------------------------- setups
    top_mover = (pct_rank(st["r1m"]) >= 0.8) | (pct_rank(st["r3m"]) >= 0.8)
    top_set = set(top7)
    daily, weekly = [], []
    tags = {s: [] for s in liquid}
    for s in liquid:
        c = C[s].to_numpy(float)
        ok = ~np.isnan(c)
        first = int(np.argmax(ok))
        c = c[first:]
        h, l, o, v = (X[s].to_numpy(float)[first:] for X in (H, L, O, V))
        if np.isnan(c).any() or np.isnan(h).any() or np.isnan(l).any():
            f = pd.DataFrame({"c": c, "h": h, "l": l, "o": o, "v": v}).ffill().bfill()
            c, h, l, o, v = (f[k].to_numpy(float) for k in "chlov")
        v = np.nan_to_num(v)
        up = c[1:] > c[:-1]
        ud = np.sum(v[1:][-50:][up[-50:]]) / max(np.sum(v[1:][-50:][~up[-50:]]), 1)
        ind = {"e10": S.ema(c, 10), "e20": S.ema(c, 20), "e50": S.ema(c, 50), "e200": S.ema(c, 200),
               "atr": S.atr_pct(h, l, c), "adr": float(st.at[s, "adr"]), "ud": ud,
               "hi52": float(np.max(h[-252:])), "lo52": float(np.min(l[-252:])),
               "rs": float(st.at[s, "rs"]), "top_mover": bool(top_mover.get(s, False))}
        for fn, bucket in [(f, daily) for f in S.DAILY] + [(f, weekly) for f in S.WEEKLY]:
            try:
                hit = fn(o, h, l, c, v, ind)
            except Exception:
                hit = None
            if hit:
                hit["s"] = s
                bucket.append(hit)
        wk = pd.DataFrame({"h": h, "l": l, "c": c}, index=C.index[first:]).resample("W-FRI").agg(
            {"h": "max", "l": "min", "c": "last"}).dropna()
        hit = S.three_weeks_tight(wk.h.to_numpy(), wk.l.to_numpy(), wk.c.to_numpy(), ind)
        if hit:
            hit["s"] = s
            weekly.append(hit)

    def finish(lst):
        out = []
        for x in lst:
            s = x["s"]
            sec = st.at[s, "sector"]
            plus = x.get("plus", 0) + int(sec in top_set) + int(st.at[s, "rs"] >= 80)
            grade = "A" if plus >= 4 else "B" if plus >= 2 else "C"
            tags[s].append(x["setup"])
            out.append({"s": s, "name": names.get(s, s), "sector": sec, "setup": x["setup"], "grade": grade,
                        "c": r(st.at[s, "c"]), "entry": r(x["entry"]), "stop": r(x["stop"]),
                        "sl": r((x["entry"] - x["stop"]) / x["entry"] * 100, 1),
                        "targets": [[lab, r(p)] for lab, p in S.ladder(x)],
                        "rs": int(st.at[s, "rs"]), "adr": r(st.at[s, "adr"], 1),
                        "srank": int(sec_now.loc[sec, "rank"]) if sec in sec_now.index else 99,
                        "note": x.get("note", "")})
        out.sort(key=lambda z: ("ABC".index(z["grade"]), z["srank"], -z["rs"]))
        return out

    daily_out, weekly_out = finish(daily), finish(weekly)

    # ------------------------------------------------------------ market read
    mid = next((i for i in indices if i["name"] == "Midcap 150"), indices[-1])
    healthy = mid["above20"] and a20.iloc[-1] >= 50
    top_names = ", ".join(top7[:3])
    nh, nl = hl_today["m1"]
    read = (f"{a50.iloc[-1]:.0f}% of {len(liquid):,} tradable stocks are above their 50-day average "
            f"(was {a50.iloc[-6]:.0f}% a week ago). 1-month highs vs lows: {nh} vs {nl}. "
            f"{mid['name']} is {'above' if mid['above20'] else 'below'} its 20-day average. "
            f"Strongest groups: {top_names}.")
    market = {"healthy": bool(healthy),
              "status": "Healthy: full size" if healthy else "Weak: half size, breakouts fail more often",
              "read": read, "p20": r(a20.iloc[-1], 1), "p50": r(a50.iloc[-1], 1), "p200": r(a200.iloc[-1], 1),
              "p50_prev": r(a50.iloc[-6], 1), "mid_name": mid["name"], "mid_above20": mid["above20"]}

    stocks = []
    for s in sorted(liquid):
        x = st.loc[s]
        stocks.append([s, names.get(s, s), x.sector, r(x.c), r(x.r1d, 1), r(x.r1w, 1), r(x.r1m, 1),
                       r(x.r3m, 1), int(x.rs), r(x.pfh, 1), r(x.adr, 1), tags[s]])

    now = datetime.now(IST)
    return {"meta": {"updated": now.strftime("%d %b %Y, %I:%M %p IST"), "as_of": last.strftime("%d %b %Y"),
                     "scanned": int(len(C.columns)), "tradable": len(liquid), "sample": bool(raw.get("sample")),
                     "as_of_iso": last.strftime("%Y-%m-%d"), "final": True},
            "market": market, "indices": indices, "breadth": breadth_hist, "btable": breadth_table, "bread": bread,
            "hl": {"today": hl_today, "hist": hl_hist}, "updown": updown,
            "sectors": sectors_out, "top7": top7, "rrg": rrg, "rank_hist": rank_hist, "vix": vix_read(raw.get("vix"), last),
            "daily": daily_out, "weekly": weekly_out, "stocks": stocks}


# ------------------------------------------------------------ sample data
def sample_data(n_stocks=320, days=520, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp("2026-12-11"), periods=days)
    secs = ["Apparel", "Industrial Machinery", "Pharmaceuticals", "Specialty Chemicals", "Auto Parts",
            "Banks - Regional", "Software - IT Services", "Steel", "Textiles", "Capital Goods",
            "Cement", "Power", "Realty", "FMCG", "Fertilizers"]
    drift = rng.normal(0.0004, 0.0006, len(secs))
    sfac = rng.normal(0, 0.009, (days, len(secs))) + drift
    mkt = rng.normal(0.0003, 0.008, days)
    cols = {k: {} for k in ("Open", "High", "Low", "Close", "Volume")}
    names, sectors = {}, {}
    for j in range(n_stocks):
        sym = f"STK{j:03d}"
        si = j % len(secs)
        r_ = mkt + sfac[:, si] + rng.normal(0, 0.017, days)
        c = 100 * np.exp(rng.uniform(0, 3)) * np.cumprod(1 + r_)
        if j in (3, 40, 77):  # plant a Daily Flag: burst then tight pause
            c[-12:-8] *= np.array([1.06, 1.13, 1.20, 1.27])
            c[-8:] = c[-9] * (1 + np.array([-.01, -.02, -.03, -.02, -.02, -.015, -.018, -.016]))
            c[-40:-12] = np.linspace(c[-40], c[-13], 28)  * np.linspace(1, 1, 28)
        rng_ = np.abs(rng.normal(0.02, 0.008, days))
        h = c * (1 + rng_ * rng.uniform(0.3, 0.7, days))
        l = c * (1 - rng_ * rng.uniform(0.3, 0.7, days))
        o = l + (h - l) * rng.uniform(0, 1, days)
        v = rng.lognormal(12.5, 0.6, days)
        if j in (3, 40, 77):
            h[-3:], l[-3:] = c[-3:] * 1.008, c[-3:] * 0.992
            v[-12:-8] *= 3
        for k, arr in zip(("Open", "High", "Low", "Close", "Volume"), (o, h, l, c, v)):
            cols[k][sym] = arr
        names[sym] = f"Sample Company {j}"
        sectors[sym] = secs[si]
    prices = {k: pd.DataFrame(v, index=idx) for k, v in cols.items()}
    for j, start in ((310, 60), (311, 90), (312, 40), (313, 110), (314, 25)):  # sample IPOs
        for k in prices:
            prices[k].iloc[:days - start, j] = np.nan
    ew = prices["Close"].pct_change().mean(axis=1).fillna(0)
    indices = {"Nifty 50": 24000 * (1 + ew * 0.7).cumprod(), "Midcap 150": 21000 * (1 + ew).cumprod(),
               "Smallcap 250": 17000 * (1 + ew * 1.2).cumprod()}
    return {"names": names, "sectors": sectors, "prices": prices, "indices": indices, "sample": True,
            "vix": pd.Series(14 + np.cumsum(rng.normal(0, 0.25, days)), index=idx).clip(9, 40)}


CLOSE_DONE = (15, 45)   # IST: after this, today's candle counts as final


def drop_unfinished(raw):
    """If the run is before 15:45 IST, drop today's partial candle."""
    now = datetime.now(IST)
    if (now.hour, now.minute) >= CLOSE_DONE:
        return
    today = pd.Timestamp(now.date())
    for k, df in raw["prices"].items():
        raw["prices"][k] = df[df.index.normalize() < today]
    raw["indices"] = {k: v[v.index.normalize() < today] for k, v in raw["indices"].items()}
    if raw.get("vix") is not None:
        raw["vix"] = raw["vix"][raw["vix"].index.normalize() < today]


def plain(x):
    """Numpy numbers to ordinary ones; raises on NaN, so a bad value is caught here and not when saving."""
    return json.loads(json.dumps(x, allow_nan=False, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def main():
    sample = "--sample" in sys.argv
    if sample:
        raw = sample_data()
    else:
        import fetch
        raw = fetch.load_all()
        drop_unfinished(raw)
        c = raw["prices"]["Close"]
        have = int(c.iloc[-1].notna().sum()) if len(c) else 0
        print(f"stocks with a close on {c.index[-1].date() if len(c) else '-'}: {have} of {len(raw['names'])}")
        if have < max(800, 0.5 * len(raw["names"])):
            raise SystemExit(f"Only {have} stocks have prices; the download looks throttled. "
                             "Not publishing; the next scheduled try will run again.")
    import groups
    raw["sectors"] = groups.merge(raw["sectors"])
    with open(os.path.join(ROOT, "docs", "ipos.json")) as fh:
        raw["ipos"] = json.load(fh)
    data = analyze(raw)
    import momentum
    sw = momentum.analyze(raw, data)
    sh = sw["should"]
    data["market"]["healthy"] = sh["frame"] == "Go"
    data["market"]["status"] = {"Go": "Go: full size", "Play small": "Play small: half size",
                                "Sit out": "Sit out: stay mostly in cash"}[sh["frame"]] + f" ({sh['passed']}/{sh['total']} checks)"
    data["market"]["tone"] = sh["tone"]
    import breadth_read as BR
    data["bread"] = BR.add_breakouts(data.get("bread"), sh.get("vitals"))
    # scorecard and brief are extras: a problem there must never stop the daily update
    score = None
    try:
        import scorecard
        t0 = datetime.now()
        score = plain(scorecard.build(raw["prices"]))
        print(f"scorecard: {sum(x['n'] for x in score['setups']) if score else 0} trades in {(datetime.now() - t0).seconds}s")
    except Exception as e:
        print("::warning::scorecard skipped:", repr(e))
    data["score"] = score
    try:
        import brief
        path = os.path.join(ROOT, "data", "history.json")
        hist = []
        if os.path.exists(path):
            try:
                with open(path) as fh:
                    hist = json.load(fh)
            except ValueError:
                print("::warning::history.json was damaged; starting it again")
        prev = [x for x in hist if x["d"] < data["meta"]["as_of_iso"]] if not sample else []
        flows, fpath = None, os.path.join(ROOT, "docs", "flows.json")
        if os.path.exists(fpath) and not sample:
            with open(fpath, encoding="utf-8") as fh:
                flows = json.load(fh)
        data["brief"] = plain(brief.build(data, sw, score, prev[-1] if prev else None, flows))
        if not sample:
            text = json.dumps(plain(brief.record(hist, data, sw)), indent=0)    # finish first, then write
            with open(path, "w") as fh:
                fh.write(text)
    except Exception as e:
        print("::warning::brief skipped:", repr(e))
    with open(os.path.join(ROOT, "docs", "swing.json"), "w") as fh:
        json.dump(sw, fh, separators=(",", ":"), allow_nan=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    print(f"swing.json: {sw['n_leaders']} leaders, top groups {[t['sector'] for t in sw['top']]}, "
          f"{len(sw['ipos'])} IPOs, verdict {sw['should']['frame']}")
    # stock check, movers and footprints: also extras
    try:
        import checkup
        t0 = datetime.now()
        stocks, frames = checkup.build(raw, data)
        text = json.dumps(plain(stocks), separators=(",", ":"))
        with open(os.path.join(ROOT, "docs", "stocks.json"), "w") as fh:
            fh.write(text)
        members = {}
        for x in data["stocks"]:
            members.setdefault(x[2], []).append(x[0])
        ranked = {x["name"] for x in data["sectors"]}
        checkup.write_charts(os.environ.get("CHART_DIR") or os.path.join(ROOT, "build", "stock-data"), frames,
                             {k: v for k, v in members.items() if k in ranked})
        if not sample:
            try:
                import live_base
                live_base.write(raw, data, os.environ.get("CHART_DIR") or os.path.join(ROOT, "build", "stock-data"))
            except Exception as e:
                print("::warning::live base skipped:", repr(e))
        print(f"stock check: {len(stocks['rows'])} stocks in {(datetime.now() - t0).seconds}s")
        if not sample:
            import fundamentals
            fundamentals.update(sorted(stocks["rows"]), [x["s"] for x in data["daily"] + data["weekly"]])
    except Exception as e:
        print("::warning::stock check skipped:", repr(e))
    out = os.path.join(ROOT, "docs", "data.json")
    with open(out, "w") as fh:
        json.dump(data, fh, separators=(",", ":"), allow_nan=False)
    print(f"wrote {out}: {data['meta']['tradable']} tradable, {len(data['sectors'])} sectors, "
          f"{len(data['daily'])} daily + {len(data['weekly'])} weekly setups")


if __name__ == "__main__":
    main()
