"""Fill closes Yahoo has not published yet from NSE's own end-of-day files.

Late in the evening Yahoo often has the newest session for only a few dozen stocks. NSE's files have all of them,
so blanks in the last few sessions are filled from there. Yahoo's numbers are never overwritten, and a stock is
filled only if NSE's previous close agrees with Yahoo's, so a split or bonus can not slip in as a fake jump.
"""
import csv
import io
from datetime import datetime, timedelta, timezone

import pandas as pd

import ipos
from web import A, get

IST = timezone(timedelta(hours=5, minutes=30))
COLS = {"Open": "OPEN_PRICE", "High": "HIGH_PRICE", "Low": "LOW_PRICE", "Close": "CLOSE_PRICE", "Volume": "TTL_TRD_QNTY"}


def table(text):
    r = list(csv.reader(io.StringIO(text), skipinitialspace=True))
    head = [c.strip() for c in r[0]]
    return [dict(zip(head, (c.strip() for c in q))) for q in r[1:] if len(q) >= len(head)]


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def stocks(d):
    """{symbol: {Open.., Volume, prev}} for one session, or None (holiday, or not out yet)."""
    t = get(f"{A}/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv")
    if not t or "CLOSE_PRICE" not in t[:400]:
        return None
    out = {}
    for q in table(t):
        if q["SERIES"] not in ("EQ", "BE") or (q["SYMBOL"] in out and q["SERIES"] != "EQ"):
            continue
        if ipos.iso(q["DATE1"]) != d.isoformat():      # on holidays NSE serves the previous session's file again
            return None
        v = {k: num(q[c]) for k, c in COLS.items()}
        v["prev"] = num(q["PREV_CLOSE"])
        if None not in v.values() and v["Close"] > 0 and v["prev"] > 0:
            out[q["SYMBOL"]] = v
    return out or None


def indices(d):
    """{lower-case index name: (close, previous close)}"""
    t = get(f"{A}/content/indices/ind_close_all_{d:%d%m%Y}.csv")
    if not t or "Closing Index Value" not in t[:400]:
        return {}
    out = {}
    for q in table(t):
        c, ch = num(q["Closing Index Value"]), num(q.get("Points Change"))
        if c and ch is not None:
            out[q["Index Name"].lower()] = (c, c - ch)
    return out


def fill(prices, idx, now=None):
    """Returns (prices, idx) with the blanks of the last five weekdays filled."""
    now = now or datetime.now(IST)
    days, d = [], now.date()
    if (now.hour, now.minute) < (15, 45):
        d -= timedelta(days=1)
    while len(days) < 5:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    for d in reversed(days):
        t = pd.Timestamp(d)
        close = prices["Close"]
        row = close.loc[t] if t in close.index else pd.Series(float("nan"), index=close.columns)
        before = close.loc[close.index < t]
        if not len(before) or row.notna().sum() >= 0.97 * before.iloc[-1].notna().sum():
            continue
        day = stocks(d)
        if not day:
            print(f"NSE file for {d}: none (holiday, or not out yet)")
            continue
        last, put, odd = before.iloc[-1], {k: {} for k in COLS}, 0
        for s in row.index[row.isna()]:
            x = day.get(s)
            if not x:
                continue
            if not last[s] == last[s] or abs(x["prev"] / last[s] - 1) > 0.01:
                odd += 1
                continue
            for k in COLS:
                put[k][s] = x[k]
        for k in COLS:
            df = prices[k].copy()
            new = (df.loc[t] if t in df.index else pd.Series(float("nan"), index=df.columns)).astype(float)
            new.update(pd.Series(put[k], dtype=float))
            df.loc[t] = new
            prices[k] = df.sort_index()
        print(f"{d}: Yahoo had {int(row.notna().sum())} closes, {len(put['Close'])} filled from NSE, {odd} left blank (previous close differs)")
    for d in reversed(days):
        t = pd.Timestamp(d)
        need = [n for n, s in idx.items() if len(s) and s.index[-1] < t and t in prices["Close"].index]
        if not need:
            continue
        x = indices(d)
        for n in need:
            hit = next((x[k] for k in (n.lower(), "nifty " + n.lower()) if k in x), None)
            if hit and abs(hit[1] / idx[n].iloc[-1] - 1) < 0.005:
                idx[n] = pd.concat([idx[n], pd.Series([hit[0]], index=[t])])
                print(f"{d}: {n} filled from NSE")
            else:
                print(f"::warning::{d}: {n} has no close from Yahoo or NSE")
    return prices, idx
