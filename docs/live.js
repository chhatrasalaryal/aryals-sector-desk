/* Live page: gets prices from Upstox with the viewer's own token and draws them. Sums are in live-core.js.
   The token is kept only in this browser and is sent only to api.upstox.com. */
(function () {
"use strict";
var K = Desk, $ = K.$, esc = K.esc, f = K.f, pc = K.pc, L = ASD_LIVE, KEY = "asd_upstox_token", API = "https://api.upstox.com/v3/market-quote/";
var D, ST = {}, base, codes = [], quotes = {}, prev = {}, prevDay = "", dead = {}, out = null, timer = null, run = 0, busy = false, paused = false, fails = 0, lastOk = 0, mv = K.store("asd_live_mv") || "up", su = "act", T = {};
function tok() { try { return localStorage.getItem(KEY) || ""; } catch (e) { return ""; } }
function setTok(v) { try { if (v) localStorage.setItem(KEY, v); else localStorage.removeItem(KEY); return true; } catch (e) { return false; } }
function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

function call(path, keys) {
  var stop = new AbortController(), t = setTimeout(function () { stop.abort(); }, 20000);
  return fetch(API + path + "instrument_key=" + encodeURIComponent(keys.join(",")), { headers: { Accept: "application/json", Authorization: "Bearer " + tok() }, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: stop.signal })
    .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
      if (r.ok && j.data) return j.data;
      var x = (j.errors || [])[0] || {}, e = new Error(x.message || "Upstox answered " + r.status); e.status = r.status; throw e; }); })
    .finally(function () { clearTimeout(t); });
}
// one code Upstox doesn't know can fail the whole request, so split it until the bad one is alone, then skip it
function get(path, keys) {
  return call(path, keys).catch(function (e) {
    if (e.status !== 400 && e.status !== 404) throw e;
    if (keys.length === 1) { dead[keys[0]] = 1; return {}; }
    var h = keys.length >> 1;
    return get(path, keys.slice(0, h)).then(function (a) { return get(path, keys.slice(h)).then(function (b) { return Object.assign({}, a, b); }); });
  });
}
function pull(path, use) {
  var a = codes.filter(function (k) { return !dead[k]; }), p = Promise.resolve();
  for (var i = 0; i < a.length; i += 500) (function (part) { p = p.then(function () { return get(path, part); }).then(function (d) { Object.keys(d).forEach(function (n) { if (d[n] && d[n].instrument_token) use(d[n].instrument_token, d[n]); }); }); })(a.slice(i, i + 500));
  return p;
}
function tick(mine) {
  var today = L.dayOf(Date.now()) + (L.phase(Date.now()) === "before" ? " early" : ""), next = {}, first = prevDay === today ? Promise.resolve() : (function () { var c = {}; return pull("ltp?", function (k, x) { if (x.cp > 0) c[k] = x.cp; }).then(function () { if (mine === run) { prev = c; prevDay = today; } }); })();
  return first.then(function () { return pull("ohlc?interval=1d&", function (k, x) {
    var o = x.live_ohlc; if (!o || !(x.last_price > 0)) return;
    next[k] = { p: x.last_price, o: o.open, h: Math.max(o.high || 0, x.last_price), l: o.low > 0 ? Math.min(o.low, x.last_price) : x.last_price, v: o.volume, d: o.ts ? L.dayOf(+o.ts) : null }; }); })
    .then(function () { if (mine === run) quotes = next; });
}

function say(t, c, w) { $("state").textContent = t; $("dot").className = "dot" + (c ? " " + c : ""); $("when").textContent = w || ""; }
function clock(ms) { return new Date(ms).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", second: "2-digit" }); }
function note(t, c) { $("note").innerHTML = t ? '<div class="banner ' + (c || "t-warn") + '" style="margin-bottom:14px"><span>' + t + "</span></div>" : ""; }
function every() { return Math.max(15, +$("every").value || 15) * 1000; }
function plan(ms) { clearTimeout(timer); if (!paused && tok()) timer = setTimeout(loop, ms); }
function loop() {
  clearTimeout(timer); if (busy || paused || !tok() || !base) return; if (document.hidden) return;
  var mine = run; busy = true;
  tick(mine).then(function () { busy = false; if (mine !== run) return loop(); fails = 0; lastOk = Date.now(); show(); if (paused) say("Paused", "", "prices from " + clock(lastOk));
    var p = L.phase(Date.now()); if (p === "open") plan(every()); else plan(p === "before" && L.minsOf(Date.now()) >= 540 ? 30000 : 600000);
  }, function (e) { busy = false; if (mine !== run) return loop();
    if (e.status === 401) { setTok(""); stop(); ask("Upstox didn’t accept this token. It may be mistyped, replaced by a newer one, or more than a year old. Please paste a new one."); return; }
    fails++; var s = e.status === 429 ? 120 : Math.min(120, 15 * Math.pow(2, fails - 1));
    say(e.status === 429 ? "Upstox asked to slow down" : e.status ? "Upstox: " + e.message : "Can’t reach Upstox", "bad", "Trying again in " + s + " sec." + (lastOk ? " Prices below are from " + clock(lastOk) + "." : "")); plan(s * 1000); });
}
function stop() { run++; clearTimeout(timer); quotes = {}; prev = {}; prevDay = ""; dead = {}; out = null; lastOk = 0; fails = 0; $("main").hidden = true; $("bar").hidden = true; note(""); }
function ask(msg) { $("setup").hidden = false; $("setMsg").innerHTML = msg ? '<div class="banner t-bad" style="margin-bottom:10px">' + esc(msg) + "</div>" : ""; }
function begin() { $("setup").hidden = true; $("bar").hidden = false; paused = false; $("pause").textContent = "Pause"; say("Connecting…"); loop(); }

function was(now, then, d, unit) { return then == null || now == null ? "" : '<span class="was">last close ' + f(then, d) + (unit || "") + "</span>"; }
function tile(v, label, w) { return '<div class="tile"><b>' + v + "</b><span>" + label + "</span>" + (w || "") + "</div>"; }
function two(a, b) { return '<span class="up">' + f(a, 0) + '</span> / <span class="dn">' + f(b, 0) + "</span>"; }
function put(id, cols, rows, sort, empty) { if (T[id]) T[id].set(rows); else T[id] = K.table($(id), cols, rows, sort, empty); }
var stockCell = { h: "Stock", l: 1, v: function (x) { return x.s; }, r: function (x) { return K.stock(x.s) + ' <a class="sk" href="' + K.tvUrl(x.s) + '" target="_blank" rel="noopener">chart</a><div class="note">' + esc((x.name || "").slice(0, 28)) + "</div>"; } }, star = { h: "", r: function (x) { return K.star(x.s); } },
  price = { h: "Price", v: function (x) { return x.p; }, r: function (x) { return "<b>" + f(x.p) + "</b>"; } }, chg = { h: "Today", v: function (x) { return x.r; }, r: function (x) { return pc(x.r, 2); } }, pace = { h: "Volume pace", v: function (x) { return x.pace; }, r: function (x) { return x.pace == null ? "–" : f(x.pace, 1) + "×"; } };
var CL = { "Broke out": "gA", "Near": "rk-w", "Ran away": "rk-w", "Slipped back": "bt-r", "Waiting": "gC", "Stop level hit": "bt-r" };

function show() {
  var now = Date.now(), ph = L.phase(now); out = L.compute(base, D, quotes, prev, now);
  if (!out.fresh) { $("main").hidden = true; say("Connected", "on", "checked " + clock(now)); var n = Object.keys(quotes).length;
    note(!n ? "Upstox accepted the token but sent no prices. This page will keep trying." : ph === "open" ? "No trades yet today. If NSE is on holiday, this page stays empty until the next session." : "The market is closed, and the <a href=\"./\">main page</a> already has the full close of <b>" + K.day(base.d, 1) + "</b>. Live numbers start at 9:15 AM on the next trading day.", "t-good"); return; }
  var live = ph === "open" && out.day === L.dayOf(now); say(live ? "Live" : "Market closed", live ? "on" : "", (live ? "updated " + clock(now) : "prices of " + K.day(out.day, 1)));
  note(out.stale ? "The main page missed a daily update, so averages, highs, sector scores and setups here are at least one session behind. Today’s price changes are right. Press “Refresh data” after 4 PM to fix it." : "");
  $("main").hidden = false; $("meta").innerHTML = "Compared with the close of <b>" + K.day(base.d, 1) + "</b> · " + f(out.n, 0) + " stocks traded today";
  $("strip").innerHTML = out.indices.map(function (i) { var v = i.name === "India VIX"; return '<div class="ix"><b>' + esc(i.name) + "</b><span>" + f(i.p, v ? 2 : 0) + "</span> " + (v ? '<span class="' + (i.r > 0 ? "dn" : "up") + '" style="font:inherit">' + (i.r > 0 ? "+" : "") + f(i.r, 2) + "%</span>" : pc(i.r, 2)) + '<div class="note">' + (i.a20 == null ? "&nbsp;" : (i.a20 ? "Above" : "Below") + " 20-day average") + "</div></div>"; }).join("") + '<div class="ix"><b>Average stock</b><span></span> ' + pc(out.avg, 2) + '<div class="note">all tradable, equal weight</div></div>';
  var b = out.b, y = (D.btable || [])[0] || {}, m = D.market, h = D.hl.today, frac = b.up + b.dn ? b.up / (b.up + b.dn) * 100 : 0;
  $("brSub").textContent = f(frac, 0) + "% of moving stocks are up. Percentages and highs use tradable stocks; the other counts use every NSE stock that traded today.";
  $("tiles").innerHTML = tile(two(b.up, b.dn), "Up / down") + tile(two(b.u45, b.d45), "Up / down 4.5%+", '<span class="was">last close ' + f(y.u45, 0) + " / " + f(y.d45, 0) + "</span>") + tile(two(b.u20, b.d20), "Up / down 20%+ in 5 days", '<span class="was">last close ' + f(y.u20, 0) + " / " + f(y.d20, 0) + "</span>") +
    [["p20", "Above 20-day"], ["p50", "Above 50-day"], ["p200", "Above 200-day"]].map(function (k) { return tile(f(b[k[0]], 1) + "%", k[1], was(b[k[0]], m[k[0]], 1, "%")); }).join("") +
    [["m1", "1-month highs / lows"], ["m6", "6-month highs / lows"], ["y1", "52-week highs / lows"]].map(function (k, i) { return tile(two(out.hl[i][0], out.hl[i][1]), k[1], '<span class="was">last close ' + h[k[0]][0] + " / " + h[k[0]][1] + "</span>"); }).join("");
  bigMoves(); setups(); movers(); watch();
  put("tSE", [{ h: "#", v: function (x) { return -x.rank; }, r: function (x) { var c = x.was - x.rank; return x.rank + (c ? ' <span class="' + (c > 0 ? "up" : "dn") + '">' + (c > 0 ? "▲" : "▼") + Math.abs(c) + "</span>" : ""); } }, { h: "Sector", l: 1, v: function (x) { return x.name; }, r: function (x) { return "<b>" + K.sector(x.name) + '</b> <span class="mut">' + x.n + "</span>"; } },
    { h: "Score", v: function (x) { return x.score; }, r: function (x) { return x.score + ' <span class="mut">was ' + x.wasScore + "</span>"; } }, { h: "Today", v: function (x) { return x.r1d; }, r: function (x) { return pc(x.r1d, 2); } }, { h: "Stocks up", v: function (x) { return x.live ? x.up / x.live : null; }, r: function (x) { return x.up + " of " + x.live; } },
    { h: "1W", v: function (x) { return x.r1w; }, r: function (x) { return pc(x.r1w); } }, { h: "1M", v: function (x) { return x.r1m; }, r: function (x) { return pc(x.r1m); } }, { h: "3M", v: function (x) { return x.r3m; }, r: function (x) { return pc(x.r3m); } }, { h: "% > 50D", v: function (x) { return x.p50; }, r: function (x) { return f(x.p50, 0) + "%"; } }], out.sectors, 0);
  bars();
}
// big falls and rises stay on screen whichever Movers tab is open
function big(d) { return trad(function (x) { return x.r * d >= .1; }).sort(function (a, b) { return (out.stocks[b].r - out.stocks[a].r) * d; }); }
function bigMoves() { var el = $("big"); if (!el) return;
  el.innerHTML = [[-1, "Down 10% or more"], [1, "Up 10% or more"]].map(function (k) { var a = big(k[0]); return '<div class="bigr"><b>' + k[1] + " (" + a.length + ")</b>" + (a.slice(0, 20).map(function (s) { return '<span class="bm">' + K.stock(s) + " " + pc(out.stocks[s].r * 100, 1) + "</span>"; }).join("") || '<span class="mut">None right now</span>') + (a.length > 20 ? '<span class="mut">and ' + (a.length - 20) + " more</span>" : "") + "</div>"; }).join(""); }
function setups() { if (!out || !out.fresh) return; var a = out.setups, act = a.filter(function (x) { return x.st !== "Waiting" && x.st !== "Stop level hit"; }), n = a.filter(function (x) { return x.st === "Broke out"; }).length, fr = D.brief && D.brief.frame;
  $("suN").textContent = n + " broke out";
  $("stn").innerHTML = fr === "Sit out" || fr === "Play small" ? '<div class="banner stn ' + (fr === "Sit out" ? "t-bad" : "t-warn") + '"><b>Market check at the last close: ' + fr.toLowerCase() + ".</b> <span>" + (fr === "Sit out" ? "Treat these as a watchlist." : "Use half your normal size.") + "</span></div>" : "";
  put("tSU", [star, stockCell, { h: "Now", l: 1, v: function (x) { return -x.o; }, r: function (x) { return '<span class="vd ' + CL[x.st] + '">' + x.st + "</span>"; } }, { h: "Setup", l: 1, v: function (x) { return x.setup; }, r: function (x) { return '<span class="g g' + x.grade + '">' + x.grade + "</span> " + esc(x.setup); } }, price, chg,
    { h: "Buy above", v: function (x) { return x.entry; }, r: function (x) { return "<b>" + f(x.entry) + "</b>"; } }, { h: "From buy level", v: function (x) { return x.gap; }, r: function (x) { return pc(x.gap); } }, { h: "Stop", v: function (x) { return x.stop; }, r: function (x) { return f(x.stop); } }, pace, { h: "RS", v: function (x) { return x.rs; }, r: function (x) { return x.rs; } }], su === "all" ? a : act, null, "No setup is near its buy level right now."); }
function row(a) { var q = out.stocks[a[0]]; return q ? { s: a[0], name: a[1], sector: a[2], rs: a[8], p: q.p, r: q.r * 100, pace: q.pace, val: q.val, cap: (ST[a[0]] || {}).cap, hi: q.hi[2] ? "52-week high" : q.hi[1] ? "6-month high" : q.hi[0] ? "1-month high" : q.lo[2] ? "52-week low" : q.lo[1] ? "6-month low" : q.lo[0] ? "1-month low" : "" } : null; }
var list = [star, stockCell, { h: "Sector", l: 1, v: function (x) { return x.sector; }, r: function (x) { return K.sector(x.sector); } }, price, chg, pace, { h: "Traded", v: function (x) { return x.val; }, r: function (x) { return x.val == null ? "–" : "₹" + f(x.val, 1) + " Cr"; } }, { h: "New", l: 1, v: function (x) { return x.hi; }, r: function (x) { return x.hi ? '<span class="vd ' + (/high/.test(x.hi) ? "gA" : "bt-r") + '">' + x.hi + "</span>" : ""; } }, { h: "RS", v: function (x) { return x.rs; }, r: function (x) { return x.rs; } }];
function movers() { if (!out || !out.fresh) return; var c = $("mvCap").value, a = D.stocks.map(row).filter(function (x) { return x && (!c || x.cap === c); }), by = { up: function (x) { return x.r; }, dn: function (x) { return -x.r; }, vol: function (x) { return x.pace; }, val: function (x) { return x.val; } }[mv];
  a = a.filter(function (x) { return by(x) != null && (mv === "up" || mv === "dn" ? by(x) > 0 : mv !== "vol" || x.pace >= 2); }).sort(function (x, y) { return by(y) - by(x); }).slice(0, 20); put("tMV", list, a); }
function watch() { if (!out || !out.fresh) return; var w = K.store("asd_watch") || [], at = {}; D.stocks.forEach(function (a) { at[a[0]] = a; });
  put("tWL", list, w.map(function (s) { return at[s] ? row(at[s]) : out.stocks[s] ? row([s, "", "", 0, 0, 0, 0, 0, null]) : null; }).filter(Boolean), null, "Nothing here yet. Tap ☆ next to a stock."); }

// Copy bar at the bottom of every section: all names at one go, in the form TradingView's watchlist accepts
function tvSym(s) { return "NSE:" + s.replace(/-/g, "_"); }   // TradingView writes BAJAJ-AUTO as BAJAJ_AUTO, but keeps M&M
function shown(id) { return [].map.call(document.querySelectorAll("#" + id + " [data-star]"), function (b) { return b.getAttribute("data-star"); }); }   // in the order on screen
function names(a) { return a.sort(function (x, y) { return y.r - x.r; }).map(function (x) { return x.s; }); }
function anyStock(fn) { return names(Object.keys(out.stocks).map(function (s) { return out.stocks[s]; }).filter(fn)); }
function trad(fn, sec) { return names(D.stocks.filter(function (a) { return !sec || sec.indexOf(a[2]) >= 0; }).map(function (a) { return out.stocks[a[0]]; }).filter(function (x) { return x && fn(x); })); }
var BR = [["52-week highs", function () { return trad(function (x) { return x.hi[2]; }); }], ["6-month highs", function () { return trad(function (x) { return x.hi[1]; }); }], ["1-month highs", function () { return trad(function (x) { return x.hi[0]; }); }],
  ["Up 4.5% or more", function () { return anyStock(function (x) { return x.r >= .045; }); }], ["Up 20%+ in 5 days", function () { return anyStock(function (x) { return x.r5 >= .2; }); }],
  ["Down 4.5% or more", function () { return anyStock(function (x) { return x.r <= -.045; }).reverse(); }], ["Down 20%+ in 5 days", function () { return anyStock(function (x) { return x.r5 != null && x.r5 <= -.2; }).reverse(); }],
  ["1-month lows", function () { return trad(function (x) { return x.lo[0]; }).reverse(); }], ["6-month lows", function () { return trad(function (x) { return x.lo[1]; }).reverse(); }], ["52-week lows", function () { return trad(function (x) { return x.lo[2]; }).reverse(); }]];
function secOpts() { return ["Top 3 sectors", "Top 5 sectors"].concat(out.sectors.map(function (x) { return x.name; }).sort()); }
var BARS = [
  { at: "big", opts: function () { return ["Down 10% or more", "Up 10% or more"]; }, label: "Stocks:", list: function (o) { return big(o.charAt(0) === "D" ? -1 : 1); }, name: function (o) { return o.replace("%", " percent"); } },
  { at: "tiles", opts: function () { return BR.map(function (x) { return x[0]; }); }, label: "Stocks:", list: function (o) { return BR.filter(function (x) { return x[0] === o; })[0][1](); }, name: function (o) { return o; } },
  { at: "tSU", list: function () { return shown("tSU"); }, name: function () { return su === "all" ? "All setups" : "Setups moving"; } },
  { at: "tSE", opts: secOpts, label: "Stocks in", list: function (o) { var m = /^Top (\d) sectors$/.exec(o); return trad(function () { return true; }, m ? out.sectors.slice(0, +m[1]).map(function (x) { return x.name; }) : [o]); }, name: function (o) { return o; } },
  { at: "tMV", list: function () { return shown("tMV"); }, name: function () { return { up: "Gainers", dn: "Losers", vol: "Unusual volume", val: "Most traded" }[mv] + ($("mvCap").value ? " " + $("mvCap").value : ""); } },
  { at: "tWL", list: function () { return shown("tWL").concat(K.store("asd_watch") || []); }, name: function () { return "Watchlist"; } }];
function uniq(a) { return a.filter(function (s, i) { return a.indexOf(s) === i; }); }
function copy(t) {
  function old() { var a = document.createElement("textarea"), ok = false; a.value = t; a.style.cssText = "position:fixed;opacity:0"; document.body.appendChild(a); a.select(); try { ok = document.execCommand("copy"); } catch (e) {} a.remove(); if (!ok) throw new Error("copy"); }
  return navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(t).catch(old) : new Promise(function (r) { old(); r(); });
}
function bars() {
  if (!out || !out.fresh) return;
  BARS.forEach(function (b) {
    if (!$(b.at)) return;
    if (!b.el) {
      b.el = document.createElement("div"); b.el.className = "cpbar";
      b.el.innerHTML = (b.opts ? '<label class="note">' + b.label + " <select>" + b.opts().map(function (o) { return "<option>" + esc(o) + "</option>"; }).join("") + "</select></label>" : "") +
        '<button class="btn" type="button"></button><button class="btn" type="button" style="background:var(--card)" title="A file for TradingView’s “Import list”">Save as file</button><span class="note" role="status"></span>';
      $(b.at).closest("section").appendChild(b.el);
      var x = b.el.querySelectorAll("button"), msg = b.el.querySelector("[role=status]"), sel = b.sel = b.el.querySelector("select"); b.cp = x[0]; b.sv = x[1];
      b.get = function () { return uniq(b.list(sel && sel.value)).map(tvSym); };
      var tell = function (h) { msg.innerHTML = h; clearTimeout(b.t); b.t = setTimeout(function () { msg.textContent = ""; }, 20000); }, many = function (n) { return n + (n === 1 ? " name" : " names"); };
      if (sel) sel.onchange = function () { msg.textContent = ""; bars(); };
      b.cp.onclick = function () { var a = b.get(); copy(a.join(",")).then(function () { tell("<b>" + many(a.length) + " copied.</b> In your TradingView watchlist press <b>+</b>, paste, then press Enter."); }, function () { tell("This browser blocked copying. Use “Save as file” instead."); }); };
      b.sv.onclick = function () { var a = b.get(), l = document.createElement("a"), u = URL.createObjectURL(new Blob([a.join(",")], { type: "text/plain" })); l.href = u; l.download = (b.name(sel && sel.value) + " " + K.day(out.day)).replace(/[^\w .-]+/g, " ").replace(/ +/g, " ") + ".txt"; document.body.appendChild(l); l.click(); l.remove(); setTimeout(function () { URL.revokeObjectURL(u); }, 5000);
        tell("<b>" + many(a.length) + " saved.</b> In TradingView click the watchlist’s name, choose <b>Import list…</b> and pick this file."); };
    }
    var n = b.get().length; b.cp.textContent = n ? "Copy all " + n + " for TradingView" : "Nothing to copy"; b.cp.disabled = b.sv.disabled = !n; b.cp.style.opacity = b.sv.style.opacity = n ? "" : ".5";
  });
}

function seg(id, fn) { document.querySelectorAll("#" + id + " button").forEach(function (b) { b.onclick = function () { document.querySelectorAll("#" + id + " button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); }); fn(b.dataset.v); }; }); }
seg("suSel", function (v) { su = v; setups(); bars(); }); document.querySelectorAll("#mvSel button").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.v === mv); }); seg("mvSel", function (v) { mv = v; K.store("asd_live_mv", v); T.tMV = null; movers(); bars(); }); $("mvCap").onchange = function () { movers(); bars(); };
document.addEventListener("click", function (e) { if (e.target.closest("[data-star]")) setTimeout(function () { watch(); bars(); }, 0); });
$("tokForm").onsubmit = function (e) { e.preventDefault(); var v = $("tok").value.trim().replace(/^Bearer\s+/i, ""); $("tok").value = ""; if (!v) return; if (!/^[\x21-\x7e]+$/.test(v)) return ask("That doesn’t look like a token. Copy it again with the copy icon in Upstox."); if (!setTok(v)) return ask("This browser is blocking storage for the site, so the token can’t be kept."); if (base) begin(); };
$("pause").onclick = function () { paused = !paused; this.textContent = paused ? "Resume" : "Pause"; if (paused) { clearTimeout(timer); say("Paused", "", lastOk ? "prices from " + clock(lastOk) : ""); } else loop(); };
$("off").onclick = function () { setTok(""); stop(); ask(); };
$("every").value = String(K.store("asd_live_every") || 15); $("every").onchange = function () { K.store("asd_live_every", +this.value); if (L.phase(Date.now()) === "open") plan(1000); };
document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - lastOk > 10000 && !fails) loop(); else if (!document.hidden && fails) plan(5000); });

if (!tok()) ask();
Promise.all([K.load("data.json"), K.load("stocks.json"), K.chart("_live.json").catch(function () { return null; })]).then(function (a) {
  D = a[0]; ST = K.rows(a[1]); base = a[2];
  if (!D || !base) { base = null; note("The reference file for live prices isn’t ready yet. It is made with each daily update, after 4 PM on trading days. You can connect Upstox now."); return; }
  codes = Object.keys(base.idx).map(function (n) { return base.idx[n][0]; }).concat(Object.keys(base.rows).map(function (s) { return "NSE_EQ|" + base.rows[s][0]; }));
  if (tok()) begin();
});
})();
