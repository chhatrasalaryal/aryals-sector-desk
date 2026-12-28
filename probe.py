import os, time, http.cookiejar, urllib.request as u, urllib.error
os.makedirs("out", exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
op = u.build_opener(u.HTTPCookieProcessor(http.cookiejar.CookieJar()))
log = []
def g(name, url, ref=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"}
    if ref: h["Referer"] = ref
    try:
        r = op.open(u.Request(url, headers=h), timeout=25); b = r.read(); c = r.status
    except urllib.error.HTTPError as e: b = e.read(); c = e.code
    except Exception as e: b = repr(e).encode(); c = 0
    log.append(f"{name:14} {c} {len(b):>8} {url}")
    open("out/" + name, "wb").write(b[:700000]); time.sleep(1.5)
A = "https://nsearchives.nseindia.com/"; N = "https://www.nseindia.com"
g("bhav_full", A + "products/content/sec_bhavdata_full_24122026.csv")
g("part_oi", A + "content/nsccl/fao_participant_oi_24122026.csv")
g("bulk", A + "content/equities/bulk.csv")
g("block", A + "content/equities/block.csv")
g("surv", A + "content/cm/REG1_IND241226.csv")
g("surv2", A + "content/cm/REG_IND241226.csv")
g("nse_home", N + "/market-data/all-upcoming-issues-ipo")
R = N + "/market-data/all-upcoming-issues-ipo"
g("nse_ipo_cur", N + "/api/ipo-current-issue", R)
g("nse_ipo_up", N + "/api/all-upcoming-issues?category=ipo", R)
g("nse_ipo_past", N + "/api/public-past-issues", R)
g("nse_fiidii", N + "/api/fiidiiTradeReact", N + "/reports/fii-dii")
g("nse_events", N + "/api/event-calendar", N + "/companies-listing/corporate-filings-event-calendar")
g("nse_robots", N + "/robots.txt")
g("bse_ipo", "https://www.bseindia.com/publicissue.html")
g("zerodha", "https://zerodha.com/ipo/")
g("zer_robots", "https://zerodha.com/robots.txt")
open("out/log.txt", "w").write("\n".join(log))
