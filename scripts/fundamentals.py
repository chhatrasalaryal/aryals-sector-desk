"""Company numbers from Yahoo (P/E, ROE, growth, debt), kept in docs/fund.json.

Yahoo needs one call per stock, so each run refreshes only the stocks whose numbers are missing or oldest.
Set FUND_PER_RUN to change how many. A failure here never stops the daily update.
"""
import json
import os
import time
from datetime import date

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "fund.json")
COLS = ["d", "mcap", "pe", "pb", "roe", "rev", "eps", "opm", "de", "promo"]
PER_RUN = int(os.environ.get("FUND_PER_RUN", "150"))
SECONDS = int(os.environ.get("FUND_SECONDS", "240"))


def pick(info):
    def g(k, mult=1.0, nd=1):
        x = info.get(k)
        try:
            x = float(x) * mult
        except (TypeError, ValueError):
            return None
        return round(x, nd) if abs(x) < 1e12 and x == x else None
    return [g("marketCap", 1e-7, 0), g("trailingPE"), g("priceToBook"), g("returnOnEquity", 100), g("revenueGrowth", 100),
            g("earningsGrowth", 100), g("operatingMargins", 100), g("debtToEquity", 0.01, 2), g("heldPercentInsiders", 100)]


def update(symbols, first=()):
    """symbols = every tradable stock; first = ones to refresh before the rest (today's setups)."""
    import yfinance as yf
    try:
        with open(PATH) as fh:
            by = json.load(fh)["by"]
    except (OSError, ValueError, KeyError):
        by = {}
    today, keep = date.today().isoformat(), set(symbols)
    by = {s: v for s, v in by.items() if s in keep}
    age = lambda s: by[s][0] if s in by else ""  # noqa: E731
    todo = [s for s in first if s in keep and not age(s)]
    todo += sorted((s for s in symbols if s not in set(todo) and age(s) != today), key=lambda s: (age(s), s))
    t0, fails, done = time.time(), 0, 0
    for s in todo[:PER_RUN]:
        if fails >= 12 or time.time() - t0 > SECONDS:
            break
        try:
            info = yf.Ticker(s + ".NS").info or {}
            row = pick(info)
            if any(x is not None for x in row):
                by[s] = [today] + row
                done += 1
            fails = 0
        except Exception:
            fails += 1
        time.sleep(0.2)
    text = json.dumps({"cols": COLS, "by": dict(sorted(by.items()))}, separators=(",", ":"), allow_nan=False)
    with open(PATH, "w") as fh:
        fh.write(text)
    print(f"fundamentals: {done} refreshed, {len(by)} of {len(symbols)} stocks have numbers")
