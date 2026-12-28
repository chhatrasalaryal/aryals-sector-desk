"""Morning brief: one screen that answers "what do I do today?" from the numbers already worked out."""
from datetime import date, timedelta

EXPOSURE = {"Go": "80–100%", "Play small": "40–60%", "Sit out": "0–20%"}
SIZE = {"Go": "Full size", "Play small": "Half size", "Sit out": "No new trades"}
NEXT = {"Sit out": ("Play small", 6), "Play small": ("Go", 9)}


def ideas(data, score, n=5, avoid=()):
    sc = {x["setup"]: x for x in (score or {}).get("setups", [])}
    best = {}
    for x in data["daily"] + data["weekly"]:
        if x["s"] in avoid or x["grade"] == "C" or not x["sl"] or x["sl"] > 8 or x["sl"] < 0.5:
            continue
        k = sc.get(x["setup"], {})
        v = k.get("verdict")
        if v == "Losing":
            continue
        p = {"A": 3, "B": 1.5}[x["grade"]] + (2 if x["srank"] <= 7 else 1 if x["srank"] <= 15 else 0) + x["rs"] / 50 + (2 if v == "Works" else 0)
        why = [f"grade {x['grade']}", f"RS {x['rs']}"]
        if x["srank"] <= 15:
            why.append(f"sector No. {x['srank']}")
        if v == "Works":
            why.append(f"setup has averaged {k['avg']:+.1f}R")
        if x["s"] not in best or p > best[x["s"]][0]:
            best[x["s"]] = (p, {**{q: x[q] for q in ("s", "name", "sector", "setup", "entry", "stop", "sl", "c")}, "why": ", ".join(why)})
    out, per = [], {}
    for _, x in sorted(best.values(), key=lambda t: (-t[0], t[1]["s"])):
        if per.get(x["sector"], 0) >= 2:
            continue
        per[x["sector"]] = per.get(x["sector"], 0) + 1
        out.append(x)
        if len(out) == n:
            break
    return out


def changes(data, sw, prev):
    mk, sh, out = data["market"], sw["should"], []

    def add(tone, text):
        out.append({"tone": tone, "text": text})
    if prev:
        if prev["frame"] != sh["frame"]:
            add("good" if sh["passed"] > prev["passed"] else "bad", f"Market stance moved from {prev['frame']} to {sh['frame']}.")
        elif prev["passed"] != sh["passed"]:
            add("good" if sh["passed"] > prev["passed"] else "bad",
                f"{sh['passed']} of {sh['total']} market checks pass, {'up' if sh['passed'] > prev['passed'] else 'down'} from {prev['passed']} the session before.")
    d = mk["p50"] - mk["p50_prev"]
    if abs(d) >= 2:
        add("good" if d > 0 else "bad", f"{mk['p50']:.1f}% of stocks are above their 50-day average, {'up' if d > 0 else 'down'} from {mk['p50_prev']:.1f}% a week ago.")
    h = data["hl"]["hist"]
    if len(h) > 1:
        a, b = h[-1], h[-2]
        add("good" if a["h"] > a["l"] else "bad", f"{a['h']} stocks made 1-month highs and {a['l']} made lows (the session before: {b['h']} and {b['l']}).")
    came = [s["name"] for s in data["sectors"] if s["rank"] <= 7 and (s["rank_prev"] or 0) > 7]
    left = [s["name"] for s in data["sectors"] if s["rank"] > 7 and (s["rank_prev"] or 99) <= 7]
    if came:
        add("good", "New in the top 7 sectors this week: " + ", ".join(came) + ".")
    if left:
        add("bad", "Dropped out of the top 7: " + ", ".join(left) + ".")
    v = sh["vitals"]
    if v["leaders"] != v["leaders_prev"]:
        add("good" if v["leaders"] > v["leaders_prev"] else "bad", f"{v['leaders']} momentum leaders, against {v['leaders_prev']} a week ago.")
    return out


def risky(flows, day, ahead=5):
    """Stocks to keep out of the ideas: under exchange surveillance or heavily pledged, or with results within a few days."""
    if not flows:
        return set()
    end = (date.fromisoformat(day) + timedelta(days=ahead + 2)).isoformat()
    return set((flows.get("flags") or {}).get("by", {})) | {e["s"] for e in flows.get("events") or [] if e["res"] and day <= e["d"] <= end}


def build(data, sw, score=None, prev=None, flows=None):
    sh = sw["should"]
    fr = sh["frame"]
    fails = [c["text"] for c in sh["trend"] + sh["breadth"] if not c["ok"]]
    nxt = None
    if fr in NEXT:
        name, need = NEXT[fr]
        nxt = {"name": name, "more": need - sh["passed"], "fails": fails}
    return {"frame": fr, "tone": sh["tone"], "passed": sh["passed"], "total": sh["total"], "exposure": EXPOSURE[fr], "size": SIZE[fr],
            "next": nxt, "changes": changes(data, sw, prev), "ideas": ideas(data, score, avoid=risky(flows, data["meta"]["as_of_iso"]))}


def record(hist, data, sw):
    """Keep one line per session, so tomorrow's brief can say what changed."""
    d = data["meta"]["as_of_iso"]
    row = {"d": d, "frame": sw["should"]["frame"], "passed": sw["should"]["passed"], "mm": sw["momentum"]["mm"],
           "p20": data["market"]["p20"], "p50": data["market"]["p50"], "top7": data["top7"]}
    return sorted([x for x in hist if x["d"] != d] + [row], key=lambda x: x["d"])[-500:]
