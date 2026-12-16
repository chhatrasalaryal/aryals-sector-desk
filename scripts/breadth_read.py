"""Turn the daily breadth counts into a plain-language read of the market's mood.

Everything is judged against the market's own recent history (percentiles over the
last year), and each signal is checked against what the average stock did next.
"""
import numpy as np
import pandas as pd

FWD = 10   # sessions ahead used for the historical check (~2 weeks)


def _pct_rank(series, value, lookback=250):
    s = series.dropna().iloc[-lookback:]
    return float((s < value).mean() * 100) if len(s) > 30 else 50.0


def _fmt_ret(x):
    return f"{'+' if x >= 0 else ''}{x:.1f}%"


def build(counts, bench, index_pfh=None):
    """counts: dict of daily Series (u45, d45, u20, d20, a20, b20, a50, b50, a200, b200).
    bench: equal-weight index of tradable stocks (Series). index_pfh: Nifty 50 % from 1Y high."""
    df = pd.DataFrame(counts).astype(float)
    tot20, tot50, tot200 = df.a20 + df.b20, df.a50 + df.b50, df.a200 + df.b200
    df["p20"] = df.a20 / tot20.where(tot20 > 200) * 100
    df["p50"] = df.a50 / tot50.where(tot50 > 200) * 100
    df["p200"] = df.a200 / tot200.where(tot200 > 200) * 100
    df["net5"] = (df.u45 - df.d45).rolling(5).sum()
    df["u45_5"] = df.u45.rolling(5).mean()
    df["d45_5"] = df.d45.rolling(5).mean()
    df["dp20_5"] = df.p20 - df.p20.shift(5)
    df["dp20_10"] = df.p20 - df.p20.shift(10)
    df = df.dropna(subset=["p20", "p50"])
    if len(df) < 60:
        return None
    b = bench.reindex(df.index).ffill()
    df["fwd"] = (b.shift(-FWD) / b - 1) * 100
    t = df.iloc[-1]

    pr = {k: _pct_rank(df[k], t[k]) for k in ("p20", "p50", "p200", "net5", "u45_5", "d45_5", "dp20_10")}

    def analog(mask, label):
        """What the average stock did over the next ~2 weeks on similar past days."""
        past = df[mask].iloc[:-FWD] if len(df) > FWD else df.iloc[0:0]
        past = past["fwd"].dropna()
        # skip days right next to each other so one episode isn't counted ten times
        keep, last = [], None
        for d in past.index:
            if last is None or (df.index.get_loc(d) - df.index.get_loc(last)) >= 5:
                keep.append(d)
                last = d
        past = past.loc[keep]
        if len(past) < 4:
            return None
        return {"label": label, "n": int(len(past)), "avg": round(float(past.mean()), 1),
                "up": int(round((past > 0).mean() * 100))}

    notes = []

    def note(tone, title, text):
        notes.append({"tone": tone, "title": title, "text": text})

    # ---------------- where breadth stands
    p20, p50, p200 = t.p20, t.p50, t.p200
    note("bad" if p20 < 35 else "good" if p20 > 65 else "warn", "Short term",
         f"{p20:.0f}% of stocks are above their 20-day average, lower than {100 - pr['p20']:.0f}% of days in the past year."
         if pr["p20"] < 50 else
         f"{p20:.0f}% of stocks are above their 20-day average, higher than {pr['p20']:.0f}% of days in the past year.")
    if p200 < 40:
        note("bad", "Long-term backdrop",
             f"Only {p200:.0f}% of stocks are above their 200-day average: most stocks are still in long-term downtrends. "
             "Rallies are for trading, not for holding long.")
    elif p200 > 60:
        note("good", "Long-term backdrop",
             f"{p200:.0f}% of stocks are above their 200-day average: the long-term trend is healthy for most stocks.")
    else:
        note("warn", "Long-term backdrop", f"{p200:.0f}% of stocks are above their 200-day average: a mixed long-term picture.")

    # ---------------- direction of change
    d5, d10 = t.dp20_5, t.dp20_10
    if d10 <= -15 or d5 <= -12:
        note("bad", "Breadth is falling fast",
             f"The share above the 20-day average dropped {abs(d5):.0f} points in the last 5 days ({abs(d10):.0f} over 2 weeks). "
             "Stocks are slipping under their short-term averages one after another.")
    elif d10 >= 15 or d5 >= 12:
        note("good", "Breadth is improving fast",
             f"The share above the 20-day average rose {d10:.0f} points in 2 weeks. More and more stocks are turning up.")
    elif abs(d10) >= 6:
        note("warn" if d10 < 0 else "good", "Breadth is " + ("weakening" if d10 < 0 else "improving"),
             f"The share above the 20-day average is {'down' if d10 < 0 else 'up'} {abs(d10):.0f} points over 2 weeks.")

    # ---------------- big movers: buyers vs sellers
    up5, dn5 = df.u45.iloc[-5:].sum(), df.d45.iloc[-5:].sum()
    red_days = int((df.u45.iloc[-5:] < df.d45.iloc[-5:]).sum())
    if dn5 > up5 * 1.3 or red_days >= 3:
        note("bad", "Sellers in control of the big moves",
             f"In the last 5 sessions {int(dn5)} stocks fell 4.5%+ in a day against {int(up5)} that rose 4.5%+; "
             f"sellers won {red_days} of those 5 days.")
    elif up5 > dn5 * 1.5:
        lat = df.u45.iloc[-1] < df.d45.iloc[-1]
        note("warn" if lat else "good", "Buyers still active underneath",
             f"In the last 5 sessions {int(up5)} stocks jumped 4.5%+ in a day against {int(dn5)} that fell that much"
             + (" — but today sellers edged ahead, so watch whether that holds." if lat else "."))

    # ---------------- divergence: index near highs, most stocks not
    if index_pfh is not None and index_pfh > -4 and p50 < 45:
        note("bad", "Narrow market",
             f"The Nifty 50 is only {abs(index_pfh):.1f}% below its 1-year high, yet only {p50:.0f}% of stocks are above their "
             "50-day average. A handful of large caps are holding the index up while most stocks lag: a classic warning sign.")

    # ---------------- thrust / overheating / washout
    lo_10 = df.p20.iloc[-10:].min()
    thrust = lo_10 < 30 and p20 >= 60
    if thrust:
        note("good", "Breadth thrust",
             f"The share above the 20-day average jumped from {lo_10:.0f}% to {p20:.0f}% within 2 weeks. "
             "Moves like this often mark the start of a new up-leg.")
    greedy = pr["p20"] >= 85 and pr["u45_5"] >= 80
    if greedy:
        note("warn", "Getting greedy",
             f"Breadth and the number of 4.5%+ jumps are both near the top of their 1-year range. "
             "The easy money in this move may be made: don't chase extended stocks, tighten stops.")
    washout = pr["p20"] <= 10 and pr["d45_5"] >= 80
    if washout:
        note("warn", "Washed out",
             "Very few stocks are above their 20-day average and big down days are near a 1-year high. "
             "Selling this intense tends to exhaust itself; look for a turn rather than selling more.")
    if t.u20 >= max(8, df.u20.iloc[-250:].quantile(0.8)) and t.d20 <= 3:
        note("good", "Momentum pockets",
             f"{int(t.u20)} stocks are up 20%+ in 5 days: strong momentum is still showing up in individual names.")

    # ---------------- the mood
    score = (pr["p20"] - 50) * 0.35 + (pr["p50"] - 50) * 0.25 + (pr["net5"] - 50) * 0.2 + (pr["dp20_10"] - 50) * 0.2
    if greedy:
        mood, tone = "Greedy", "warn"
    elif washout or (pr["p20"] <= 15 and pr["p50"] <= 20):
        mood, tone = "Stressed", "bad"
    elif score <= -15:
        mood, tone = "Cautious", "bad"
    elif score >= 15 or thrust:
        mood, tone = "Constructive", "good"
    else:
        mood, tone = "Mixed", "warn"
    head = {
        "Greedy": "The market is getting greedy",
        "Stressed": "The market is under stress",
        "Cautious": "Be cautious: breadth is weak and weakening" if min(d5, d10) < -3 else "Be cautious: breadth is weak",
        "Constructive": "Breadth supports buying" if not thrust else "A breadth thrust is underway",
        "Mixed": "Mixed signals: no clear edge",
    }[mood]
    action = {
        "Greedy": "Hold winners with trailing stops, book part of big gains, and skip stocks far above their 10/20 EMA.",
        "Stressed": "Stay mostly in cash. Build a watchlist of stocks holding up best; they lead the next rally.",
        "Cautious": "Half size or less, only the tightest setups in the strongest groups, and book profits faster.",
        "Constructive": "Normal size on clean setups in the leading groups; let winners run.",
        "Mixed": "Small size, A-grade setups only, and wait for breadth to pick a direction.",
    }[mood]

    # ---------------- history check
    hist = []
    band = 7.5
    a = analog((df.p20 - p20).abs() <= band, f"days when {p20 - band:.0f}–{p20 + band:.0f}% of stocks were above the 20-day average")
    if a:
        hist.append(a)
    if d10 <= -10:
        a = analog(df.dp20_10 <= d10 * 0.7, f"days when breadth had dropped {abs(d10) * 0.7:.0f}+ points in 2 weeks")
        if a:
            hist.append(a)
    elif d10 >= 10:
        a = analog(df.dp20_10 >= d10 * 0.7, f"days when breadth had risen {d10 * 0.7:.0f}+ points in 2 weeks")
        if a:
            hist.append(a)
    base = df["fwd"].iloc[:-FWD].dropna()
    base_avg = round(float(base.mean()), 1) if len(base) else None
    base_up = int(round((base > 0).mean() * 100)) if len(base) else None

    return {"mood": mood, "tone": tone, "headline": head, "action": action, "notes": notes,
            "history": hist, "base": {"avg": base_avg, "up": base_up, "days": int(len(base))},
            "levels": {"p20": round(p20, 1), "p50": round(p50, 1), "p200": round(p200, 1),
                       "d5": round(d5, 1), "d10": round(d10, 1), "pr20": round(pr["p20"])},
            "fwd_days": FWD}


def add_breakouts(read, vitals):
    """Add the breakout follow-through signal from the momentum page."""
    if not read or not vitals or not vitals.get("bo_n"):
        return read
    pct, n = vitals["bo_pct"], vitals["bo_n"]
    if pct < 40:
        read["notes"].append({"tone": "bad", "title": "Breakouts are failing",
                              "text": f"Only {pct:.0f}% of the {n} stocks that broke to a 20-day high 1–3 weeks ago are still above "
                                      "their breakout price. Wait for a breakout to hold a day or two before buying."})
    elif pct >= 60:
        read["notes"].append({"tone": "good", "title": "Breakouts are working",
                              "text": f"{pct:.0f}% of the {n} recent breakouts are still above their breakout price: buyers are following through."})
    else:
        read["notes"].append({"tone": "warn", "title": "Breakouts are hit and miss",
                              "text": f"{pct:.0f}% of the {n} recent breakouts are holding. Be picky and use tight stops."})
    return read
