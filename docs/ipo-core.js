/* Aryals Sector Desk: IPO dates, notices and your own "applied / skip" marks.
   Shared by all pages. Every status is worked out from the dates in ipos.json and the current time in India,
   so IPOs move from upcoming to open to listed without a data update. Your marks stay in this browser. */
(function () {
  "use strict";
  var KEY = "asd_ipo", OPEN = 600, SHUT = 960; // 10:00 and 16:00 IST
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function marks() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function setMark(id, v) { var m = marks(); if (v) m[id] = v; else delete m[id]; try { localStorage.setItem(KEY, JSON.stringify(m)); } catch (e) {} }

  function now() { var t = new Date(Date.now() + 330 * 60000); return { d: t.toISOString().slice(0, 10), m: t.getUTCHours() * 60 + t.getUTCMinutes() }; }
  function days(a, b) { return Math.round((Date.parse(b) - Date.parse(a)) / 864e5); }
  function day(s) { return new Date(s + "T00:00:00Z").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }); }
  function when(s, t) { var n = days(t.d, s); return n === 0 ? "today" : n === 1 ? "tomorrow" : day(s); }

  function phase(i, t) {
    if (t.d < i.open || (t.d === i.open && t.m < OPEN)) return "soon";
    if (t.d < i.close || (t.d === i.close && t.m < SHUT)) return "open";
    if (t.d < i.list || (t.d === i.list && t.m < OPEN)) return "wait";
    return "listed";
  }
  function lots(i) { return i.type === "S" ? 2 : 1; }                       // SME: individuals must bid for 2 lots
  function minMoney(i) { return i.lot ? lots(i) * i.lot * i.hi : null; }    // at the top of the price band
  function rs(n) { return "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 0 }); }

  /* What needs doing, most urgent first. kind: last | open | soon | mandate | allot | lists */
  function notices(ipos, t) {
    var m = marks(), out = [];
    ipos.forEach(function (i) {
      if (i.type === "I") return;
      var p = phase(i, t), k = m[i.id], cost = minMoney(i);
      var money = cost ? " Minimum " + rs(cost) + " (" + lots(i) + (lots(i) > 1 ? " lots)." : " lot).") : "";
      function add(rank, kind, title, text) { out.push({ rank: rank, kind: kind, ipo: i, title: title, text: text, mark: k || "" }); }
      if (k === "skip") return;
      if (p === "open" && !k) {
        if (i.close === t.d) add(0, "last", "Last day to apply", "Bidding shuts at 4 PM today." + money);
        else add(2, "open", "Open: apply by " + when(i.close, t), "Bidding shuts at 4 PM on " + day(i.close) + "." + money);
      } else if (p === "open" && k === "applied") {
        add(4, "mandate", "Applied: check the UPI request", "Approve it in your UPI app before 5 PM on " + day(i.close) + ", or the application is dropped.");
      } else if (p === "soon" && !k && days(t.d, i.open) <= 10) {
        add(5, "soon", "Opens " + when(i.open, t), "Open until " + day(i.close) + "." + money);
      } else if (p === "wait" && k === "applied") {
        if (i.allot && t.d < i.allot) add(6, "allot", "Allotment " + when(i.allot, t), "Shares are due to list on " + day(i.list) + ".");
        else add(1, "allot", "Check your allotment", "Did you get shares? They are due to list " + when(i.list, t) + ".");
      } else if (p === "wait" && k === "got") {
        add(i.list === t.d ? 1 : 6, "lists", "Lists " + when(i.list, t), "You got shares. Decide your sell or hold price before 10 AM on listing day.");
      } else if (p === "listed" && i.list === t.d && (k === "got" || k === "applied")) {
        add(1, "lists", "Listed today", "Trading has started. Act on the plan you made.");
      }
    });
    return out.sort(function (a, b) { return a.rank - b.rank || (a.ipo.type > b.ipo.type ? 1 : a.ipo.type < b.ipo.type ? -1 : 0) || (a.ipo.close > b.ipo.close ? 1 : a.ipo.close < b.ipo.close ? -1 : 0) || a.ipo.name.localeCompare(b.ipo.name); });
  }
  function needsAction(n) { return n.kind === "last" || n.kind === "open" || (n.kind === "allot" && n.rank === 1); }

  var load = function () { return window.ASD_load ? window.ASD_load("ipos.json") : fetch("ipos.json").then(function (r) { return r.json(); }); };

  /* Count on the "IPOs" tab, and a one-line notice on the other pages. */
  function badge(list) {
    var a = document.querySelector('.topnav a[href="ipo.html"]'), n = list.filter(needsAction).length;
    if (a) a.innerHTML = "IPOs" + (n ? ' <span class="navn">' + n + '<span class="vh"> need a decision</span></span>' : "");
  }
  function strip(list) {
    var el = document.getElementById("ipoStrip"); if (!el) return;
    var a = list.filter(needsAction); if (!a.length) { el.innerHTML = ""; return; }
    var last = a.filter(function (n) { return n.kind === "last"; }), al = a.filter(function (n) { return n.kind === "allot"; }), use = last.length ? last : al.length ? al : a;
    var head = last.length ? "Last day to apply" : al.length ? "Check your allotment" : use.length + (use.length === 1 ? " IPO open" : " IPOs open");
    el.innerHTML = '<a class="ipostrip' + (last.length ? " hot" : "") + '" href="ipo.html"><b>' + head + "</b><span>" +
      use.slice(0, 4).map(function (n) { return esc(n.ipo.name); }).join(", ") + (use.length > 4 ? " +" + (use.length - 4) + " more" : "") + "</span><u>See IPO notices</u></a>";
  }

  window.ASD_IPO = { esc: esc, now: now, days: days, day: day, when: when, phase: phase, lots: lots, minMoney: minMoney, rs: rs, marks: marks, setMark: setMark, notices: notices, load: load, badge: badge };
  if (document.getElementById("ipoStrip")) load().then(function (d) { var l = notices(d.ipos, now()); badge(l); strip(l); }).catch(function () {});
})();
