/* Live prices for pages other than live.html (used by Sector check). Same Upstox token and the same sums (live-core.js)
   as the Live page, which keeps its own copy of the fetching. The token stays in this browser and goes only to api.upstox.com. */
window.ASD_FEED = (function () {
"use strict";
var L = ASD_LIVE, API = "https://api.upstox.com/v3/market-quote/";
function tok() { try { return localStorage.getItem("asd_upstox_token") || ""; } catch (e) { return ""; } }
function call(path, keys) {
  var stop = new AbortController(), t = setTimeout(function () { stop.abort(); }, 20000);
  return fetch(API + path + "instrument_key=" + encodeURIComponent(keys.join(",")), { headers: { Accept: "application/json", Authorization: "Bearer " + tok() }, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: stop.signal })
    .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (r.ok && j.data) return j.data; var e = new Error("Upstox answered " + r.status); e.status = r.status; throw e; }); })
    .finally(function () { clearTimeout(t); });
}
/* opt: {D, base, draw(out, ms), state(name, ms)}; state is off, on, closed, expired or retry */
function start(opt) {
  var D = opt.D, base = opt.base, quotes = {}, prev = {}, prevDay = "", dead = {}, timer = null, busy = false, fails = 0, lastOk = 0, over = false;
  var codes = Object.keys(base.idx).map(function (n) { return base.idx[n][0]; }).concat(D.stocks.filter(function (a) { return base.rows[a[0]]; }).map(function (a) { return "NSE_EQ|" + base.rows[a[0]][0]; }));
  // one unknown code can fail a whole request: split until it is alone, then skip it
  function get(path, keys) { return call(path, keys).catch(function (e) { if (e.status !== 400 && e.status !== 404) throw e; if (keys.length === 1) { dead[keys[0]] = 1; return {}; }
    var h = keys.length >> 1; return get(path, keys.slice(0, h)).then(function (a) { return get(path, keys.slice(h)).then(function (b) { return Object.assign({}, a, b); }); }); }); }
  function pull(path, use) { var a = codes.filter(function (k) { return !dead[k]; }), p = Promise.resolve();
    for (var i = 0; i < a.length; i += 500) (function (part) { p = p.then(function () { return get(path, part); }).then(function (d) { Object.keys(d).forEach(function (n) { if (d[n] && d[n].instrument_token) use(d[n].instrument_token, d[n]); }); }); })(a.slice(i, i + 500)); return p; }
  function tick() {
    var today = L.dayOf(Date.now()) + (L.phase(Date.now()) === "before" ? " early" : ""), next = {}, c = {};
    return (prevDay === today ? Promise.resolve() : pull("ltp?", function (k, x) { if (x.cp > 0) c[k] = x.cp; }).then(function () { prev = c; prevDay = today; }))
      .then(function () { return pull("ohlc?interval=1d&", function (k, x) { var o = x.live_ohlc; if (!o || !(x.last_price > 0)) return;
        next[k] = { p: x.last_price, o: o.open, h: Math.max(o.high || 0, x.last_price), l: o.low > 0 ? Math.min(o.low, x.last_price) : x.last_price, v: o.volume, d: o.ts ? L.dayOf(+o.ts) : null }; }); })
      .then(function () { quotes = next; });
  }
  function every() { var n = 15; try { n = +JSON.parse(localStorage.getItem("asd_live_every")) || 15; } catch (e) {} return Math.max(15, n) * 1000; }
  function plan(ms) { clearTimeout(timer); timer = setTimeout(loop, ms); }
  function loop() {
    clearTimeout(timer); if (busy || over || document.hidden) return; if (!tok()) { opt.state("off"); return; }
    busy = true;
    tick().then(function () { busy = false; fails = 0; lastOk = Date.now(); var ph = L.phase(lastOk), out = L.compute(base, D, quotes, prev, lastOk);
      if (out.fresh) opt.draw(out, lastOk);
      opt.state(out.fresh && ph === "open" && out.day === L.dayOf(lastOk) ? "on" : "closed", lastOk);
      plan(ph === "open" ? every() : ph === "before" && L.minsOf(lastOk) >= 540 ? 30000 : 600000);
    }).catch(function (e) { busy = false; if (e.status === 401) { over = true; opt.state("expired"); return; }
      fails++; opt.state("retry", lastOk); plan((e.status === 429 ? 120 : Math.min(120, 15 * Math.pow(2, fails - 1))) * 1000); });
  }
  document.addEventListener("visibilitychange", function () { if (document.hidden) return; if (fails) plan(5000); else if (Date.now() - lastOk > 10000) loop(); });
  loop();
}
return { start: start, tok: tok };
})();
