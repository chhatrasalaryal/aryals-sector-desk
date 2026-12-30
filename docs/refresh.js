/* Aryals Sector Desk: "Refresh data" button.
   Runs two GitHub workflows one after the other and follows them live, then loads the fresh data:
   1. "Flows and IPOs" (delivery, FII/DII, deals, red flags, IPOs): every page, any time
   2. "Daily update" (prices, setups, sectors): not on the Money & risk and IPO pages, and not while NSE is open
   Your GitHub token is kept only in this browser (localStorage); it is never in the site's code. */
(function () {
  "use strict";
  var OWNER = "chhatrasalaryal", REPO = "aryals-sector-desk";
  var FLOWS = { wf: "flows.yml", name: "money, risk and IPO data" }, PRICES = { wf: "daily.yml", name: "prices and setups", inputs: { force: "true" } };
  var QUICK = /\/(money|ipo)\.html$/.test(location.pathname), queue = [], total = 0, WF = "", warn = "";
  var API = "https://api.github.com/repos/" + OWNER + "/" + REPO;
  var KEY = "asd_gh_token";

  function tok() { try { return localStorage.getItem(KEY) || ""; } catch (e) { return ""; } }
  function setTok(v) { try { if (v) localStorage.setItem(KEY, v); else localStorage.removeItem(KEY); } catch (e) {} }
  function gh(path, opt) {
    opt = opt || {};
    var h = { "Accept": opt.accept || "application/vnd.github+json", "Authorization": "Bearer " + tok(),
              "X-GitHub-Api-Version": "2022-11-28" };
    if (opt.body) h["Content-Type"] = "application/json";
    return fetch(path.indexOf("http") === 0 ? path : API + path,
                 { method: opt.method || "GET", headers: h, body: opt.body ? JSON.stringify(opt.body) : undefined, cache: "no-store" })
      .then(function (r) {
        if (r.status === 204) return null;
        if (!r.ok) return r.text().then(function (t) { var e = new Error(r.status + " " + t.slice(0, 200)); e.status = r.status; throw e; });
        return (opt.accept || "").indexOf("raw") >= 0 ? r.text() : r.json();
      });
  }

  /* Data loader used by both pages: with a token, read straight from the repo (always fresh);
     otherwise from the website, skipping the browser cache. */
  window.ASD_load = function (file) {
    var site = function () { return fetch(file + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }); };
    if (!tok()) return site();
    return gh("/contents/docs/" + file + "?ref=main", { accept: "application/vnd.github.raw+json" })
      .then(function (t) { return JSON.parse(t); })
      .catch(site);
  };

  // ------------------------------------------------------------------ UI
  var css = document.createElement("style");
  css.textContent =
    ".rf-panel{position:fixed;right:16px;bottom:16px;z-index:20;width:min(380px,calc(100vw - 32px));background:var(--card);color:var(--ink);" +
    "border:1px solid var(--edge);border-radius:14px;box-shadow:var(--sh);padding:14px 16px;font-size:14px;display:none}" +
    ".rf-panel h3{margin:0 0 6px;font:800 17px var(--disp);display:flex;justify-content:space-between;align-items:center}" +
    ".rf-panel .x{border:0;background:none;font-size:18px;cursor:pointer;color:var(--ink2)}" +
    ".rf-panel ol{margin:6px 0 8px;padding-left:20px}.rf-panel li{margin:3px 0}" +
    ".rf-panel input{width:100%;margin:6px 0}.rf-row{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}" +
    ".rf-steps div{padding:3px 0;display:flex;gap:8px}.rf-steps .d{color:var(--good)}.rf-steps .a{font-weight:700}.rf-steps .w{color:var(--ink2)}" +
    ".rf-err{background:var(--pk);border:1px solid var(--edge);border-radius:8px;padding:6px 8px;margin-top:8px}" +
    ".rf-ok{background:var(--g);border:1px solid var(--edge);border-radius:8px;padding:6px 8px;margin-top:8px}" +
    "@keyframes rfspin{to{transform:rotate(360deg)}}.rf-spin{display:inline-block;animation:rfspin 1s linear infinite}";
  document.head.appendChild(css);

  var panel = document.createElement("div");
  panel.className = "rf-panel";
  panel.setAttribute("role", "status");
  panel.setAttribute("aria-live", "polite");
  document.body.appendChild(panel);

  var btn = document.createElement("button");
  btn.className = "btn";
  btn.id = "refreshBtn";
  btn.innerHTML = "⟳ Refresh data";
  var theme = document.getElementById("theme");
  if (theme) theme.parentNode.insertBefore(btn, theme);

  function show(html) { panel.innerHTML = html; panel.style.display = "block"; var x = panel.querySelector(".x"); if (x) x.onclick = hide; }
  function hide() { panel.style.display = "none"; }
  function head(t, busy) { return "<h3><span>" + (busy ? '<span class="rf-spin">⟳</span> ' : "") + t + '</span><button class="x" aria-label="Close">×</button></h3>'; }

  function setupForm(msg) {
    show(head("Connect the Refresh button") + (msg ? '<div class="rf-err">' + msg + "</div>" : "") +
      "<p style=\"margin:6px 0\">One-time setup. Make a GitHub token that can only run this site's update:</p><ol>" +
      '<li>Open <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">GitHub → new fine-grained token</a>.</li>' +
      "<li>Name: <b>Sector Desk refresh</b>. Expiration: up to 1 year.</li>" +
      "<li>Repository access: <b>Only select repositories → aryals-sector-desk</b>.</li>" +
      "<li>Permissions → Repository: <b>Actions: Read and write</b>, <b>Contents: Read-only</b>.</li>" +
      "<li>Generate, copy it and paste it below.</li></ol>" +
      '<input type="password" id="rfTok" placeholder="github_pat_…" autocomplete="off" aria-label="GitHub token">' +
      '<div class="note">Saved only in this browser. Anyone else using this browser could use it, so only do this on your own device.</div>' +
      '<div class="rf-row"><button class="btn" id="rfSave">Save and refresh</button></div>');
    panel.querySelector("#rfSave").onclick = function () {
      var v = panel.querySelector("#rfTok").value.trim();
      if (!v) return;
      setTok(v);
      start();
    };
  }

  function istNow() { return new Date(Date.now() + (330 + new Date().getTimezoneOffset()) * 60000); }
  function marketOpen() { var d = istNow(), m = d.getHours() * 60 + d.getMinutes(), w = d.getDay(); return w >= 1 && w <= 5 && m >= 540 && m < 960; }

  var busy = false, current = null;
  function part() { return total > 1 ? "Part " + (total - queue.length) + " of " + total + ". " : ""; }
  function start() {
    if (busy) { panel.style.display = "block"; return; }
    if (!tok()) { setupForm(); return; }
    busy = true;
    btn.disabled = true;
    queue = QUICK || marketOpen() ? [FLOWS] : [FLOWS, PRICES];
    total = queue.length;
    warn = !QUICK && marketOpen() ? "Prices, setups and sectors were not refreshed: they are only complete after 4:00 PM IST." : "";
    next();
  }

  function next() {
    var job = queue.shift();
    WF = job.wf;
    current = job;
    var t0 = new Date(Date.now() - 5000).toISOString();
    show(head("Starting: " + job.name, true) + "<p>" + part() + "Asking GitHub to run it…</p>");
    // reuse a run that is already going, otherwise start one
    gh("/actions/workflows/" + WF + "/runs?per_page=5").then(function (r) {
      var live = (r.workflow_runs || []).filter(function (x) { return x.status !== "completed"; })[0];
      if (live) return live.id;
      return gh("/actions/workflows/" + WF + "/dispatches", { method: "POST", body: job.inputs ? { ref: "main", inputs: job.inputs } : { ref: "main" } })
        .then(function () { return findRun(t0, 0); });
    }).then(follow).catch(fail);
  }

  function findRun(since, n) {
    return new Promise(function (res) { setTimeout(res, 4000); }).then(function () {
      return gh("/actions/workflows/" + WF + "/runs?event=workflow_dispatch&per_page=5");
    }).then(function (r) {
      var run = (r.workflow_runs || []).filter(function (x) { return x.created_at >= since; })[0];
      if (run) return run.id;
      if (n > 10) throw new Error("GitHub accepted the request but the run did not appear. Try again in a minute.");
      return findRun(since, n + 1);
    });
  }

  var started;
  function follow(id) {
    started = Date.now();
    var tick = function () {
      Promise.all([gh("/actions/runs/" + id), gh("/actions/runs/" + id + "/jobs")]).then(function (a) {
        var run = a[0], job = (a[1].jobs || [])[0];
        if (run.status === "completed") return finish(run, job);
        var steps = job && job.steps ? job.steps.filter(function (s) { return !/^(Set up|Post|Complete)/.test(s.name); }) : [];
        var secs = Math.round((Date.now() - started) / 1000);
        show(head(run.status === "queued" ? "Waiting for GitHub" : "Updating " + current.name, true) + (total > 1 ? "<div class=\"note\">" + part() + "</div>" : "") +
          '<div class="rf-steps">' + (steps.length ? steps.map(function (s) {
            var cls = s.status === "completed" ? "d" : s.status === "in_progress" ? "a" : "w";
            var ic = s.status === "completed" ? (s.conclusion === "skipped" ? "–" : "✓") : s.status === "in_progress" ? "●" : "○";
            return '<div class="' + cls + '"><span>' + ic + "</span><span>" + label(s.name) + "</span></div>";
          }).join("") : "<div class=\"w\">Queued…</div>") + "</div>" +
          '<div class="note">' + Math.floor(secs / 60) + "m " + (secs % 60) + "s · usually " + (WF === "daily.yml" ? "3–6 minutes" : "about 1 minute") + ". You can keep reading; this box updates itself.</div>");
        setTimeout(tick, 8000);
      }).catch(fail);
    };
    tick();
  }

  function label(n) {
    return ({ "Up to date already?": "Checking what's needed", "Run actions/checkout@v4": "Getting the code",
              "Run actions/setup-python@v5": "Preparing Python", "Run pip install -r requirements.txt": "Installing tools",
              "Build data": "Downloading prices and building", "Publish charts": "Saving the charts", "Run pip install -q requests": "Installing tools", "Download and build": "Downloading from NSE and building", "Commit": "Saving the new data" })[n] || n;
  }

  function finish(run, job) {
    if (run.conclusion !== "success" && queue.length) {     // one part failing should not stop the other
      warn = "The " + current.name + " did not update. That part still shows its last good copy.";
      next();
      return;
    }
    if (run.conclusion === "success") {
      if (queue.length) { next(); return; }
      if (warn) {
        busy = false; btn.disabled = false;
        show(head("Update finished") + '<div class="rf-err">' + esc(warn) + '</div><div class="rf-row"><button class="btn" id="rfLoad">Show the new data</button></div>');
        panel.querySelector("#rfLoad").onclick = function () { location.reload(); };
        return;
      }
      show(head("Loading the fresh data", true) + "<p>Update finished. Loading it now…</p>");
      setTimeout(function () { location.reload(); }, 1500);
      return;
    }
    // explain the failure using the run's own error message
    var why = Promise.resolve("");
    if (job) why = gh("/check-runs/" + job.id + "/annotations").then(function (a) {
      return (a || []).filter(function (x) { return x.annotation_level === "failure"; }).map(function (x) { return x.message; }).join(" ");
    }).catch(function () { return ""; });
    why.then(function (msg) {
      busy = false; btn.disabled = false;
      show(head("Update didn't finish") + '<div class="rf-err">' + esc(msg || ("GitHub says: " + run.conclusion)) + "</div>" +
        "<p>Your site still shows the last good data.</p>" +
        '<div class="rf-row"><button class="btn" id="rfAgain">Try again</button>' +
        '<a class="btn" style="background:var(--card)" href="' + run.html_url + '" target="_blank" rel="noopener">Open on GitHub</a></div>');
      panel.querySelector("#rfAgain").onclick = start;
    });
  }

  function fail(e) {
    busy = false; btn.disabled = false;
    if (e && (e.status === 401 || e.status === 403 || e.status === 404)) {
      setupForm(e.status === 401 ? "GitHub didn't accept the saved token (it may have expired). Please paste a new one." :
        "The saved token can't run this repo's update. Check it has Actions: Read and write for aryals-sector-desk.");
      return;
    }
    show(head("Couldn't reach GitHub") + '<div class="rf-err">' + esc(e && e.message || e) + "</div>" + footer());
  }

  function footer() { return '<div class="rf-row"><button class="btn" style="background:var(--card)" id="rfForget">Forget my token</button></div>'; }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

  panel.addEventListener("click", function (e) {
    if (e.target && e.target.id === "rfForget") { setTok(""); show(head("Token removed") + "<p>The Refresh button will ask for a token next time.</p>"); }
  });
  btn.onclick = start;
})();
