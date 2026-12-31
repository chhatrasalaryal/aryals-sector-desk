/* Shared helpers for the Stock check and Sector check pages. */
window.Desk = (function () {
"use strict";
var X = {}, NS = "http://www.w3.org/2000/svg";
var CHARTS = "https://raw.githubusercontent.com/chhatrasalaryal/aryals-sector-desk/stock-data/";
X.$ = function (i) { return document.getElementById(i); };
X.esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
X.f = function (x, d) { if (x == null || isNaN(x)) return "–"; d = d == null ? 2 : d; return Number(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }); };
X.pc = function (x, d) { if (x == null) return '<span class="mut">–</span>'; return '<span class="' + (x > 0 ? "up" : x < 0 ? "dn" : "mut") + '">' + (x > 0 ? "+" : "") + X.f(x, d == null ? 1 : d) + "%</span>"; };
X.day = function (s, y) { var o = { day: "numeric", month: "short" }; if (y) o.year = "2-digit"; return new Date(s + "T00:00:00").toLocaleDateString("en-IN", o); };
X.store = function (k, v) { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch (e) { return null; } };
X.tvUrl = function (s) { return "https://www.tradingview.com/chart/?symbol=NSE:" + encodeURIComponent(s.replace(/-/g, "_")); };   // TradingView writes BAJAJ-AUTO as BAJAJ_AUTO
// the small "chart" button that sits right after every stock name
X.chartBtn = function (s) { return '<a class="sk" href="' + X.tvUrl(s) + '" target="_blank" rel="noopener" title="Open ' + X.esc(s) + ' in TradingView">chart</a>'; };
X.stock = function (s) { return '<span class="tkr"><a href="stock.html?s=' + encodeURIComponent(s) + '">' + X.esc(s) + "</a>" + X.chartBtn(s) + "</span>"; };
X.sector = function (n) { return '<a href="sector.html?n=' + encodeURIComponent(n) + '">' + X.esc(n) + "</a>"; };
X.param = function (k) { return new URLSearchParams(location.search).get(k); };
X.load = function (n) { return (window.ASD_load ? ASD_load(n) : fetch(n).then(function (r) { if (!r.ok) throw new Error(n); return r.json(); })).catch(function () { return null; }); };
X.chart = function (p) { return fetch(CHARTS + p).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); };
// stocks.json keeps each stock as a list; this names the values
X.rows = function (j) { var o = {}; if (j) Object.keys(j.rows).forEach(function (s) { var q = {}; j.cols.forEach(function (c, i) { q[c] = j.rows[s][i]; }); o[s] = q; }); return o; };
X.base = function (a) { return { s: a[0], name: a[1], sector: a[2], c: a[3], r1d: a[4], r1w: a[5], r1m: a[6], r3m: a[7], rs: a[8], pfh: a[9], adr: a[10], tags: a[11] }; };
X.who = function (fp) { return fp == null ? null : fp >= 65 ? { t: "Being bought", c: "gA" } : fp <= 35 ? { t: "Being sold", c: "bt-r" } : { t: "Mixed", c: "gC" }; };
X.quad = function (p) { return p[0] >= 100 ? (p[1] >= 100 ? "Leading" : "Weakening") : (p[1] >= 100 ? "Improving" : "Lagging"); };
X.QC = { Leading: "t-good", Improving: "t-blue", Weakening: "t-warn", Lagging: "t-bad" };

var WL = X.store("asd_watch") || [];
X.star = function (s) { var on = WL.indexOf(s) >= 0; return '<button class="star' + (on ? " on" : "") + '" data-star="' + X.esc(s) + '" aria-label="Watch ' + X.esc(s) + '">' + (on ? "★" : "☆") + "</button>"; };
if (!window.DESK_LITE) document.addEventListener("click", function (e) {   // the older pages have their own star and theme code
  var b = e.target.closest("[data-star]"); if (!b) return;
  var s = b.getAttribute("data-star"); WL = X.store("asd_watch") || []; var i = WL.indexOf(s);
  if (i >= 0) WL.splice(i, 1); else WL.push(s); X.store("asd_watch", WL);
  document.querySelectorAll('[data-star="' + CSS.escape(s) + '"]').forEach(function (x) { x.className = "star" + (i < 0 ? " on" : ""); x.textContent = i < 0 ? "★" : "☆"; });
});
if (!window.DESK_LITE) (function () { var r = document.documentElement, t = X.store("asd_theme"); if (t) r.setAttribute("data-theme", t);
  var b = X.$("theme"); if (b) b.onclick = function () { var a = r.getAttribute("data-theme"), n = (a === "dark" || (!a && matchMedia("(prefers-color-scheme: dark)").matches)) ? "light" : "dark"; r.setAttribute("data-theme", n); X.store("asd_theme", n); }; })();

X.table = function (el, cols, rows, sort, empty) {
  var k = sort == null ? null : sort, dir = -1;
  function draw() { var r = rows.slice(); if (k != null) { var c = cols[k]; r.sort(function (a, b) { var x = c.v(a), y = c.v(b); if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * dir; }); }
    el.innerHTML = "<thead><tr>" + cols.map(function (c, i) { return '<th scope="col" class="' + (c.l ? "l" : "") + '" data-i="' + i + '">' + c.h + (i === k ? (dir > 0 ? " ▲" : " ▼") : "") + "</th>"; }).join("") + "</tr></thead><tbody>" +
      (r.length ? r.map(function (x) { return "<tr>" + cols.map(function (c) { return '<td class="' + (c.l ? "l" : "") + (c.w ? " wrap" : "") + '">' + c.r(x) + "</td>"; }).join("") + "</tr>"; }).join("") : '<tr><td class="l mut" style="white-space:normal" colspan="' + cols.length + '">' + (empty || "Nothing here today.") + "</td></tr>") + "</tbody>"; }
  el.onclick = function (e) { var h = e.target.closest("th"); if (!h) return; var i = +h.getAttribute("data-i"); if (!cols[i].v) return; if (k === i) dir = -dir; else { k = i; dir = cols[i].l ? 1 : -1; } draw(); };
  draw(); return { set: function (n) { rows = n; draw(); } };
};

X.el = function (p, n, a, x) { var e = document.createElementNS(NS, n); for (var k in a) e.setAttribute(k, a[k]); if (x != null) e.textContent = x; p.appendChild(e); return e; };
X.tip = function (e, h) { var t = X.$("tip"); if (!e) { t.style.display = "none"; return; } t.innerHTML = h; t.style.display = "block";
  var x = e.clientX + 14, y = e.clientY + 14; if (x + t.offsetWidth > innerWidth - 8) x = Math.max(4, e.clientX - t.offsetWidth - 14); if (y + t.offsetHeight > innerHeight - 8) y = e.clientY - t.offsetHeight - 14; t.style.left = x + "px"; t.style.top = y + "px"; };
function nice(lo, hi, n) { var s = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log(s) / Math.LN10)), q = s / p; s = (q > 5 ? 10 : q > 2 ? 5 : q > 1 ? 2 : 1) * p; var a = []; for (var v = Math.ceil(lo / s) * s; v <= hi + 1e-9; v += s) a.push(v); return a; }
function months(d) { var o = [], m = ""; d.forEach(function (x, i) { var q = x.slice(0, 7); if (q !== m) { if (m) o.push(i); m = q; } }); return o; }
// draw at the size it will be seen, so text stays readable on a phone
function wide(svg) { return Math.max(300, Math.min(1000, Math.round(svg.getBoundingClientRect().width) || 1000)); }
function brief(n, k) { n = n.replace("Drug Manufacturers - ", "Drugs - ").replace("Specialty & Generic", "Spec. & Generic").replace(" Manufacturing", " Mfg").replace("Specialty ", "Spec. "); return n.length > k ? n.slice(0, k - 1) + "…" : n; }
X.LC = ["var(--l1)", "var(--l2)", "var(--l3)", "var(--l4)", "var(--l5)", "var(--l6)"];

/* Lines that share a date axis. series: [{n, v:[…]}]. opt: {rank, h, unit} */
X.lines = function (svg, dates, series, opt) {
  opt = opt || {}; svg.innerHTML = ""; var W = wide(svg), small = W < 700, H = small ? 260 : opt.h || 300, l = small ? 30 : 40, r = small ? 134 : opt.pad || 170, t = 12, b = 24, iw = W - l - r, ih = H - t - b, n = dates.length;
  svg.setAttribute("viewBox", "0 0 " + W + " " + H); if (!series.length) return;
  var all = []; series.forEach(function (s) { s.v.forEach(function (x) { if (x != null) all.push(x); }); });
  var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
  if (opt.rank) { lo = 1; hi = Math.max(10, hi); } else { var p = (hi - lo) * .06 || 1; lo -= p; hi += p; }
  function Xx(i) { return l + (n > 1 ? i / (n - 1) : 1) * iw; } function Y(v) { var q = (v - lo) / (hi - lo); return t + (opt.rank ? q : 1 - q) * ih; }
  (opt.rank ? [1].concat(nice(lo, hi, 5).filter(function (v) { return v > 1; })) : nice(lo, hi, 5)).forEach(function (v) { X.el(svg, "line", { x1: l, x2: l + iw, y1: Y(v), y2: Y(v), stroke: "var(--grid)" }); X.el(svg, "text", { x: l - 6, y: Y(v) + 4, "text-anchor": "end" }, (opt.rank ? "#" : "") + X.f(v, 0)); });
  (small ? [0, Math.floor(n / 2), n - 1] : [0, Math.floor(n / 4), Math.floor(n / 2), Math.floor(3 * n / 4), n - 1]).forEach(function (i, j) { X.el(svg, "text", { x: Xx(i), y: H - 6, "text-anchor": j === 0 ? "start" : "middle" }, X.day(dates[i])); });
  var ends = [];
  series.forEach(function (s, k) { var pts = [], c = s.c || X.LC[k % 6]; s.v.forEach(function (v, i) { if (v != null) pts.push(Xx(i) + "," + Y(v)); });
    X.el(svg, "polyline", { points: pts.join(" "), fill: "none", stroke: c, "stroke-width": 2.4, "stroke-linejoin": "round" });
    var v = s.v[n - 1]; X.el(svg, "circle", { cx: Xx(n - 1), cy: Y(v), r: 4.5, fill: c, stroke: "var(--card)", "stroke-width": 2 }); ends.push({ y: Y(v), t: (opt.rank ? "#" + v + " " : "") + brief(s.n, small ? 11 : 24) + (opt.rank ? "" : " " + (v >= s.v[0] ? "+" : "") + X.f((v / s.v[0] - 1) * 100, 1) + "%"), c: c }); });
  ends.sort(function (a, b) { return a.y - b.y; }); for (var i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 15) ends[i].y = ends[i - 1].y + 15;
  var over = ends[ends.length - 1].y - (t + ih + 6); if (over > 0) for (i = ends.length - 1; i >= 0; i--) { var cap = i === ends.length - 1 ? t + ih + 6 : ends[i + 1].y - 15; if (ends[i].y > cap) ends[i].y = cap; }
  ends.forEach(function (e) { X.el(svg, "text", { x: l + iw + 10, y: e.y + 4, style: "fill:" + e.c + ";font-weight:700;font-size:12.5px" }, e.t); });
  var cross = X.el(svg, "line", { y1: t, y2: t + ih, stroke: "var(--ink2)", "stroke-opacity": 0 }), hit = X.el(svg, "rect", { x: l, y: t, width: iw, height: ih, fill: "transparent" });
  hit.addEventListener("mousemove", function (e) { var q = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - q.left) / q.width * W - l) / iw * (n - 1)))); cross.setAttribute("x1", Xx(i)); cross.setAttribute("x2", Xx(i)); cross.setAttribute("stroke-opacity", .4);
    X.tip(e, "<b>" + X.day(dates[i], 1) + "</b><br>" + series.map(function (s) { return X.esc(s.n) + ": " + (s.v[i] == null ? "–" : opt.rank ? "#" + s.v[i] : X.f(s.v[i], 1)); }).join("<br>")); });
  hit.addEventListener("mouseleave", function () { cross.setAttribute("stroke-opacity", 0); X.tip(); });
};

/* Daily candles with volume, 20/50/200-day averages and optional price levels */
X.candles = function (svg, q, n, levels) {
  svg.innerHTML = ""; var N = q.c.length, a = Math.max(0, N - n), W = wide(svg), H = W < 700 ? 340 : 440, l = 8, r = W < 700 ? 50 : 74, t = 10, vh = W < 700 ? 56 : 78, vt = H - 30 - vh, ph = vt - 22, iw = W - l - r;
  svg.setAttribute("viewBox", "0 0 " + W + " " + H); var k = N - a, bw = iw / k, w = Math.max(1, bw * .68);
  var m20 = q.c.map(function (_, i) { if (i < 19) return null; var s = 0; for (var j = i - 19; j <= i; j++) s += q.c[j]; return s / 20; });
  var h = q.h.slice(a), lw = q.l.slice(a), lo = Math.min.apply(null, lw), hi = Math.max.apply(null, h);
  (levels || []).forEach(function (x) { if (x.v > lo * .8 && x.v < hi * 1.25) { lo = Math.min(lo, x.v); hi = Math.max(hi, x.v); } }); var p = (hi - lo) * .04 || 1; lo -= p; hi += p;
  function Xx(i) { return l + (i - a + .5) * bw; } function Y(v) { return t + (hi - v) / (hi - lo) * ph; } var mv = Math.max.apply(null, q.v.slice(a)) || 1;
  nice(lo, hi, 6).forEach(function (v) { X.el(svg, "line", { x1: l, x2: l + iw, y1: Y(v), y2: Y(v), stroke: "var(--grid)" }); X.el(svg, "text", { x: l + iw + 8, y: Y(v) + 4 }, X.f(v, hi < 100 ? 1 : 0)); });
  var ms = months(q.d.slice(a)), step = Math.ceil(ms.length / (W < 700 ? 4 : 7)); ms.forEach(function (i, j) { if (j % step) return; X.el(svg, "text", { x: Xx(i + a), y: H - 6, "text-anchor": "middle" }, new Date(q.d[i + a] + "T00:00:00").toLocaleDateString("en-IN", { month: "short", year: "2-digit" })); });
  for (var i = a; i < N; i++) { var up = q.c[i] >= q.o[i], c = up ? "var(--s1)" : "var(--s2)", y0 = Y(Math.max(q.o[i], q.c[i])), y1 = Y(Math.min(q.o[i], q.c[i]));
    X.el(svg, "line", { x1: Xx(i), x2: Xx(i), y1: Y(q.h[i]), y2: Y(q.l[i]), stroke: c, "stroke-width": Math.min(1.4, bw * .4) }); X.el(svg, "rect", { x: Xx(i) - w / 2, y: y0, width: w, height: Math.max(1, y1 - y0), fill: c });
    var hh = q.v[i] / mv * vh; X.el(svg, "rect", { x: Xx(i) - w / 2, y: vt + vh - hh, width: w, height: hh, fill: c, opacity: .55 }); }
  [[m20, "var(--l1)"], [q.m50, "var(--l3)"], [q.m200, "var(--l4)"]].forEach(function (z) { var pts = []; for (var i = a; i < N; i++) if (z[0][i] != null && z[0][i] >= lo && z[0][i] <= hi) pts.push(Xx(i) + "," + Y(z[0][i])); if (pts.length > 1) X.el(svg, "polyline", { points: pts.join(" "), fill: "none", stroke: z[1], "stroke-width": 1.8 }); });
  (levels || []).forEach(function (x) { if (x.v < lo || x.v > hi) return; X.el(svg, "line", { x1: l, x2: l + iw, y1: Y(x.v), y2: Y(x.v), stroke: x.c, "stroke-width": 1.6, "stroke-dasharray": "7 5" }); X.el(svg, "text", { x: l + 6, y: Y(x.v) - 5, style: "fill:" + x.c + ";font-weight:700;font-size:12.5px;paint-order:stroke;stroke:var(--card);stroke-width:4px" }, x.n + " " + X.f(x.v)); });
  var cross = X.el(svg, "line", { y1: t, y2: vt + vh, stroke: "var(--ink2)", "stroke-opacity": 0 }), hit = X.el(svg, "rect", { x: l, y: t, width: iw, height: vt + vh - t, fill: "transparent" });
  hit.addEventListener("mousemove", function (e) { var b = svg.getBoundingClientRect(), i = Math.max(a, Math.min(N - 1, a + Math.floor(((e.clientX - b.left) / b.width * W - l) / bw))); cross.setAttribute("x1", Xx(i)); cross.setAttribute("x2", Xx(i)); cross.setAttribute("stroke-opacity", .45);
    X.tip(e, "<b>" + X.day(q.d[i], 1) + "</b><br>Open " + X.f(q.o[i]) + "<br>High " + X.f(q.h[i]) + "<br>Low " + X.f(q.l[i]) + "<br>Close " + X.f(q.c[i]) + (i ? " (" + (q.c[i] >= q.c[i - 1] ? "+" : "") + X.f((q.c[i] / q.c[i - 1] - 1) * 100, 1) + "%)" : "") + "<br>Volume " + X.f(q.v[i], 0)); });
  hit.addEventListener("mouseleave", function () { cross.setAttribute("stroke-opacity", 0); X.tip(); });
};
return X;
})();
