"""Download the NSE stock list, sector map and daily prices.

Runs on GitHub Actions. Sources (all free, no keys):
  * NSE equity list (EQ series)            -> every listed stock
  * niftyindices.com constituent CSVs      -> NSE industry for index stocks
  * Yahoo Finance (via yfinance)           -> daily OHLCV + finer industry names
"""
import io
import json
import os
import time

import pandas as pd
import requests
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "text/csv,*/*"}

EQUITY_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]
INDEX_LISTS = [  # broad lists that carry an "Industry" column
    "ind_niftytotalmarket_list.csv",
    "ind_niftymicrocap250_list.csv",
    "ind_nifty500list.csv",
]
# Market-cap segments (official NSE index lists)
SEGMENT_LISTS = {"Large cap": "ind_nifty100list.csv", "Mid cap": "ind_niftymidcap150list.csv",
                 "Small cap": "ind_niftysmallcap250list.csv", "Micro cap": "ind_niftymicrocap250_list.csv"}
# Yahoo symbols for the index strip; first one that returns data wins.
INDEX_TICKERS = {
    "Nifty 50": ["^NSEI"],
    "Nifty 500": ["^CRSLDX"],
    "Midcap 150": ["NIFTYMIDCAP150.NS", "^NSEMDCP150", "NIFTY_MIDCAP_100.NS"],
    "Smallcap 250": ["NIFTYSMLCAP250.NS", "^CNXSC", "NIFTY_SMLCAP_100.NS"],
    "Nifty Bank": ["^NSEBANK"],
    "India VIX": ["^INDIAVIX"],
}
LISTED = {}
MAX_NEW_INDUSTRY_LOOKUPS = int(os.environ.get("MAX_INDUSTRY_LOOKUPS", "1600"))


def _get(url, tries=3):
    s = requests.Session()
    s.headers.update(UA)
    for i in range(tries):
        try:
            r = s.get(url, timeout=40)
            if r.ok and len(r.text) > 200:
                return r.text
        except requests.RequestException:
            pass
        time.sleep(2 + 3 * i)
    return None


def nse_universe():
    """{symbol: company name} for every EQ-series stock on the NSE."""
    for url in EQUITY_URLS:
        txt = _get(url)
        if not txt:
            continue
        df = pd.read_csv(io.StringIO(txt))
        df.columns = [c.strip().upper() for c in df.columns]
        df = df[df["SERIES"].astype(str).str.strip() == "EQ"]
        when = next((c for c in df.columns if "DATE OF LISTING" in c), None)
        if when:  # {symbol: listing date}, used to tell new IPOs from old companies
            t = pd.to_datetime(df[when].astype(str).str.strip(), format="%d-%b-%Y", errors="coerce")
            LISTED.update({s: d.strftime("%Y-%m-%d") for s, d in zip(df["SYMBOL"].str.strip(), t) if d == d})
        return dict(zip(df["SYMBOL"].str.strip(), df["NAME OF COMPANY"].str.strip()))
    return {}


def nse_industries():
    """{symbol: NSE industry} from the niftyindices constituent files."""
    out, names = {}, {}
    for f in INDEX_LISTS:
        txt = _get("https://niftyindices.com/IndexConstituent/" + f)
        if not txt:
            continue
        df = pd.read_csv(io.StringIO(txt))
        df.columns = [c.strip() for c in df.columns]
        for _, r in df.iterrows():
            sym = str(r.get("Symbol", "")).strip()
            if sym and sym not in out:
                out[sym] = str(r.get("Industry", "Other")).strip()
                names[sym] = str(r.get("Company Name", sym)).strip()
    return out, names


def nse_segments():
    """{segment: [symbols]} from the niftyindices lists; empty if blocked."""
    out = {}
    for seg, f in SEGMENT_LISTS.items():
        txt = _get("https://niftyindices.com/IndexConstituent/" + f)
        if not txt:
            continue
        df = pd.read_csv(io.StringIO(txt))
        df.columns = [c.strip() for c in df.columns]
        if "Symbol" in df.columns:
            out[seg] = [str(x).strip() for x in df["Symbol"]]
    return out


def yahoo_industries(symbols):
    """Finer industry names from Yahoo, cached in data/industry_cache.json."""
    path = os.path.join(DATA, "industry_cache.json")
    cache = {}
    if os.path.exists(path):
        with open(path) as fh:
            cache = json.load(fh)
    todo = [s for s in symbols if s not in cache][:MAX_NEW_INDUSTRY_LOOKUPS]
    fails = 0
    for s in todo:
        try:
            info = yf.Ticker(s + ".NS").info or {}
            cache[s] = info.get("industry") or ""
            fails = 0
        except Exception:  # rate limit or missing symbol
            fails += 1
            if fails >= 15:
                break
        time.sleep(0.25)
    with open(path, "w") as fh:
        json.dump(cache, fh, indent=0, sort_keys=True)
    return cache


def download_prices(symbols, period="2y", chunk=150):
    """Wide OHLCV frames: {'Open': df, 'High': df, ...}, columns = NSE symbols."""
    parts = {k: [] for k in ("Open", "High", "Low", "Close", "Volume")}
    for i in range(0, len(symbols), chunk):
        batch = [s + ".NS" for s in symbols[i:i + chunk]]
        for attempt in range(3):
            try:
                df = yf.download(batch, period=period, interval="1d", auto_adjust=True,
                                 group_by="column", threads=True, progress=False)
                break
            except Exception:
                time.sleep(5 * (attempt + 1))
        else:
            continue
        if df is None or df.empty:
            continue
        if not isinstance(df.columns, pd.MultiIndex):  # single ticker edge case
            df.columns = pd.MultiIndex.from_product([df.columns, batch])
        for k in parts:
            if k in df.columns.get_level_values(0):
                sub = df[k].copy()
                sub.columns = [c.replace(".NS", "") for c in sub.columns]
                parts[k].append(sub)
        time.sleep(1)
    out = {}
    for k, frames in parts.items():
        w = pd.concat(frames, axis=1) if frames else pd.DataFrame()
        w = w.loc[:, ~w.columns.duplicated(keep="last")]
        out[k] = by_date(w)
    return out


def by_date(df):
    """One row per calendar day. Yahoo sometimes stamps the same session with different
    times of day for different stocks, which would split one day into two rows."""
    if not len(df):
        return df
    ix = pd.to_datetime(df.index)
    if ix.tz is not None:
        ix = ix.tz_convert("Asia/Kolkata").tz_localize(None)
    df = df.copy()
    df.index = ix.normalize()
    return df.groupby(level=0).last().sort_index()


def missing_symbols(prices, symbols):
    c = prices["Close"]
    return [s for s in symbols if s not in c.columns or c[s].notna().sum() == 0]


def download_with_retry(symbols):
    """Download, then retry whatever came back empty (Yahoo sometimes throttles)."""
    prices = download_prices(symbols)
    for attempt in range(2):
        miss = missing_symbols(prices, symbols)
        print(f"prices: {len(symbols) - len(miss)} of {len(symbols)} stocks downloaded")
        if len(miss) <= 0.05 * len(symbols):
            break
        time.sleep(45 * (attempt + 1))
        extra = download_prices(miss, chunk=50)
        for k in prices:
            if len(extra[k].columns):
                prices[k] = pd.concat([prices[k], extra[k]], axis=1)
                prices[k] = by_date(prices[k].loc[:, ~prices[k].columns.duplicated(keep="last")])
    return prices


def download_indices():
    out = {}
    for name, cands in INDEX_TICKERS.items():
        for t in cands:
            try:
                df = yf.download(t, period="2y", interval="1d", auto_adjust=True, progress=False)
            except Exception:
                continue
            if df is not None and len(df) > 60:
                c = df["Close"]
                if isinstance(c, pd.DataFrame):
                    c = c.iloc[:, 0]
                out[name] = by_date(c.to_frame()).iloc[:, 0].dropna()
                break
    return out


def _cache(name, value=None):
    """Read or write a JSON copy in data/, used when NSE blocks the download."""
    path = os.path.join(DATA, name)
    if value is not None:
        with open(path, "w") as fh:
            json.dump(value, fh, indent=0, sort_keys=True)
        return value
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return None


def load_all():
    universe = nse_universe()
    if len(universe) > 1000:
        _cache("universe.json", universe)
        print(f"NSE stock list: {len(universe)} stocks (fresh)")
    else:
        universe = _cache("universe.json") or {}
        print(f"NSE stock list blocked; using saved copy ({len(universe)} stocks)")
    nse_ind, idx_names = nse_industries()
    segs = nse_segments()
    if len(nse_ind) > 500 and len(segs) == 4:
        _cache("nse_lists.json", {"industries": nse_ind, "names": idx_names, "segments": segs})
    else:
        saved = _cache("nse_lists.json") or {}
        nse_ind = nse_ind if len(nse_ind) > 500 else saved.get("industries", nse_ind)
        idx_names = idx_names or saved.get("names", {})
        segs = segs if len(segs) == 4 else saved.get("segments", segs)
        print("NSE index lists blocked; using saved copy" if saved else "NSE index lists blocked; no saved copy yet")
    if not universe:
        universe = idx_names
    if not universe:
        raise SystemExit("Could not download the NSE stock list and no saved copy exists.")
    symbols = sorted(universe)
    prices = download_with_retry(symbols)
    indices = download_indices()
    try:
        import nse_fill
        prices, indices = nse_fill.fill(prices, indices)
    except Exception as e:      # an extra: the completeness check in build.py still decides whether to publish
        print("::warning::not filled from NSE:", repr(e))
    # only look up finer industries for stocks that actually trade
    c = prices["Close"]
    liquid = [s for s in c.columns if c[s].notna().sum() > 60]
    yind = yahoo_industries(liquid)
    with open(os.path.join(DATA, "sector_overrides.json")) as fh:
        overrides = json.load(fh)
    sectors = {}
    for s in symbols:
        sectors[s] = (overrides.get(s) or yind.get(s) or nse_ind.get(s) or "Other").strip()
    vix = indices.pop("India VIX", None)     # a fear gauge, not an index to rank
    return {"names": universe, "sectors": sectors, "prices": prices, "indices": indices, "vix": vix,
            "segments": segs, "listed": LISTED}
