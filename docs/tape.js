/* Live index strip at the top of every page. Prices come from Upstox with the viewer's own token (the one saved on
   the Live page); it stays in this browser and goes only to api.upstox.com. Contract codes come from tape.json. */
(function () {
"use strict";
// Upstox calls IXIX "US Tech 100", but its level is the Nasdaq Composite's, not the Nasdaq 100's
// name, code (or the futures in tape.json), decimals, minutes Upstox runs behind, tooltip
var ITEMS = [
  ["Nifty 50", "NSE_INDEX|Nifty 50", 0, 0], ["Sensex", "BSE_INDEX|SENSEX", 0, 0], ["Bank Nifty", "NSE_INDEX|Nifty Bank", 0, 0], ["Midcap Nifty", "NSE_INDEX|NIFTY MID SELECT", 0, 0, "Nifty Midcap Select, the one with futures and options"], ["Fin Nifty", "NSE_INDEX|Nifty Fin Service", 0, 0],
  ["USD/INR", "USDINR", 2, 0, "Rupees per dollar, most traded NSE futures contract"], ["Crude oil ₹", "CRUDEOIL", 0, 0, "MCX crude oil, rupees a barrel, most traded futures contract"], ["Gold ₹", "GOLD", 0, 0, "MCX gold, rupees per 10 grams, most traded futures contract"],
  ["GIFT Nifty", "GLOBAL_INDEX|SGX NIFTY", 0, 2], ["India VIX", "NSE_INDEX|India VIX", 2, 0, "Expected swings in the Nifty. Rising VIX means more fear"], ["Dow Jones", "GLOBAL_INDEX|^DJI", 0, 0], ["S&P 500", "GLOBAL_INDEX|^GSPC", 0, 0], ["Nasdaq", "GLOBAL_INDEX|IXIX", 0, 0],
  ["Nikkei", "GLOBAL_INDEX|^N225", 0, 15, "Japan"], ["Hang Seng", "GLOBAL_INDEX|^HSI", 0, 15, "Hong Kong"], ["FTSE 100", "GLOBAL_INDEX|^FTSE", 0, 15, "UK"]];
// the same thing on TradingView; 1! is the nearest futures contract
var TV = { "Nifty 50": "NSE:NIFTY", "Sensex": "BSE:SENSEX", "Bank Nifty": "NSE:BANKNIFTY", "Midcap Nifty": "NSE:NIFTY_MID_SELECT", "Fin Nifty": "NSE:CNXFINANCE", "USD/INR": "NSE:USDINR1!", "Crude oil ₹": "MCX:CRUDEOIL1!", "Gold ₹": "MCX:GOLD1!", "GIFT Nifty": "NSEIX:NIFTY1!", "India VIX": "NSE:INDIAVIX", "Dow Jones": "DJ:DJI", "S&P 500": "SP:SPX", "Nasdaq": "NASDAQ:IXIC", "Nikkei": "TVC:NI225", "Hang Seng": "HSI:HSI", "FTSE 100": "FTSE:UKX" };
var URL = "https://api.upstox.com/v2/market-quote/quotes?instrument_key=", FUT = null, pick = {}, last = null, timer = null, busy = false, fails = 0;
function get(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
function num(x, d) { return Number(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }); }
function ist(ms, o) { o.timeZone = "Asia/Kolkata"; return new Date(ms).toLocaleString("en-IN", o); }

/* Upstox's world rates can stop before the close, sit a fixed number of points off, or count GIFT Nifty's change from
   an old close. world.json (scripts/world.py) has the official closes; this puts Upstox's moves on top of them. */
var WORLD = null, worldAt = 0, ZONE = { "Dow Jones": "America/New_York", "S&P 500": "America/New_York", "Nasdaq": "America/New_York", "Nikkei": "Asia/Tokyo", "Hang Seng": "Asia/Hong_Kong", "FTSE 100": "Europe/London" };
function world() { if (WORLD && Date.now() - worldAt < 1800000) return Promise.resolve();
  return fetch("world.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (w) { WORLD = w; worldAt = Date.now(); }).catch(function () { WORLD = WORLD || {}; }); }
function giftSession(t) { var d = new Date(t + 19800000), m = d.getUTCHours() * 60 + d.getUTCMinutes(), day = Math.floor((t + 19800000) / 86400000); return m < 380 ? (day - 1) + "b" : day + (m < 960 ? "a" : "b"); }   // 06:30-15:40 and 16:35-02:45 IST
function fix(name, u) {
  var w = WORLD && WORLD[name]; if (!w) return u;
  if (name === "GIFT Nifty") { if (u.t < w.t) return { p: w.c, c: w.c - w.p, t: w.t }; if (u.t - w.t > 5 * 86400000) return u;
    return giftSession(u.t) === giftSession(w.t) ? { p: u.p, c: u.p - w.p, t: u.t } : { p: u.p, c: u.p - w.c, t: u.t, n: "Change since " + ist(w.t, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) }; }
  var day = new Date(u.t).toLocaleDateString("en-CA", { timeZone: ZONE[name] }), was = u.p - u.c, done = { p: w.c, c: w.c - w.p, t: w.t || Date.parse(w.d + "T12:00:00Z") };
  if (day <= w.d || Math.abs(was - w.p) < Math.abs(was - w.c) && Math.abs(was / w.p - 1) < .004 && Date.parse(day) - Date.parse(w.d) < 5 * 86400000) return done;      // that session is over (or it is a holiday): official close
  return Math.abs(was / w.c - 1) < .006 ? { p: w.c + u.c, c: u.c, t: u.t } : u;      // a new session: Upstox's move on the official close
}

var css = document.createElement("style");
css.textContent = ".tape{position:sticky;top:0;z-index:15;background:var(--card);border-bottom:1px solid var(--edge)}.tapeo{max-width:1500px;margin:0 auto;display:flex;align-items:stretch}.tapei{flex:1;min-width:0;padding:3px 4px 3px 10px;display:grid;grid-template-columns:repeat(8,minmax(0,1fr))}" +
  ".tc{padding:3px 6px;border-left:1px solid var(--line);min-width:0;line-height:1.3;white-space:nowrap}.tc:nth-child(8n+1){border-left:0}a.tc{color:inherit;text-decoration:none;border-radius:4px}a.tc:hover{background:var(--hover)}a.tc:hover .tn span{text-decoration:underline}a.tc:focus-visible{outline-offset:-3px}.tn{display:flex;align-items:center;gap:5px;font-size:11.5px;font-weight:600;color:var(--ink2);overflow:hidden}.tn small{font-size:10.5px;font-weight:500;margin-left:auto}" +
  ".tn i{flex:none;width:6px;height:6px;border-radius:50%;background:var(--good)}.tv{display:flex;justify-content:space-between;gap:4px;font-size:13px;font-variant-numeric:tabular-nums}.tv b{font-weight:700}.tv span{font-size:12px;font-weight:600}" +
  ".tapeb{flex:none;align-self:center;margin:0 8px 0 2px;padding:5px 6px;border:1px solid var(--line);border-radius:7px;background:none;color:var(--ink);font:600 12px var(--sans);cursor:pointer;white-space:nowrap}.tapeb:hover{background:var(--hover)}.tapeb:focus-visible{outline:3px solid var(--blue);outline-offset:1px}" +
  ".tape.off{position:absolute;left:50%;transform:translateX(-50%);border:0;background:none}.tape.off .tapei{display:none}.tape.off .tapeb{margin:0;padding:1px 12px 2px;background:var(--y);border:1px solid var(--edge);border-top:0;border-radius:0 0 8px 8px}" +
  ".tapem{grid-column:1/-1;padding:3px 8px;font-size:12.5px}html{scroll-padding-top:calc(var(--tape,0px) + 8px)}" +
  "@media(max-width:1100px){.tc{padding:3px 4px}}@media(max-width:900px){.tape.off{position:static;transform:none}.tape.off .tapeo{justify-content:center}.tapei{display:flex;overflow-x:auto;scrollbar-width:none;padding:3px 6px}.tapei::-webkit-scrollbar{display:none}.tc{flex:0 0 auto;min-width:118px}.tc:nth-child(8n+1){border-left:1px solid var(--line)}.tc:first-child{border-left:0}.tapem{order:-1;flex:0 0 auto}}";
document.head.appendChild(css);
var bar = document.createElement("div"), box = document.createElement("div");
bar.className = "tape"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", "Live indices"); box.className = "tapei";
// hide or show; the choice is remembered for every page, and nothing is fetched while hidden
var off = get("asd_tape_off") === "1", row = document.createElement("div"), btn = document.createElement("button");
row.className = "tapeo"; btn.className = "tapeb"; btn.type = "button"; row.appendChild(box); row.appendChild(btn); bar.appendChild(row);
function shut() { bar.classList.toggle("off", off); btn.textContent = off ? "Show indices ▾" : "Hide ▴"; btn.title = off ? "Show live indices" : "Hide live indices on every page"; btn.setAttribute("aria-expanded", String(!off)); size(); }
btn.onclick = function () { off = !off; try { localStorage.setItem("asd_tape_off", off ? "1" : ""); } catch (e) {} shut(); if (!off) again(); };
window.addEventListener("storage", function (e) { if (e.key !== "asd_tape_off") return; off = e.newValue === "1"; shut(); if (!off) again(); });
document.body.insertBefore(bar, document.body.firstChild);
function size() { document.documentElement.style.setProperty("--tape", (off ? 0 : bar.offsetHeight) + "px"); }
if (window.ResizeObserver) new ResizeObserver(size).observe(bar);

function cell(it, q) {
  var a = '<a class="tc" href="https://www.tradingview.com/chart/?symbol=' + encodeURIComponent(TV[it[0]]) + '" target="_blank" rel="noopener" title="';
  if (!q) return a + 'Open the chart"><div class="tn">' + esc(it[0]) + '</div><div class="tv"><b>–</b></div></a>';
  var now = Date.now(), live = now - q.t < (it[3] + 10) * 60000, was = q.p - q.c, pct = was > 0 ? q.c / was * 100 : 0, up = Math.abs(pct) < .005 ? 0 : pct, day = { day: "numeric", month: "short" }, today = ist(q.t, day) === ist(now, day);
  var tip = (it[4] ? it[4] + ". " : "") + (q.n || "Change from the last close") + ". Last traded " + ist(q.t, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) + " IST" + (it[3] ? ". Upstox sends this one about " + it[3] + " minutes late" : "");
  var good = it[0] === "India VIX" ? -up : up;
  return a + esc("Open the chart. " + tip) + '"><div class="tn">' + (live ? "<i></i>" : "") + "<span>" + esc(it[0]) + "</span>" + (live ? (it[3] > 5 ? "<small>" + it[3] + "m late</small>" : "") : "<small>" + (today ? ist(q.t, { hour: "numeric", minute: "2-digit" }) : ist(q.t, day)) + "</small>") + '</div><div class="tv"><b>' + num(q.p, it[2]) + '</b><span class="' + (good > 0 ? "up" : good < 0 ? "dn" : "mut") + '">' + (up > 0 ? "+" : "") + num(up, 2) + "%</span></div></a>";
}
// never redraw between a press and its click, or the click is lost
var held = false, due = null, rel;
box.addEventListener("pointerdown", function () { clearTimeout(rel); held = true; });
["pointerup", "pointercancel"].forEach(function (n) { document.addEventListener(n, function () { clearTimeout(rel); rel = setTimeout(function () { held = false; if (due) { var d = due; due = null; draw(d.m); } }, 300); }); });
function draw(msg) { if (held) { due = { m: msg }; return; } var x = box.scrollLeft, on = [].indexOf.call(box.querySelectorAll(".tc"), document.activeElement); box.innerHTML = (msg ? '<div class="tapem">' + msg + "</div>" : "") + ITEMS.map(function (it) { return cell(it, last && last.q[it[0]]); }).join(""); box.scrollLeft = x; if (on >= 0) box.querySelectorAll(".tc")[on].focus({ preventScroll: true }); size(); }
function ask(t) { box.innerHTML = '<div class="tapem">' + t + "</div>"; size(); }

function plan(ms) { clearTimeout(timer); timer = setTimeout(loop, ms); }
function loop() {
  clearTimeout(timer); if (busy || off || document.hidden) return;
  var tok = get("asd_upstox_token"); if (!tok) { ask('Live Nifty, Sensex, Bank Nifty, rupee, crude, gold and world indices show here. <a href="live.html">Connect Upstox</a>'); plan(5000); return; }
  busy = true; var stop = new AbortController(), t = setTimeout(function () { stop.abort(); }, 20000);
  world().then(function () { return FUT ? FUT : fetch("tape.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; }); }).then(function (f) { FUT = f;
    var codes = []; ITEMS.forEach(function (it) { if (it[1].indexOf("|") > 0) codes.push(it[1]); else if (pick[it[1]]) codes.push(pick[it[1]]); else (f[it[1]] || []).forEach(function (c) { if (c[1] > Date.now()) codes.push(c[0]); }); });
    return fetch(URL + encodeURIComponent(codes.join(",")), { headers: { Accept: "application/json", Authorization: "Bearer " + tok }, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: stop.signal });
  }).then(function (r) { if (!r.ok) { var e = new Error("Upstox " + r.status); e.status = r.status; throw e; } return r.json(); }).then(function (j) {
    var by = {}, q = {}, d = j.data || {}, any = false; Object.keys(d).forEach(function (n) { var x = d[n]; if (x && x.last_price > 0) by[x.instrument_token] = x; });
    ITEMS.forEach(function (it) { var k = it[1];
      // futures: stay with the contract that trades the most, so the strip rolls over by itself near expiry
      if (k.indexOf("|") < 0) { if (!pick[k]) { var best = null; (FUT[k] || []).forEach(function (c) { var x = by[c[0]]; if (x && (!best || (x.volume || 0) > (by[best].volume || 0))) best = c[0]; }); if (best && by[best].volume > 0) pick[k] = best; k = best; } else k = pick[k]; }
      var x = by[k]; if (x) q[it[0]] = fix(it[0], { p: x.last_price, c: x.net_change || 0, t: +x.last_trade_time || 0 }); else if (last && last.q[it[0]]) q[it[0]] = last.q[it[0]]; });
    busy = false; fails = 0; last = { at: Date.now(), q: q }; try { localStorage.setItem("asd_tape", JSON.stringify(last)); } catch (e) {}
    draw(); any = ITEMS.some(function (it) { var x = q[it[0]]; return x && Date.now() - x.t < (it[3] + 10) * 60000; }); var s = 15; try { s = Math.max(15, +JSON.parse(get("asd_live_every")) || 15); } catch (e) {} plan(any ? s * 1000 : 60000);
  }).catch(function (e) { busy = false; fails++;
    if (e.status === 401) { ask('Upstox needs connecting again to show live indices. <a href="live.html">Reconnect</a>'); plan(60000); return; }
    draw("Can’t reach Upstox, trying again." + (last ? " Prices from " + ist(last.at, { hour: "numeric", minute: "2-digit" }) + "." : "")); plan((e.status === 429 ? 120 : Math.min(120, 15 * Math.pow(2, fails - 1))) * 1000);
  }).finally(function () { clearTimeout(t); });
}
function again() { if (!last || Date.now() - last.at > 10000) plan(fails ? 5000 : 0); else plan(10000); }
document.addEventListener("visibilitychange", function () { if (!document.hidden && !off) again(); });
try { last = JSON.parse(get("asd_tape")) || null; if (!last || !last.q) last = null; } catch (e) { last = null; }
shut(); if (get("asd_upstox_token")) draw();
loop();
})();
