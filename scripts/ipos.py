"""Keep docs/ipos.json up to date. NSE's own IPO lists come first; Zerodha's public IPO page adds listing dates
and companies whose dates are not announced yet. Hand-entered details (lot size, sector, links) are never erased.
IPOs that are only on BSE's SME platform are in neither source: add those by hand."""
import html
import json
import os
import re
from datetime import date, datetime, timedelta

from web import N, ROOT, get, get_json

PATH = os.path.join(ROOT, "docs", "ipos.json")
REF = N + "/market-data/all-upcoming-issues-ipo"
KIND = {"EQ": "M", "SME": "S", "Equity": "M", "InvIT": "I", "REIT": "I", "SM": "S", "IV": "I", "RR": "I"}
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def norm(s):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(limited|ltd|the)\b", "", s.lower().replace("&", " and ")))


def same(a, b):
    """Same company under a slightly longer or shorter name, open on the same days."""
    p, q = sorted((norm(a["name"]), norm(b["name"])), key=len)
    return p == q or (len(p) >= 6 and q.startswith(p) and (a["open"], a["close"]) == (b["open"], b["close"]))


def iso(s):
    for f in ("%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(str(s).strip().title(), f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def num(s):
    x = float(s)
    return int(x) if x == int(x) else x


def band(s):
    p = [num(x.replace(",", "").rstrip(".")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", str(s))]
    return (p[0], p[-1]) if p else (None, None)


def workday(d, n):
    """n weekdays after d. NSE holidays are not counted, so these dates are marked as estimates."""
    d = date.fromisoformat(d)
    while n:
        d += timedelta(days=1)
        n -= d.weekday() < 5
    return d.isoformat()


def nse():
    out = []
    for path, a, b, when in (("/api/ipo-current-issue", "issueStartDate", "issueEndDate", None),
                             ("/api/all-upcoming-issues?category=ipo", "issueStartDate", "issueEndDate", None),
                             ("/api/public-past-issues", "ipoStartDate", "ipoEndDate", "listingDate")):
        for x in get_json(N + path, REF) or []:
            kind = KIND.get(x.get("series") or x.get("securityType"))
            lo, hi = band(x.get("priceRange") or x.get("issuePrice"))
            o, c = iso(x.get(a)), iso(x.get(b))
            if not (kind and o and c and x.get("symbol")):
                continue
            r = {"sym": x["symbol"], "name": re.sub(r"\s+(Limited|Ltd\.?)$", "", x.get("companyName") or x.get("company") or x["symbol"]),
                 "type": kind, "open": o, "close": c, "lo": lo, "hi": hi, "list": iso(x.get(when)) if when else None}
            if x.get("noOfTime") not in (None, "", "-"):
                r["sub"] = round(float(x["noOfTime"]), 2)
            out.append(r)
    return out


def span(s):
    """'28th – 30th Dec 2026' or '30th Dec 2026 – 1st Jan 2027' -> two ISO dates."""
    p = re.findall(r"(\d{1,2})(?:st|nd|rd|th)?(?:\s+([A-Z][a-z]{2})[a-z]*)?(?:\s+(\d{4}))?", s)
    if len(p) != 2 or p[1][1] not in MON or not p[1][2]:
        return None, None
    (d1, m1, y1), (d2, m2, y2) = p
    m1 = m1 or m2
    y1 = y1 or (str(int(y2) - 1) if MON.index(m1) > MON.index(m2) else y2)
    return iso(f"{d1} {m1} {y1}"), iso(f"{d2} {m2} {y2}")


def zerodha():
    rows, later = [], []
    page = get("https://zerodha.com/ipo/") or ""
    text = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r'<span class="hidden">.*?</span>', "", s)))).strip()
    seen = set()
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        m = re.search(r'<td class="name">\s*<a href="(/ipo/\d+/[^"]+)".*?ipo-symbol">\s*(\S+)\s*<span class="ipo-type">(.*?)</span>.*?ipo-name[^>]*>(.*?)</span>', tr, re.S)
        if not m or m[1] in seen:
            continue
        seen.add(m[1])
        td = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        kind = {"mainboard": "M", "sme": "S"}.get(text(m[3]).lower())
        name, url = text(m[4]), "https://zerodha.com" + m[1].rstrip("/") + "/"
        if not kind or len(td) < 5:
            continue
        if "announced" in td[2].lower():
            later.append({"name": name, "url": url})
            continue
        o, c = span(td[2])
        lo, hi = band(td[4])
        if o and c and hi:
            rows.append({"sym": text(m[2]), "name": name, "type": kind, "open": o, "close": c, "lo": lo, "hi": hi, "list": iso(td[3]), "url": url})
    return rows, later


def lot(sym, kind):
    x = get_json(f"{N}/api/ipo-detail?symbol={sym}&series={'SME' if kind == 'S' else 'EQ'}", REF)
    info = ((x or {}).get("issueInfo") or {}).get("dataList") or []
    for q in info:
        if re.search(r"\b(bid|market|minimum)\b.*\b(lot|quantity)\b", str(q.get("title")), re.I):
            m = re.search(r"\d[\d,]*", str(q.get("value")))
            if m:
                return int(m[0].replace(",", ""))
    return None


def update(today):
    with open(PATH, encoding="utf-8") as fh:
        book = json.load(fh)
    rows = book["ipos"]
    floor = min(r["open"] for r in rows)
    a = nse()
    b, later = zerodha()
    if not a:
        print("::warning::NSE IPO lists did not load; IPO list left as it was")
        return False
    new = 0
    for src, x in [("nse", r) for r in a] + [("zerodha", r) for r in b]:
        if x["open"] < floor or x["hi"] is None:
            continue
        r = next((q for q in rows if q.get("sym") == x["sym"]), None) or next((q for q in rows if not (q.get("sym") and q["sym"] != x["sym"]) and same(q, x)), None)
        if r is None:
            r = {"name": x["name"], "type": x["type"], "id": re.sub(r"[^a-z0-9]+", "-", x["name"].lower()).strip("-")}
            if any(q["id"] == r["id"] for q in rows):
                continue
            rows.append(r)
            new += 1
            r["by"] = src
        if src == "nse" or r.get("by") == "zerodha":        # NSE's dates and prices win
            r.update({k: x[k] for k in ("sym", "open", "close", "lo", "hi") if x[k] is not None})
        r.setdefault("sym", x["sym"])
        if x.get("url"):
            r.setdefault("url", x["url"])
        if x["list"] and (src == "nse" or r.get("est") or not r.get("list")):
            r["list"] = x["list"]
            r.pop("est", None)
        if "sub" in x and x["close"] >= today:
            r["sub"] = x["sub"]
    for r in rows:
        if not r.get("list"):
            r["list"], r["est"] = workday(r["close"], 3), True
        if not r.get("allot") and r["list"] >= today:
            r["allot"] = workday(r["close"], 1)
        if not r.get("lot") and r["type"] != "I" and r["close"] >= today and r.get("by") != "zerodha":
            n = lot(r["sym"], r["type"])
            if n:
                r["lot"] = n
    rows.sort(key=lambda r: (r["open"], r["name"]), reverse=True)
    dated = {norm(r["name"]) for r in rows}
    book["later"] = sorted((x for x in later if norm(x["name"]) not in dated), key=lambda x: x["name"].lower()) or book["later"]
    book["checked"] = today
    J = lambda v: json.dumps(v, ensure_ascii=False)
    with open(PATH, "w", encoding="utf-8") as fh:
        fh.write('{"checked":%s,\n"ipos":[\n%s\n],\n"later":[\n%s\n]}\n' % (J(today), ",\n".join(map(J, rows)), ",\n".join(map(J, book["later"]))))
    print(f"IPOs: {len(rows)} on file, {new} new, {len(book['later'])} without dates")
    return True
