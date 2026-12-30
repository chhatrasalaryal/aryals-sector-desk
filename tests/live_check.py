"""Check the Live page's sums against the end-of-day build.

Takes a checkout of the "stock-data" branch, hides the last session, feeds that session's candles to
docs/live-core.js as if they were live quotes, and compares with what build.py published for it.

    python tests/live_check.py <stock-data folder>
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import live_base  # noqa: E402

folder = sys.argv[1]
data = json.load(open(os.path.join(ROOT, "docs", "data.json")))
fr = {k: {} for k in "ohlcv"}
for f in os.listdir(os.path.join(folder, "c")):
    x = json.load(open(os.path.join(folder, "c", f)))
    for k in fr:
        fr[k][x["s"]] = pd.Series(x[k], index=pd.to_datetime(x["d"]), dtype=float)
P = {n: pd.DataFrame(fr[k]).sort_index() for n, k in (("Open", "o"), ("High", "h"), ("Low", "l"), ("Close", "c"), ("Volume", "v"))}
day = P["Close"].index[-1]
assert day.strftime("%Y-%m-%d") == data["meta"]["as_of_iso"], "stock-data and data.json are from different days"
syms = list(P["Close"].columns)
keys = {"eq": {s: f"INE{i:06d}016" for i, s in enumerate(syms)}, "idx": {}}
old = {"prices": {k: v.iloc[:-1] for k, v in P.items()}, "indices": {}, "vix": None}
base = live_base.build(old, data, keys)
ts = day.strftime("%Y-%m-%d")
q = {"NSE_EQ|" + keys["eq"][s]: {"p": P["Close"][s].iloc[-1], "o": P["Open"][s].iloc[-1], "h": P["High"][s].iloc[-1], "l": P["Low"][s].iloc[-1],
                                 "v": P["Volume"][s].iloc[-1], "d": ts} for s in syms if np.isfinite(P["Close"][s].iloc[-1])}
prev = {"NSE_EQ|" + keys["eq"][s]: P["Close"][s].iloc[-2] for s in syms if np.isfinite(P["Close"][s].iloc[-2])}
with tempfile.TemporaryDirectory() as t:
    json.dump({"base": base, "q": q, "prev": prev}, open(t + "/in.json", "w"))
    js = ("const L=require(process.argv[1]),fs=require('fs'),i=JSON.parse(fs.readFileSync(process.argv[2])),D=JSON.parse(fs.readFileSync(process.argv[3]));"
          "const o=L.compute(i.base,D,i.q,i.prev,Date.parse(process.argv[4]+'T12:00:00Z'));process.stdout.write(JSON.stringify(o))")
    o = json.loads(subprocess.check_output(["node", "-e", js, os.path.join(ROOT, "docs", "live-core.js"), t + "/in.json",
                                            os.path.join(ROOT, "docs", "data.json"), ts]))
bad = []


def same(name, got, want, tol):
    ok = abs(got - want) <= tol
    print(f"{'ok ' if ok else 'BAD'} {name}: live {got:.2f}, end of day {want:.2f}")
    if not ok:
        bad.append(name)


assert o["fresh"] and not o["stale"]
m = data["market"]
for k in ("p20", "p50", "p200"):
    same(k, o["b"][k], m[k], 0.3)
for i, k in enumerate(("m1", "m6", "y1")):
    for j, w in enumerate(("highs", "lows")):
        same(f"{k} {w}", o["hl"][i][j], data["hl"]["today"][k][j], 2)
want = {x["name"]: x for x in data["sectors"]}
for k, tol in (("r1d", .1), ("r1w", .1), ("r1m", .15), ("r3m", .25), ("p50", 3), ("score", 3), ("rank", 3)):
    gap = max(abs(x[k] - want[x["name"]][k]) for x in o["sectors"])
    same(f"sectors, biggest gap in {k}", gap, 0, tol)
eod = {a[0]: a[4] for a in data["stocks"]}
same("stocks, biggest gap in 1D", max(abs(x["r"] * 100 - eod[s]) for s, x in o["stocks"].items() if s in eod and eod[s] is not None), 0, .11)
print("setups:", pd.Series([x["st"] for x in o["setups"]]).value_counts().to_dict())
raise SystemExit("FAILED: " + ", ".join(bad) if bad else 0)
