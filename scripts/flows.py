"""Who is buying, and what could go wrong: delivery, FII/DII, bulk and block deals, results dates and red flags.
Runs in the evening on its own (NSE publishes these after the price update) and writes docs/flows.json.
Each part is separate: if one source fails, the last good copy stays, with its date.

    python scripts/flows.py
"""
import csv
import io
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

import ipos
from web import A, N, ROOT, get, get_json

IST = timezone(timedelta(hours=5, minutes=30))
OUT = os.path.join(ROOT, "docs", "flows.json")
DAYS = 21
HARD = ("GSM", "ASM", "ESM", "Insolvency", "Pledge", "Default")


def rows(text):
    return list(csv.reader(io.StringIO(text), skipinitialspace=True))


def fl(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def weekdays_back(d, n):
    while n:
        if d.weekday() < 5:
            yield d
            n -= 1
        d -= timedelta(days=1)


def bhav(d):
    t = get(f"{A}/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv")
    if not t or "DELIV_PER" not in t[:400]:
        return None
    r = rows(t)
    k = {c.strip(): i for i, c in enumerate(r[0])}
    if ipos.iso(r[1][k["DATE1"]]) != d.isoformat():     # on holidays NSE serves the previous session's file again
        return None
    out = {}
    for q in r[1:]:
        if len(q) < len(k) or q[k["SERIES"]].strip() not in ("EQ", "BE"):
            continue
        p, c, tv, dq, dp, ap = (fl(q[k[x]]) for x in ("PREV_CLOSE", "CLOSE_PRICE", "TURNOVER_LACS", "DELIV_QTY", "DELIV_PER", "AVG_PRICE"))
        if None in (p, c, tv, dq, dp, ap) or not p:
            continue
        out[q[k["SYMBOL"]].strip()] = (c, (c / p - 1) * 100, tv / 100, dp, dq * ap / 1e7)    # close, %chg, turnover Cr, deliv %, delivered Cr
    return out or None


def delivery(old, today, names):
    """Compare each stock's delivered value with its own average of the 20 sessions before."""
    got = []
    for d in weekdays_back(today, 32):
        x = bhav(d)
        if not x:
            continue
        if not got and old and old.get("d") == d.isoformat() and old.get("by"):
            return old
        got.append((d, x))
        if len(got) == DAYS:
            break
    if len(got) < 11:
        return None
    d0, now = got[0]
    by, buy, sell = {}, [], []
    for s, (c, chg, tv, dp, dv) in now.items():
        if s not in names:      # ETFs and the like
            continue
        past = [x[s] for _, x in got[1:] if s in x]
        if len(past) < 10:
            continue
        avp, avv = sum(p[3] for p in past) / len(past), sum(p[4] for p in past) / len(past)
        tvm = sorted(p[2] for p in past)[len(past) // 2]
        if tvm < 1 or avv <= 0:
            continue
        x = dv / avv
        by[s] = [round(dp), round(avp), round(x, 1)]
        row = {"s": s, "name": names.get(s, s), "c": c, "chg": round(chg, 1), "dp": round(dp), "avg": round(avp), "x": round(x, 1), "val": round(dv, 1)}
        if x >= 2 and dp >= 35 and dv >= 5:
            if chg >= 1.5:
                buy.append(row)
            elif chg <= -1.5:
                sell.append(row)
    for z in (buy, sell):
        z.sort(key=lambda r: -r["x"])
    return {"d": d0.isoformat(), "by": by, "buy": buy[:40], "sell": sell[:20], "n_buy": len(buy), "n_sell": len(sell)}


def fii_cash(old):
    hist = {x["d"]: x for x in old or []}
    x = get_json(N + "/api/fiidiiTradeReact", N + "/reports/fii-dii")
    if not x:
        return None
    for q in x:
        d = ipos.iso(q.get("date"))
        k = "dii" if q.get("category") == "DII" else "fii" if str(q.get("category")).startswith("FII") else None
        v = fl(q.get("netValue"))
        if d and k and v is not None:
            hist.setdefault(d, {"d": d})[k] = round(v, 1)
    return [hist[d] for d in sorted(hist) if "fii" in hist[d] and "dii" in hist[d]][-250:]


def fii_futures(old, today):
    hist = {x["d"]: x for x in old or []}
    for d in weekdays_back(today, 30):
        if d.isoformat() in hist:
            continue
        t = get(f"{A}/content/nsccl/fao_participant_oi_{d:%d%m%Y}.csv")
        for q in rows(t) if t else []:
            if q and q[0].strip() == "FII" and len(q) > 2 and fl(q[1]) is not None:
                l, s = fl(q[1]), fl(q[2])
                hist[d.isoformat()] = {"d": d.isoformat(), "l": int(l), "s": int(s), "pct": round(l / (l + s) * 100, 1)}
    return [hist[d] for d in sorted(hist)][-250:] or None


def who(name):
    u = name.upper()
    if re.search(r"MUTUAL FUND|\bM\.?F\.?\b|INSURANCE|PENSION|SOVEREIGN|MASTER FUND|\bFUNDS?\b|\bBANK\b|TRUST|\bAIF\b|INVESTMENT AUTHORITY|GOLDMAN|MORGAN STANLEY|SOCIETE|BNP|NOMURA|CITIGROUP|JPMORGAN|\bPTE\b|\bPLC\b|ODI\b", u):
        return "Fund or institution"
    if re.search(r"SECURIT|BROK|TRADING|TRADE|RESEARCH|CAPITAL MARKET|\bSTOCK|SHARE|ALGO|QUANT|IRAGE|MICROCURVES|GRAVITON|TOWER|JUNOMONETA|HRTI|JUMP", u):
        return "Trading firm"
    if re.search(r"LIMITED|\bLTD|\bLLP\b|\bLP\b|\bL P\b|PRIVATE|\bPVT|\bINC\b|CORP|VENTURE|COMPANY|HOLDING|PARTNERS|CAPITAL|ENTERPRISE", u):
        return "Company"
    return "Individual"


def deals(old):
    """Net buying or selling per client and stock. Same-day in-and-out trades are dropped; individuals are not named."""
    net, seen = {}, False
    for src in ("bulk", "block"):
        t = get(f"{A}/content/equities/{src}.csv")
        for q in csv.DictReader(io.StringIO(t)) if t and t.startswith("Date,Symbol") else []:
            d = ipos.iso(q.get("Date"))
            n, px = fl(q.get("Quantity Traded")), next((fl(v) for k, v in q.items() if k and k.startswith("Trade Price")), None)
            if not d or not n or not px:
                continue
            seen = True
            k = (d, q["Symbol"].strip(), " ".join(q["Client Name"].split()), src)
            e = net.setdefault(k, [0.0, 0.0, q["Security Name"].strip()])
            e[0 if q["Buy/Sell"].strip().upper() == "BUY" else 1] += n * px / 1e7
    if not seen:
        return None
    # the same trade can sit in both files: keep one. A buyer and seller from one house (same first word, same
    # amount) is a fund moving shares between its own companies, so it says nothing: drop both sides.
    for k in [k for k in net if k[3] == "bulk" and k[:3] + ("block",) in net]:
        del net[k]
    side = {}
    for (d, s, c, _), (b, x, _n) in net.items():
        side.setdefault((d, s, c.split()[0].upper()), []).append(b - x)
    house = {k for k, v in side.items() if len(v) > 1 and max(v) > 0 > min(v) and abs(sum(v)) < 0.1 * max(map(abs, v))}
    out = []
    for (d, s, c, src), (b, x, nm) in net.items():
        if (d, s, c.split()[0].upper()) in house:
            continue
        v, kind = b - x, who(c)
        if abs(v) < 0.3 * (b + x) or abs(v) < 1:
            continue
        out.append({"d": d, "s": s, "name": nm, "who": "An individual" if kind == "Individual" else re.sub(r"\b(Ii|Iii|Iv|Llp|Lp|Pcc|Vcc|Aif)\b", lambda m: m[0].upper(), c.title()), "kind": kind,
                    "side": "Buy" if v > 0 else "Sell", "val": round(abs(v), 1), "src": src})
    fresh = {x["d"] for x in out}
    keep = [x for x in old or [] if x["d"] not in fresh]
    days = sorted(fresh | {x["d"] for x in keep})[-10:]
    return sorted((x for x in keep + out if x["d"] in days), key=lambda x: (x["d"], x["val"]), reverse=True)


def events(today):
    x = get_json(N + "/api/event-calendar", N + "/companies-listing/corporate-filings-event-calendar")
    if not x:
        return None
    out = {}
    for q in x:
        d, p = ipos.iso(q.get("date")), str(q.get("purpose"))
        if d and d >= today.isoformat():
            out[(q["symbol"], d)] = {"s": q["symbol"], "name": q.get("company", q["symbol"]), "d": d, "what": p.replace("/Other business matters", ""),
                                     "res": "financial results" in p.lower()}
    return sorted(out.values(), key=lambda z: (z["d"], z["s"]))


def flags(old, today):
    for d in weekdays_back(today, 5):
        if old and old.get("d") == d.isoformat():
            return old
        t = get(f"{A}/content/cm/REG1_IND{d:%d%m%y}.csv")
        if not t or "GSM" not in t[:400]:
            continue
        r = rows(t)
        find = lambda *w: next((i for i, c in enumerate(r[0]) if all(x in c.lower() for x in w)), None)
        cols = [(find("long term asm"), "Long-term ASM"), (find("short term asm"), "Short-term ASM"), (find("gsm"), "GSM"), (find("esm"), "ESM"),
                (find("insolvency"), "Insolvency"), (find("default"), "Default")]
        pledge = [find("total pledge"), find("encumbered")]
        by = {}
        on = lambda q, i: i is not None and i < len(q) and q[i].strip() not in ("", "100", "NA")   # NSE writes 100 for "does not apply"
        for q in r[1:]:
            if len(q) < 20:
                continue
            f = [n for i, n in cols if on(q, i)]
            if any(on(q, i) for i in pledge):
                f.append("Pledge")
            if f:
                by[q[1].strip()] = f
        return {"d": d.isoformat(), "by": by}
    return None


def refresh_brief(flows):
    """Re-pick the Morning brief's ideas with tonight's red flags and results dates; prices stay as they are."""
    import brief
    docs = os.path.join(ROOT, "docs")
    with open(os.path.join(docs, "data.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    if not data.get("brief"):
        return
    data["brief"]["ideas"] = brief.ideas(data, data.get("score"), avoid=brief.risky(flows, data["meta"]["as_of_iso"]))
    text = json.dumps(data, separators=(",", ":"), allow_nan=False)
    with open(os.path.join(docs, "data.json"), "w", encoding="utf-8") as fh:
        fh.write(text)


def main():
    now = datetime.now(IST)
    today = now.date()
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            old = json.load(fh)
    with open(os.path.join(ROOT, "data", "universe.json")) as fh:
        names = json.load(fh)
    out = dict(old)
    parts = {"delivery": lambda: delivery(old.get("delivery"), today, names), "cash": lambda: fii_cash(old.get("cash")),
             "futures": lambda: fii_futures(old.get("futures"), today), "deals": lambda: deals(old.get("deals")),
             "events": lambda: events(today), "flags": lambda: flags(old.get("flags"), today)}
    good = 0
    for k, fn in parts.items():
        try:
            v = fn()
        except Exception as e:
            v = None
            print(f"::warning::{k} failed: {e!r}")
        if v:
            out[k] = v
            good += 1
        else:
            print(f"::warning::{k}: nothing new, keeping the last copy")
    try:
        ipos.update(today.isoformat())
    except Exception as e:
        print(f"::warning::IPO update failed: {e!r}")
    if good:
        out["updated"] = now.strftime("%d %b %Y, %I:%M %p IST")
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    try:
        refresh_brief(out)
    except Exception as e:
        print(f"::warning::brief not refreshed: {e!r}")
    print(f"flows.json: {good} of {len(parts)} parts loaded")
    if not good:
        raise SystemExit("No source loaded.")


if __name__ == "__main__":
    main()
