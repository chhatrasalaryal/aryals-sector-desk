"""Momentum page (docs/swing.json): market momentum, should-you-trade checks,
money flow by market-cap segment, momentum groups, sector plan and recent IPOs.

All rules are written out here so they can be tuned in one place.
"""
from datetime import timedelta

import numpy as np
import pandas as pd

MIN_TURNOVER = 1e7            # Rs 1 Cr median daily traded value
MIN_GROUP = 5                 # stocks needed to judge a group
TOP_N = 5
# Momentum score = 10-day average of (stocks up 4%+ on rising volume minus stocks down 4%+ on
# rising volume), as % of tradable stocks. Zones come from the score's own last-year history,
# so "Strong" always means strong compared with what is normal.
ZONES = [(80, "Strong", "Full size", "good"), (60, "Good", "Three-quarter size", "good"),
         (40, "Mixed", "Half size", "warn"), (20, "Weak", "Quarter size", "bad"),
         (-1, "Very weak", "Sit out: stay in cash", "bad")]
BOOKING = {
    "Strong": "Let winners run: book 1/3 at 3R, 1/3 at 5R, trail the rest on the 10 EMA.",
    "Good": "Book 1/3 at 3R, move the stop to cost, trail the rest on the 10 EMA.",
    "Mixed": "Book fast: half at 2R to 3R, trail the rest on the 10 EMA.",
    "Weak": "Book fast: most of it at 2R, keep stops tight.",
    "Very weak": "No new entries. Protect open trades; exit on any close below the 10 EMA.",
}


def r(x, n=2):
    try:
        x = float(x)
        return None if not np.isfinite(x) else round(x, n)
    except (TypeError, ValueError):
        return None


def zone(pct):
    """pct = percentile (0-100) of today's score within the last year."""
    for lo, name, size, tone in ZONES:
        if pct >= lo:
            return {"name": name, "size": size, "tone": tone}
    return {"name": "Very weak", "size": "Sit out", "tone": "bad"}


def next_session(d):
    d = d + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def analyze(raw, main):
    P = raw["prices"]
    C = P["Close"].dropna(how="all")
    idx = C.index
    H, L, V, O = (P[k].reindex(idx) for k in ("High", "Low", "Volume", "Open"))
    names, sectors = raw["names"], raw["sectors"]
    n = len(idx)

    tv20 = (C * V).rolling(20, min_periods=10).median().iloc[-1]
    fresh = C.columns[C.iloc[-1].notna() & (C.notna().sum() >= 60)]
    liquid = [s for s in fresh if tv20.get(s, 0) >= MIN_TURNOVER and C[s].iloc[-1] >= 10]
    Cl, Hl, Ll, Vl, Ol = C[liquid], H[liquid], L[liquid], V[liquid], O[liquid]
    rets = Cl.pct_change(fill_method=None)
    E10 = Cl.ewm(span=10, adjust=False).mean()
    E20 = Cl.ewm(span=20, adjust=False).mean()
    E50 = Cl.ewm(span=50, adjust=False).mean()
    S20 = Cl.rolling(20, min_periods=20).mean()
    HI52 = Hl.rolling(252, min_periods=120).max()

    # ------------------------------------------------------- market momentum
    up4 = ((rets >= 0.04) & (Vl > Vl.shift(1))).sum(axis=1)
    dn4 = ((rets <= -0.04) & (Vl > Vl.shift(1))).sum(axis=1)
    adv, dec = (rets > 0).sum(axis=1), (rets < 0).sum(axis=1)
    newhi = ((Hl >= HI52) & Hl.notna()).sum(axis=1) / Cl.notna().sum(axis=1) * 100
    lo52 = Ll.rolling(252, min_periods=120).min()
    newlo = ((Ll <= lo52) & Ll.notna()).sum(axis=1) / Cl.notna().sum(axis=1) * 100

    tradable = Cl.notna().sum(axis=1).replace(0, np.nan)
    net = ((up4 - dn4) / tradable * 100).fillna(0)

    def mm_at(i, flat=False):
        w = net.iloc[i - 9 + (1 if flat else 0):i + 1]
        return float(w.sum() / 10)

    mm_series = pd.Series([mm_at(i) for i in range(max(10, n - 260), n)], index=idx[max(10, n - 260):n])

    def pct_of(v, upto):
        hist = mm_series.loc[:upto].iloc[-250:]
        return float((hist < v).mean() * 100) if len(hist) > 20 else 50.0

    def zinfo(i, flat=False):
        v = mm_at(i, flat)
        p = pct_of(v, idx[i])
        return v, p, zone(p)

    cuts = {q: float(np.percentile(mm_series.iloc[-250:], q)) for q in (20, 40, 60, 80)}
    mm_hist = []
    for i in range(n - 30, n):
        v, p, zz = zinfo(i)
        mm_hist.append({"d": idx[i].strftime("%Y-%m-%d"), "mm": r(v, 2), "p": r(p, 0), "z": zz["name"], "tone": zz["tone"]})
    last7 = []
    for i in range(n - 7, n):
        v, p, zz = zinfo(i)
        last7.append({"d": idx[i].strftime("%d %b"), "mm": r(v, 2), "p": r(p, 0), "z": zz["name"], "up": int(up4.iloc[i]),
                      "dn": int(dn4.iloc[i]), "flat": r(mm_at(i, True), 2),
                      "breadth": r(adv.iloc[i - 9:i + 1].sum() / max(dec.iloc[i - 9:i + 1].sum(), 1), 2),
                      "hi": r(newhi.iloc[i], 2), "lo": r(newlo.iloc[i], 2)})
    mm_now, mm_pct, z = zinfo(n - 1)
    fv, fp, fz = zinfo(n - 1, True)
    breadth10 = adv.iloc[-10:].sum() / max(dec.iloc[-10:].sum(), 1)
    zones_out = []
    for lo, nm, sz, _ in ZONES:
        zones_out.append({"name": nm, "size": sz, "from": r(cuts.get(lo), 2) if lo > 0 else None})
    momentum = {"mm": r(mm_now, 2), "pct": r(mm_pct, 0), "zone": z, "flat": r(fv, 2), "flat_zone": fz["name"],
                "next": next_session(idx[-1]).strftime("%a %d %b"), "up10": int(up4.iloc[-10:].sum()),
                "dn10": int(dn4.iloc[-10:].sum()), "breadth": r(breadth10, 2), "hi": r(newhi.iloc[-1], 2),
                "lo": r(newlo.iloc[-1], 2), "booking": BOOKING[z["name"]], "zones": zones_out,
                "cuts": {str(k): r(v, 2) for k, v in cuts.items()}, "hist": mm_hist, "last7": last7}

    # ------------------------------------------------------- leaders
    def rs_at(end):
        c = Cl.iloc[:end]
        q = [(c.iloc[-1 - 63 * i] / c.iloc[-1 - 63 * (i + 1)] - 1) if len(c) > 63 * (i + 1) else pd.Series(0, index=c.columns)
             for i in range(4)]
        raw_rs = 0.4 * q[0].fillna(0) + 0.2 * (q[1].fillna(0) + q[2].fillna(0) + q[3].fillna(0))
        return raw_rs.rank(pct=True) * 98 + 1

    def leaders_at(k):
        end = n - k
        last = Cl.iloc[end - 1]
        r1m = last / Cl.iloc[end - 22] - 1
        r3m = last / Cl.iloc[end - 64] - 1
        rs = rs_at(end)
        cond = ((last > E20.iloc[end - 1]) & (E20.iloc[end - 1] > E50.iloc[end - 1])
                & ((r1m >= 0.10) | (r3m >= 0.25)) & (last >= 0.85 * HI52.iloc[end - 1]) & (rs >= 80))
        return set(cond[cond.fillna(False)].index), rs

    groups = {}
    for s in liquid:
        g = sectors.get(s, "Other")
        if g != "Other":
            groups.setdefault(g, []).append(s)
    groups = {g: m for g, m in groups.items() if len(m) >= MIN_GROUP}

    def group_table(k):
        lead, rs = leaders_at(k)
        end = n - k
        r10 = (Cl.iloc[end - 1] / Cl.iloc[end - 11] - 1)
        rows = {}
        for g, mem in groups.items():
            ld = [s for s in mem if s in lead]
            share = len(ld) / len(mem)
            p2w = float((r10[mem] > 0).mean() * 100)
            r2w = float(r10[mem].clip(-0.3, 0.3).mean() * 100)
            verdict = "Hot" if (len(ld) >= 3 or (len(ld) >= 2 and share >= 0.25)) else "Early" if ld else "Quiet"
            score = len(ld) * 2 + share * 10 + p2w / 20 + r2w / 2
            rows[g] = {"leaders": ld, "n": len(mem), "share": share, "p2w": p2w, "r2w": r2w,
                       "verdict": verdict, "score": score}
        order = sorted(rows, key=lambda g: (-(rows[g]["verdict"] == "Hot"), -rows[g]["score"]))
        for i, g in enumerate(order):
            rows[g]["rank"] = i + 1
        return rows, order[:TOP_N], lead, rs

    tables = {k: group_table(k) for k in (0, 5, 10, 15)}
    now, top_now, lead_now, rs_now = tables[0]
    prev, top_prev = tables[5][0], tables[5][1]

    # setup tag for each leader today
    adr = ((Hl / Ll - 1).iloc[-20:].mean()) * 100
    playbook = {}
    for x in main.get("daily", []) + main.get("weekly", []):
        playbook.setdefault(x["s"], []).append(x["setup"])

    def tag(s):
        c, e10, e20 = Cl[s].iloc[-1], E10[s].iloc[-1], E20[s].iloc[-1]
        rng3 = (Hl[s].iloc[-3:].max() - Ll[s].iloc[-3:].min()) / c * 100
        if c >= e20 * 1.15:
            return "extended"
        if rng3 <= max(4.0, 1.3 * adr.get(s, 3)) and abs(c / e10 - 1) <= 0.03:
            return "tight"
        if c >= e20 and (Ll[s].iloc[-3:].min() <= e10 * 1.01 or Ll[s].iloc[-3:].min() <= e20 * 1.02):
            return "pullback"
        return ""

    r1m_all = (Cl.iloc[-1] / Cl.iloc[-22] - 1) * 100

    def stock(s, extra=None):
        d = {"s": s, "name": names.get(s, s), "tag": tag(s), "r1m": r(r1m_all.get(s), 1),
             "rs": int(rs_now.get(s, 0)), "pb": playbook.get(s, [])}
        if extra:
            d.update(extra)
        return d

    def weeks_in_top(g):
        w = 0
        for k in (0, 5, 10, 15):
            if g in tables[k][1]:
                w += 1
            else:
                break
        return w

    def support(g):
        rest = [s for s in groups[g] if s not in lead_now]
        if not rest:
            return "strong"
        a = float((Cl[rest].iloc[-1] > S20[rest].iloc[-1]).mean() * 100)
        return "strong" if a >= 60 else "some" if a >= 40 else "thin"

    top = []
    for g in top_now:
        x = now[g]
        st = sorted((stock(s) for s in x["leaders"]), key=lambda d: -d["rs"])
        buy = [d for d in st if d["tag"] in ("tight", "pullback")]
        sup = support(g)
        bits = [f"{len(x['leaders'])} of its {x['n']} liquid stocks are momentum leaders"]
        if x["p2w"] >= 60:
            bits.append(f"{x['p2w']:.0f}% of the group rose over the last 2 weeks")
        if x["r2w"] >= 4:
            bits.append(f"the group is up {x['r2w']:.1f}% in 2 weeks")
        reason = ", ".join(bits) + ". "
        reason += (f"{len(buy)} leader{'s are' if len(buy) != 1 else ' is'} in a buyable setup now." if buy
                   else "No leader is in a buyable setup yet: wait for a tight day or a pullback.")
        if sup == "thin":
            reason += " The rest of the group is weak, so stick to the leaders."
        top.append({"rank": len(top) + 1, "sector": g, "verdict": x["verdict"], "n": x["n"],
                    "leaders": len(x["leaders"]), "p2w": r(x["p2w"], 0), "r2w": r(x["r2w"], 1),
                    "new": g not in top_prev, "weeks": weeks_in_top(g), "support": sup,
                    "was": prev.get(g, {}).get("rank"), "reason": reason, "stocks": st, "buyable": len(buy)})

    # sectors where most stocks are moving
    r10 = Cl.iloc[-1] / Cl.iloc[-11] - 1
    broad = []
    for g, mem in groups.items():
        if len(mem) < 6:
            continue
        up = int((r10[mem] > 0).sum())
        share = up / len(mem) * 100
        above = float((Cl[mem].iloc[-1] > S20[mem].iloc[-1]).mean() * 100)
        if share >= 60 and above >= 70:
            best = sorted(mem, key=lambda s: -(r1m_all.get(s) or -99))[:5]
            broad.append({"group": g, "n": len(mem), "up": up, "share": r(share, 0), "above20": r(above, 0),
                          "med1m": r(float(r1m_all[mem].median()), 1), "leaders": len(now[g]["leaders"]),
                          "stocks": [stock(s) for s in best]})
    broad.sort(key=lambda b: (-b["share"], -b["above20"]))

    # leaders outside the top groups
    others = []
    for s in lead_now:
        g = sectors.get(s, "Other")
        if g in top_now:
            continue
        others.append(stock(s, {"group": g, "status": now[g]["verdict"] if g in now else "–"}))
    others.sort(key=lambda d: (-d["rs"], -(d["r1m"] or 0)))

    # all groups at a glance
    glance = {"Hot": [], "Early": [], "Quiet": []}
    for g in sorted(now, key=lambda g: now[g]["rank"]):
        was = prev.get(g, {}).get("rank")
        mv = None if was is None else "up" if was - now[g]["rank"] >= 2 else "down" if now[g]["rank"] - was >= 2 else None
        glance[now[g]["verdict"]].append({"sector": g, "rank": now[g]["rank"], "leaders": len(now[g]["leaders"]),
                                          "move": mv})

    # today's sector plan
    ready, watch, avoid = [], [], []
    for t in top:
        buy = [d["s"] for d in t["stocks"] if d["tag"] in ("tight", "pullback")]
        if buy:
            why = f"{t['leaders']} leader{'s' if t['leaders'] != 1 else ''}, {len(buy)} in a buyable setup"
            if t["support"] == "thin":
                why += " (buy only these leaders)"
            elif t["new"]:
                why += ", new in the top 5"
            ready.append({"sector": t["sector"], "why": why, "stocks": buy[:5]})
        else:
            watch.append({"sector": t["sector"], "why": "strong, but no leader in a buyable setup yet"})
    for g in sorted(now, key=lambda g: now[g]["rank"]):
        if g in top_now or len(watch) >= 6:
            continue
        x, was = now[g], prev.get(g, {}).get("rank")
        if x["verdict"] in ("Hot", "Early") and len(x["leaders"]) >= 2 and was and was - x["rank"] >= 2:
            watch.append({"sector": g, "why": f"building: {len(x['leaders'])} leaders, up from No. {was} to No. {x['rank']}"})
    for g in top_prev:
        if g not in top_now and g in now:
            avoid.append({"sector": g, "why": f"dropped out of the top {TOP_N} (No. {prev[g]['rank']} → No. {now[g]['rank']})"})
    for g in now:
        if g in top_now or any(a["sector"] == g for a in avoid):
            continue
        a, b = len(prev.get(g, {}).get("leaders", [])), len(now[g]["leaders"])
        if a - b >= 2:
            avoid.append({"sector": g, "why": f"leaders falling: {a} → {b} in a week"})
    avoid = avoid[:6]

    # ------------------------------------------------------- should you trade?
    ind = raw.get("indices", {})

    def above20(name):
        s = ind.get(name)
        if s is None or len(s) < 30:
            return None
        s = s[s.index <= idx[-1]]
        return bool(s.iloc[-1] > s.iloc[-20:].mean()), bool(s.iloc[-20:].mean() > s.iloc[-25:-5].mean())

    p10 = float((Cl.iloc[-1] > Cl.rolling(10).mean().iloc[-1]).mean() * 100)
    p20 = float((Cl.iloc[-1] > S20.iloc[-1]).mean() * 100)
    p50 = float((Cl.iloc[-1] > Cl.rolling(50).mean().iloc[-1]).mean() * 100)
    # breakouts that happened 5-15 sessions ago: still above the breakout close?
    hi20 = Cl.shift(1).rolling(20).max()
    bo = (Cl > hi20).iloc[n - 15:n - 4]
    bo_n = bo_ok = 0
    for s in liquid:
        col = bo[s]
        if col.any():
            d = col[col].index[0]
            bo_n += 1
            bo_ok += int(Cl[s].iloc[-1] >= Cl[s].loc[d])
    bo_pct = 100 * bo_ok / bo_n if bo_n else 0
    # episodic pivots: gap 8%+ on 3x volume in the last 10 sessions, still above the gap-day low
    gap = (Ol / Cl.shift(1) - 1 >= 0.08) & (Vl >= 3 * Vl.rolling(50).mean().shift(1))
    ep = gap.iloc[-10:]
    ep_n = ep_hold = 0
    for s in liquid:
        if ep[s].any():
            d = ep[s][ep[s]].index[-1]
            ep_n += 1
            ep_hold += int(Cl[s].iloc[-1] >= Ll[s].loc[d])
    lead_prev = tables[5][2]
    mid = above20("Midcap 150")
    trend = [
        {"ok": bool(above20("Nifty 50") and above20("Nifty 50")[0]), "text": "Nifty 50 is above its 20-day average"},
        {"ok": bool(mid and mid[0]), "text": "Midcap 150 is above its 20-day average"},
        {"ok": bool(mid and mid[1]), "text": "Midcap 150's 20-day average is rising"},
        {"ok": bool(above20("Smallcap 250") and above20("Smallcap 250")[0]), "text": "Smallcap 250 is above its 20-day average"},
        {"ok": p20 >= 50, "text": f"{p20:.0f}% of stocks are above their 20-day average (need 50%+)"},
        {"ok": p50 >= 50, "text": f"{p50:.0f}% of stocks are above their 50-day average (need 50%+)"},
    ]
    nh, nl = int((Hl.iloc[-1] >= Hl.rolling(21).max().iloc[-1]).sum()), int((Ll.iloc[-1] <= Ll.rolling(21).min().iloc[-1]).sum())
    bchk = [
        {"ok": mm_pct >= 40, "text": f"Momentum score {mm_now:.2f} is {z['name'].lower()} (better than {mm_pct:.0f}% of the last year; need 40%+)"},
        {"ok": nh > nl, "text": f"1-month highs beat lows: {nh} vs {nl}"},
        {"ok": bo_pct >= 50, "text": f"Breakouts are working: {bo_ok} of {bo_n} recent breakouts still holding ({bo_pct:.0f}%)"},
        {"ok": up4.iloc[-5:].sum() > dn4.iloc[-5:].sum(),
         "text": f"Big up days beat big down days this week: {int(up4.iloc[-5:].sum())} vs {int(dn4.iloc[-5:].sum())}"},
        {"ok": len(lead_now) >= len(lead_prev), "text": f"Momentum leaders growing: {len(lead_now)} now vs {len(lead_prev)} a week ago"},
    ]
    passed = sum(c["ok"] for c in trend + bchk)
    if passed >= 9:
        frame, ftext = "Go", "Good weather. Normal size, take the best setups in the top groups and let winners run."
    elif passed >= 6:
        frame, ftext = "Play small", "Mixed weather. Half size, only the cleanest setups in the top 1-2 groups, book profits faster."
    else:
        frame, ftext = "Sit out", "Bad weather. Stay mostly in cash, protect open trades and wait for breadth to come back."
    tone = {"Go": "good", "Play small": "warn", "Sit out": "bad"}[frame]
    should = {"frame": frame, "text": ftext, "tone": tone, "passed": passed, "total": len(trend) + len(bchk),
              "trend": trend, "breadth": bchk,
              "vitals": {"p10": r(p10, 0), "p20": r(p20, 0), "p50": r(p50, 0), "bo_pct": r(bo_pct, 0), "bo_n": bo_n,
                         "leaders": len(lead_now), "leaders_prev": len(lead_prev), "ep_n": ep_n, "ep_hold": ep_hold,
                         "up5": int(up4.iloc[-5:].sum()), "dn5": int(dn4.iloc[-5:].sum()), "n": len(liquid)},
              "updown": [{"d": idx[i].strftime("%Y-%m-%d"), "up": int(up4.iloc[i]), "dn": int(dn4.iloc[i])}
                         for i in range(n - 20, n)]}

    # ------------------------------------------------------- money flow by segment
    segs = {k: [s for s in v if s in set(liquid)] for k, v in (raw.get("segments") or {}).items()}
    source = "NSE index lists"
    if len(segs) < 4 or min(len(v) for v in segs.values()) < 20:
        tv60 = (Cl * Vl).rolling(60, min_periods=20).median().iloc[-1].sort_values(ascending=False)
        order = list(tv60.index)
        segs = {"Large cap": order[:100], "Mid cap": order[100:250], "Small cap": order[250:500],
                "Micro cap": order[500:750]}
        source = "ranked by traded value (index lists unavailable)"
    seg_names = ["Large cap", "Mid cap", "Small cap", "Micro cap"]
    perf = {}
    for k in seg_names:
        m = rets[segs[k]].iloc[n - 21:].clip(-0.2, 0.2).mean(axis=1).fillna(0)
        m.iloc[0] = 0
        perf[k] = [r(v, 2) for v in (100 * (1 + m).cumprod())]
    TV = (Cl * Vl).fillna(0)
    weeks, shares = [], {k: [] for k in seg_names}
    for w in range(8, 0, -1):
        a, b = n - 5 * w, n - 5 * (w - 1)
        tot = sum(float(TV[segs[k]].iloc[a:b].values.sum()) for k in seg_names) or 1
        weeks.append(idx[b - 1].strftime("%d %b"))
        for k in seg_names:
            shares[k].append(r(float(TV[segs[k]].iloc[a:b].values.sum()) / tot * 100, 1))
    tests = {}
    for k in seg_names:
        m = segs[k]
        tests[k] = {"r1w": float(((Cl[m].iloc[-1] / Cl[m].iloc[-6] - 1) * 100).median()),
                    "r1m": float(((Cl[m].iloc[-1] / Cl[m].iloc[-22] - 1) * 100).median()),
                    "breadth": float((Cl[m].iloc[-1] > S20[m].iloc[-1]).mean() * 100),
                    "flow": shares[k][-1] - float(np.mean(shares[k][-5:-1]))}
    pts = {k: 0 for k in seg_names}
    wins = {k: [] for k in seg_names}
    for t in ("r1w", "r1m", "breadth", "flow"):
        order = sorted(seg_names, key=lambda k: -tests[k][t])
        for i, k in enumerate(order):
            pts[k] += 3 - i
        wins[order[0]].append(t)
    lead_seg = max(seg_names, key=lambda k: pts[k])
    label = {"r1w": "1-week move", "r1m": "1-month move", "breadth": "share above 20-day average",
             "flow": "gain in traded-value share"}
    flow = {"headline": f"Money is going into {lead_seg.lower()}s",
            "sub": f"{lead_seg}s scored {pts[lead_seg]} of 12 points" +
                   (" and led on " + ", ".join(label[w] for w in wins[lead_seg]) + "." if wins[lead_seg] else "."),
            "source": source,
            "segments": [{"name": k, "n": len(segs[k]), "points": pts[k], "r1w": r(tests[k]["r1w"]),
                          "r1m": r(tests[k]["r1m"]), "breadth": r(tests[k]["breadth"], 0),
                          "share": shares[k][-1], "flow": r(tests[k]["flow"], 2), "lead": k == lead_seg}
                         for k in seg_names],
            "perf": {"dates": [d.strftime("%Y-%m-%d") for d in idx[n - 21:]], "series": perf},
            "share": {"weeks": weeks, "series": shares}}

    # ------------------------------------------------------- IPOs
    first = C.notna().idxmax()
    pos = {d: i for i, d in enumerate(idx)}
    top_set = set(top_now)
    # A true IPO is one in docs/ipos.json, or one listed on NSE after that list was last checked.
    # Everything else that is new here is an older company that moved to NSE, so it is left out.
    book = raw.get("ipos") or {"ipos": [], "checked": "9999"}
    ipo_row = {x["sym"]: x for x in book["ipos"] if x.get("sym") and x["type"] != "I"}
    listed = raw.get("listed") or {}
    ipos, moved = [], 0
    for s in C.columns:
        if not C[s].iloc[-1] == C[s].iloc[-1]:
            continue
        f = pos[first[s]]
        row = ipo_row.get(s)
        when = row["list"] if row else listed.get(s, "")
        if not raw.get("sample") and not (row or when > book["checked"]):
            moved += int(f >= 10 and n - f <= 120)
            continue
        if when:
            age = int((idx >= pd.Timestamp(when)).sum())
        elif f >= 10:
            age = n - f
        else:
            continue
        if not 0 < age <= 130:
            continue
        have = n - f
        c = C[s].iloc[f:]
        if (C[s] * V[s]).iloc[f:].median() < MIN_TURNOVER:
            continue
        list_c, last = c.iloc[0], c.iloc[-1]
        hi = H[s].iloc[f:].max()
        off = (1 - last / hi) * 100
        short = have < age - 3      # Yahoo is still missing most of its history
        if short:
            st, note = "New", f"Only {have} day{'s' if have != 1 else ''} of price history in the feed, so its chart can't be judged yet."
        elif age < 5:
            st, note = "New", "Listed in the last few sessions; too early to judge."
        elif last >= list_c and off <= 15:
            st, note = "Strong", "Above its listing-day close and near its high."
        elif last >= 0.9 * list_c and off <= 25:
            st, note = "Basing", "Holding near its listing price, building a base."
        else:
            st, note = "Weak", "Below its listing-day close; leave it for now."
        ipos.append({"s": s, "name": names.get(s, s), "sector": sectors.get(s, "Other"), "status": st, "note": note,
                     "listed": (pd.Timestamp(when) if when else idx[f]).strftime("%d %b"), "days": age,
                     "vs_list": None if short else r((last / list_c - 1) * 100, 1),
                     "ipo": row["hi"] if row else None, "vs_ipo": r((last / row["hi"] - 1) * 100, 1) if row else None,
                     "off_hi": None if short else r(off, 1), "c": r(last), "star": sectors.get(s) in top_set})
    ipos.sort(key=lambda d: ({"Strong": 0, "Basing": 1, "New": 2, "Weak": 3}[d["status"]], d["days"]))

    # IPO stocks (listed in the last ~year) vs the main board
    recent = [s for s in liquid if (s in ipo_row or raw.get("sample")) and n - pos[first[s]] <= 250]
    mainb = [s for s in liquid if s not in set(recent)]
    ivm = None
    if len(recent) >= 10:
        def med(m, k):
            return float(((Cl[m].iloc[-1] / Cl[m].iloc[-1 - k] - 1) * 100).median())
        rows = [("1-week move (median)", med(recent, 5), med(mainb, 5), 0.5),
                ("2-week move (median)", med(recent, 10), med(mainb, 10), 0.75),
                ("Share rising over 2 weeks", float(((Cl[recent].iloc[-1] > Cl[recent].iloc[-11]).mean()) * 100),
                 float(((Cl[mainb].iloc[-1] > Cl[mainb].iloc[-11]).mean()) * 100), 5),
                ("Share above 20-day average", float((Cl[recent].iloc[-1] > S20[recent].iloc[-1]).mean() * 100),
                 float((Cl[mainb].iloc[-1] > S20[mainb].iloc[-1]).mean() * 100), 5)]
        tests_ = []
        ip = mb = 0
        for lab, a, b, th in rows:
            win = "IPOs" if a - b > th else "Main board" if b - a > th else "Even"
            ip += win == "IPOs"
            mb += win == "Main board"
            tests_.append({"label": lab, "ipo": r(a, 1), "main": r(b, 1), "win": win})
        side = "IPOs" if ip > mb else "Main board" if mb > ip else "Even"
        ivm = {"side": side, "n_ipo": len(recent), "n_main": len(mainb), "tests": tests_,
               "headline": {"IPOs": "Recent IPOs are stronger right now", "Main board": "The main board is stronger right now",
                            "Even": "IPOs and the main board are level"}[side],
               "advice": {"IPOs": "Given two setups of the same quality, favour the recent IPO.",
                          "Main board": "Favour main-board setups; take IPOs only when clearly better.",
                          "Even": "No edge either way: pick the cleaner chart."}[side]}

    return {"meta": main["meta"], "momentum": momentum, "should": should, "flow": flow, "top": top,
            "broad": broad, "others": others, "glance": glance,
            "plan": {"ready": ready, "watch": watch, "avoid": avoid, "frame": frame},
            "ipos": ipos, "moved": moved,
            "px": {s: r(C[s].dropna().iloc[-1]) for s in ipo_row if s in C.columns and C[s].notna().any()}, "ivm": ivm, "n_leaders": len(lead_now),
            "rules": {"leader": "RS 80+, price above a rising 20 EMA that is above the 50 EMA, up 10%+ in 1 month "
                                "or 25%+ in 3 months, and within 15% of its 52-week high",
                      "hot": "Hot = 3+ leaders (or 2 that are a quarter of the group) · Early = 1–2 · Quiet = none"}}
