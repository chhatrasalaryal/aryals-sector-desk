"""Upstox's instrument codes for the ticker at the top of every page (docs/tape.js).

Crude oil, gold and silver are futures, so their codes change with every expiry: the next few contracts are kept
and the page picks the right one. Writes docs/tape.json. Codes only, never Upstox prices.
"""
import gzip
import json
import os
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "tape.json")
URL = "https://assets.upstox.com/market-quote/instruments/exchange/%s.json.gz"
METALS = ("CRUDEOIL", "GOLD", "SILVER", "NATURALGAS")


def load(name):
    res = requests.get(URL % name, timeout=60)
    res.raise_for_status()
    body = res.content
    return json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)


def futures(rows, now):
    out = {m: [] for m in METALS}
    for x in rows:
        m = x.get("underlying_symbol") or x.get("asset_symbol")
        if x.get("instrument_type") == "FUT" and m in out and int(x.get("expiry") or 0) > now:
            out[m].append([x["instrument_key"], int(x["expiry"])])
    return {m: sorted(v, key=lambda a: a[1])[:4] for m, v in out.items()}


def main():
    glob = {x["instrument_key"]: [x.get("name") or x.get("trading_symbol"), x.get("latency")] for x in load("global")}
    fut = futures(load("MCX"), time.time() * 1000)
    idx = sorted(x["instrument_key"] for n in ("NSE", "BSE") for x in load(n) if x.get("segment") in ("NSE_INDEX", "BSE_INDEX"))
    for k, v in glob.items():
        print(k, v)
    print(json.dumps(fut))
    print([k for k in idx if any(w in k.upper() for w in ("SENSEX", "NIFTY 50", "BANK", "FIN", "MID", "NEXT", "VIX"))])
    if not fut["CRUDEOIL"] or not fut["GOLD"]:
        raise SystemExit("no crude oil or gold contracts in Upstox's MCX list")
    with open(OUT, "w") as fh:
        json.dump({"global": glob, "mcx": fut}, fh, indent=0, sort_keys=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:      # keep the saved codes; they stay good for months
        print("::warning::ticker codes not refreshed:", repr(e))
        sys.exit(0)
