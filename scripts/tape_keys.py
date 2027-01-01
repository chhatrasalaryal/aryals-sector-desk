"""Upstox's instrument codes for the ticker at the top of every page (docs/tape.js).

Crude oil, gold, silver and USD/INR are futures, so their codes change with every expiry: the next few contracts are kept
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
FUTS = ("CRUDEOIL", "GOLD", "SILVER", "USDINR")


def load(name):
    res = requests.get(URL % name, timeout=60)
    res.raise_for_status()
    body = res.content
    return json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)


def futures(rows, now):
    """{name: [[code, expiry], ...]}, nearest first. USD/INR futures trade on NSE, the rest on MCX."""
    out = {m: [] for m in FUTS}
    for x in rows:
        m = x.get("underlying_symbol") or x.get("asset_symbol")
        if x.get("instrument_type") == "FUT" and m in out and x.get("segment") in ("MCX_FO", "NCD_FO") and int(x.get("expiry") or 0) > now:
            out[m].append([x["instrument_key"], int(x["expiry"])])
    return {m: sorted(v, key=lambda a: a[1])[:14 if m == "USDINR" else 4] for m, v in out.items()}


def main():
    fut = futures(load("MCX") + load("NSE"), time.time() * 1000)
    print(json.dumps(fut))
    lost = [m for m in FUTS if not fut[m]]
    if lost:
        raise RuntimeError("no contracts found for " + ", ".join(lost))
    with open(OUT, "w") as fh:
        json.dump(fut, fh, indent=0, sort_keys=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:      # keep the saved codes; they stay good for months
        print("::warning::ticker codes not refreshed:", repr(e))
        sys.exit(0)
