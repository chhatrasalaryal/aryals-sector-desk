# Aryals Sector Desk

An end-of-day NSE dashboard: sector ranking, market breadth, sector rotation (RRG),
fresh highs vs lows, and daily + weekly swing setups scanned with my playbook rules.

**Live site:** https://chhatrasalaryal.github.io/aryals-sector-desk/

## What it shows
| Section | How it's worked out |
|---|---|
| Market status | Healthy if Midcap 150 is above its 20-day average **and** ≥50% of stocks are above theirs; otherwise "half size" |
| The read | % of tradable stocks above the 20/50/200-day averages, 1M highs vs lows |
| How the read has changed | % above the 50-day average, last 3/6/12 months |
| The last sessions | Stocks up / down 4%+ on rising volume, last 20 days |
| Top 7 sectors / All sectors | Score 0–100 = 30% 3M return + 25% 1M + 10% 1W (equal-weight sector index) + 20% share above 50-day avg + 15% median RS |
| Strongest stocks | Top 3 by RS rating (IBD style: 40% last quarter, 20% each of the 3 before) |
| Sector rotation (RRG) | Each sector vs an equal-weight index of all tradable stocks; RS-ratio vs 50-day mean, momentum = 5-day change |
| Fresh highs / lows | Stocks at a new 1M / 6M / 52W high or low today |
| Daily setups | Daily Flag, VCP, Flag / High Tight Flag, Strong Start |
| Weekly setups | Cup & Handle, 3 Weeks Tight |
| Position size | Capital, risk %, max % per stock, half-size switch (saved in your browser) |

"Tradable" = median 20-day traded value ≥ ₹1 Cr and price ≥ ₹10.
Setup rules live in `scripts/setups.py`; targets follow the T1–T4 ladder (Daily Flag: 3R / 5R).

## How it updates
`.github/workflows/daily.yml` runs at 17:11 IST every weekday: it downloads the NSE stock list,
NSE industry lists and Yahoo end-of-day prices, runs `scripts/build.py`, and commits `docs/data.json`.
GitHub Pages serves `docs/`. Run it any time from **Actions → Daily update → Run workflow**.

Sector names come from Yahoo's industry where known (cached in `data/industry_cache.json`, filled ~500 stocks
per run), otherwise the NSE industry. Fix any stock's sector in `data/sector_overrides.json`, e.g.
`{"RELIANCE": "Oil & Gas Refining"}`.

## Run locally
```
pip install -r requirements.txt
python scripts/build.py            # real data
python scripts/build.py --sample   # made-up data for testing the page
cd docs && python -m http.server    # open http://localhost:8000
```

For my own analysis only. Rules, not recommendations.
