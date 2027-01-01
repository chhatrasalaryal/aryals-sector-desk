"""Official closes that keep the index strip (docs/tape.js) honest. Writes docs/world.json.

Upstox's world indices can stop before the close and sit a few points off. This saves the last finished session's
close and the one before it (Yahoo), and GIFT Nifty's own day change (NSE); the strip corrects itself with them.

    python scripts/world.py
"""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import yfinance as yf

from web import N, ROOT, get_json

OUT = os.path.join(ROOT, "docs", "world.json")
TICKERS = {"Dow Jones": "^DJI", "S&P 500": "^GSPC", "Nasdaq": "^IXIC", "Nikkei": "^N225", "Hang Seng": "^HSI", "FTSE 100": "^FTSE"}


def secs(x):
    """Yahoo's times arrive as seconds or as a Timestamp, depending on the version."""
    return x.timestamp() if hasattr(x, "timestamp") else x


def gift(g):
    """NSE's {LASTPRICE, DAYCHANGE, TIMESTMP} as {c: last price, p: the close NSE measures from, t: time in ms}."""
    t = datetime.strptime(g["TIMESTMP"], "%d-%b-%Y %H:%M").replace(tzinfo=ZoneInfo("Asia/Kolkata"))
    c, ch = float(g["LASTPRICE"]), float(g["DAYCHANGE"])
    if c <= 0 or abs(ch / c) > 0.15:
        raise ValueError(g)
    return {"c": c, "p": round(c - ch, 2), "t": int(t.timestamp() * 1000)}


def finished(closes, meta, now):
    """Last finished session: {d: its date, c: close, p: close before it, t: time in ms}. closes = {date: close}."""
    tz = ZoneInfo(meta["exchangeTimezoneName"])
    last = datetime.fromtimestamp(secs(meta["regularMarketTime"]), tz)
    end = (meta.get("currentTradingPeriod") or {}).get("regular")
    end = secs(end["end"]) if isinstance(end, dict) and "end" in end else None
    # 20 minutes' grace: Yahoo runs up to 15 minutes late for some exchanges
    open_now = last.date() == now.astimezone(tz).date() and (end is None or now.timestamp() < end + 1200)
    days = sorted(d for d in closes if d < last.date())
    if open_now:
        d, c, t = days[-1], closes[days[-1]], None
        days = days[:-1]
    else:
        d, c, t = last.date(), float(meta["regularMarketPrice"]), int(last.timestamp() * 1000)
    p = closes[days[-1]]
    if (d - days[-1]).days > 6 or abs(c / p - 1) > 0.15:
        raise ValueError(f"closes do not line up: {days[-1]} {p} -> {d} {c}")
    return {"d": d.isoformat(), "c": round(c, 2), "p": round(p, 2), "t": t}


def main():
    now = datetime.now(timezone.utc)
    try:
        with open(OUT) as fh:
            out = json.load(fh)
    except (OSError, ValueError):
        out = {}
    for name, tk in TICKERS.items():        # each on its own: a failure keeps that index's last good close
        try:
            y = yf.Ticker(tk)
            h = y.history(period="1mo", interval="1d", auto_adjust=False)["Close"].dropna()
            new = finished({i.date(): float(v) for i, v in h.items()}, y.get_history_metadata(), now)
            if new["d"] >= out.get(name, {}).get("d", ""):
                out[name] = new if new["t"] or new["d"] != out.get(name, {}).get("d") else {**new, "t": out[name].get("t")}
            print(name, out[name])
        except Exception as e:
            print(f"::warning::{name} kept as it was:", repr(e))
    try:
        out["GIFT Nifty"] = gift(get_json(N + "/api/marketStatus", N + "/")["giftnifty"])
        print("GIFT Nifty", out["GIFT Nifty"])
    except Exception as e:
        print("::warning::GIFT Nifty kept as it was:", repr(e))
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=0, sort_keys=True)


if __name__ == "__main__":
    main()
