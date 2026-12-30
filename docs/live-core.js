/* Live page sums. No page code and no network here, so it can be tested on its own (tests/live_check.py). */
(function (root) {
"use strict";
var IST = 330 * 60000;
function dayOf(ms) { return new Date(ms + IST).toISOString().slice(0, 10); }
function minsOf(ms) { var d = new Date(ms + IST); return d.getUTCHours() * 60 + d.getUTCMinutes(); }
function weekday(ms) { var w = new Date(ms + IST).getUTCDay(); return w > 0 && w < 6; }
function phase(ms) { var m = minsOf(ms); return !weekday(ms) ? "closed" : m < 555 ? "before" : m < 932 ? "open" : "closed"; }   // 9:15 to 15:32
// rough share of a normal day's volume done by this minute: busy open and close, quiet middle
var CURVE = [[555, 0], [570, .10], [615, .27], [720, .50], [840, .71], [900, .86], [930, 1]];
function doneBy(m) { if (m >= 930) return 1; for (var i = 1; i < CURVE.length; i++) if (m <= CURVE[i][0]) { var a = CURVE[i - 1], b = CURVE[i]; return Math.max(.02, a[1] + (b[1] - a[1]) * (m - a[0]) / (b[0] - a[0])); } return 1; }
function rows(base) { var o = {}; Object.keys(base.rows).forEach(function (s) { var q = {}; base.cols.forEach(function (c, i) { q[c] = base.rows[s][i]; }); o[s] = q; }); return o; }
// like pandas rank(pct=True): ties share their average place
function pctRank(a) { var v = a.filter(function (x) { return x != null; }), n = v.length; return a.map(function (x) { if (x == null) return null; var lo = 0, eq = 0; v.forEach(function (y) { if (y < x) lo++; else if (y === x) eq++; }); return (lo + (eq + 1) / 2) / n; }); }
function clip(x) { return Math.max(-.2, Math.min(.2, x)); }

/* Quotes are {instrument code: {p, o, h, l, v, d}} (d = trading day). prev = {code: official previous close}. */
function compute(base, D, quotes, prev, nowMs) {
  var B = base._r || (base._r = rows(base)), day = null, count = {};
  Object.keys(quotes).forEach(function (k) { var d = quotes[k].d; if (d) count[d] = (count[d] || 0) + 1; });
  Object.keys(count).forEach(function (d) { if (count[d] > 20 && (!day || d > day)) day = d; });
  var out = { day: day, fresh: !!day && day > base.d };
  if (!out.fresh) return out;
  // before trusting "previous close": after hours it could already be today's close
  var same = 0, seen = 0, off = 0;
  Object.keys(B).forEach(function (s) { var k = "NSE_EQ|" + B[s].k, q = quotes[k], c = prev[k]; if (!q || !c) return; seen++; if (Math.abs(c / q.p - 1) < 1e-6) same++; if (Math.abs(c / B[s].c - 1) > .01) off++; });
  var useCp = seen > 0 && same / seen < .5; out.stale = useCp && off / seen > .2;
  var S = {}, frac = doneBy(day === dayOf(nowMs) ? minsOf(nowMs) : 930);
  Object.keys(B).forEach(function (s) {
    var b = B[s], q = quotes["NSE_EQ|" + b.k]; if (!q || q.d !== day || !(q.p > 0)) return;
    var cp = useCp && prev["NSE_EQ|" + b.k] || b.c, j = 1;
    // split, bonus or big dividend today: move the old prices to today's scale
    if (!out.stale && Math.abs(cp / b.c - 1) > .02) j = cp / b.c;
    function above(sum, n) { return sum == null ? null : q.p > (sum * j + q.p) / n; }
    S[s] = { s: s, p: q.p, h: q.h, l: q.l, r: q.p / cp - 1, r5: b.c5 ? q.p / (b.c5 * j) - 1 : null, adj: j,
      a20: above(b.s19, 20), a50: above(b.s49, 50), a200: above(b.s199, 200),
      hi: [b.h20, b.h125, b.h251].map(function (x) { return x != null && q.h >= x * j; }), lo: [b.l20, b.l125, b.l251].map(function (x) { return x != null && q.l <= x * j; }),
      vol: q.v, pace: b.v20 && q.v != null ? q.v / (b.v20 / j * frac) : null, val: q.v != null ? q.v * q.p / 1e7 : null };
  });
  var all = Object.keys(S).map(function (k) { return S[k]; }), T = D.stocks.map(function (a) { return S[a[0]]; }).filter(Boolean);
  function n(a, fn) { return a.filter(fn).length; }
  out.stocks = S; out.n = all.length; out.tn = T.length;
  out.b = { up: n(all, function (x) { return x.r > 1e-9; }), dn: n(all, function (x) { return x.r < -1e-9; }), u45: n(all, function (x) { return x.r >= .045; }), d45: n(all, function (x) { return x.r <= -.045; }),
    u20: n(all, function (x) { return x.r5 >= .2; }), d20: n(all, function (x) { return x.r5 != null && x.r5 <= -.2; }) };
  ["a20", "a50", "a200"].forEach(function (k) { var v = all.filter(function (x) { return x[k] != null; }), t = T.filter(function (x) { return x[k] != null; });
    out.b[k] = n(v, function (x) { return x[k]; }); out.b["b" + k.slice(1)] = v.length - out.b[k]; out.b["p" + k.slice(1)] = t.length ? n(t, function (x) { return x[k]; }) / t.length * 100 : null; });
  out.hl = [0, 1, 2].map(function (i) { return [n(T, function (x) { return x.hi[i]; }), n(T, function (x) { return x.lo[i]; })]; });
  out.avg = T.length ? T.reduce(function (a, x) { return a + clip(x.r); }, 0) / T.length * 100 : null;

  // sector score, same recipe as scripts/build.py; the RS part stays at the last close
  var mem = {}; D.stocks.forEach(function (a) { (mem[a[2]] = mem[a[2]] || []).push(a[0]); });
  var sec = D.sectors.filter(function (x) { return base.sec[x.name]; }).map(function (x) {
    var m = (mem[x.name] || []).map(function (s) { return S[s]; }).filter(Boolean), g = base.sec[x.name], r = m.length ? m.reduce(function (a, y) { return a + clip(y.r); }, 0) / m.length : 0;
    var a = m.filter(function (y) { return y.a50 != null; });
    return { name: x.name, n: x.n, was: x.rank, wasScore: x.score, rs: x.rs, r1d: r * 100, r1w: g[0] == null ? null : (g[0] * (1 + r) - 1) * 100, r1m: g[1] == null ? null : (g[1] * (1 + r) - 1) * 100, r3m: g[2] == null ? null : (g[2] * (1 + r) - 1) * 100,
      p50: a.length ? n(a, function (y) { return y.a50; }) / a.length * 100 : null, up: n(m, function (y) { return y.r > 0; }), live: m.length };
  });
  var w = [["r3m", .30], ["r1m", .25], ["r1w", .10], ["p50", .20], ["rs", .15]], tot = sec.map(function () { return 0; });
  w.forEach(function (k) { pctRank(sec.map(function (x) { return x[k[0]]; })).forEach(function (v, i) { tot[i] += k[1] * (v || 0); }); });
  var mx = Math.max.apply(null, tot); sec.forEach(function (x, i) { x.raw = tot[i]; x.score = Math.round(tot[i] / mx * 100); });
  sec.sort(function (a, b) { return b.raw - a.raw || a.was - b.was; }).forEach(function (x, i) { x.rank = i + 1; });
  out.sectors = sec;

  out.indices = Object.keys(base.idx).map(function (nm) { var b = base.idx[nm], q = quotes[b[0]]; if (!q || q.d !== day) return null; var cp = useCp && prev[b[0]] || b[1]; return { name: nm, p: q.p, r: cp ? (q.p / cp - 1) * 100 : null, a20: b[2] == null || nm === "India VIX" ? null : q.p > (b[2] + q.p) / 20 }; }).filter(Boolean);

  // where each setup stands against its buy level and stop
  var ORDER = { "Broke out": 0, "Near": 1, "Ran away": 2, "Slipped back": 3, "Waiting": 4, "Stop level hit": 5 };
  out.setups = D.daily.concat(D.weekly).map(function (x) { var q = S[x.s]; if (!q) return null; var e = x.entry * q.adj, st = x.stop * q.adj, hit = q.h >= e, k;
    if (q.p <= st || (!hit && q.l <= st)) k = "Stop level hit"; else if (hit) k = q.p < e ? "Slipped back" : q.p > e * 1.03 ? "Ran away" : "Broke out"; else k = e / q.p - 1 <= .02 ? "Near" : "Waiting";
    return { s: x.s, name: x.name, sector: x.sector, setup: x.setup, grade: x.grade, rs: x.rs, entry: e, stop: st, p: q.p, r: q.r * 100, pace: q.pace, gap: (q.p / e - 1) * 100, st: k, o: ORDER[k] }; }).filter(Boolean)
    .sort(function (a, b) { return a.o - b.o || b.gap - a.gap; });
  return out;
}
var api = { compute: compute, phase: phase, dayOf: dayOf, minsOf: minsOf, doneBy: doneBy, pctRank: pctRank };
if (typeof module !== "undefined") module.exports = api; else root.ASD_LIVE = api;
})(this);
