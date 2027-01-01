# Aryals Sector Desk

An end-of-day NSE dashboard: sector ranking, market breadth, sector rotation (RRG),
fresh highs vs lows, and daily + weekly swing setups scanned with my playbook rules.

**Live site:** https://chhatrasalaryal.github.io/aryals-sector-desk/

## What it shows
| Section | How it's worked out |
|---|---|
| Morning brief | Stance, how much to keep invested, what changed, top 5 ideas (max 2 per sector, no grade C, no losing setups). Rules in `scripts/brief.py`; one line per session is kept in `data/history.json` |
| Setup scorecard | Replays every setup over the past year with one fixed plan (`scripts/scorecard.py`). "Works" = made money and clearly beat the average stock on the same days |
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

## Momentum page (`swing.html`)
| Section | Rule |
|---|---|
| Market momentum | Score = % of the last 10 sessions' big moves (4%+ on rising volume) that were up. 65+ full size · 55–65 three-quarter · 45–55 half · 35–45 quarter · below 35 cash. "If flat" drops the oldest day and adds a day with no big moves |
| Should you trade? | 5 trend checks (Nifty 50, Midcap 150, Smallcap 250 vs 20-day avg, Midcap trend, % above 50-day) + 5 breadth checks (score 45+, 1M highs > lows, breakouts holding 50%+, big up > big down this week, leaders growing). 8+ Go · 5–7 Play small · else Sit out |
| Money flow | Large/Mid/Small/Micro = Nifty 100 / Midcap 150 / Smallcap 250 / Microcap 250 (liquid stocks). 4 tests (1W, 1M, % above 20-day, change in traded-value share) scored 3-2-1-0 |
| Momentum leader | RS 80+, price > rising 20 EMA > 50 EMA, up 10%+ in 1M or 25%+ in 3M, within 15% of 52-week high |
| Groups | Hot = 3+ leaders (or 2 that are a quarter of the group) · Early = 1–2 · Quiet = none. Top 5 ranked by leaders, share of leaders and 2-week participation |
| Setup tags | tight = 3-day range ≤ ~1.3× ADR and within 3% of the 10 EMA · pullback = dipped to the 10/20 EMA and held · extended = 15%+ above the 20 EMA |
| Sector plan | Ready = top-5 group with a leader that is tight or pulling back · Watch = top-5 group with no buyable leader, or a group climbing 2+ places · Avoid = dropped out of the top 5 or lost 2+ leaders in a week |
| Recent IPOs | True IPOs only (from `docs/ipos.json`, or listed on NSE after it was last checked) from the last ~130 sessions. Strong = above listing-day close and within 15% of its high · Basing = within 10% of listing and 25% of high · Weak = the rest |

## Stock check (`stock.html`) and Sector check (`sector.html`)
Brought over from the Money-Movement (Streamlit) app. Open any stock with the small "check" link beside its symbol, and any sector by clicking its name.

| Section | How it works |
|---|---|
| For and against | Written in the page from RS, averages, heavy-volume days, sector rank, surveillance flags and results dates |
| Chart | A year of daily candles from the `stock-data` branch, which each update replaces with one new commit so the repo stays small |
| Who's in control | 0-100 guess from price and volume, formula in `scripts/checkup.py`. 65+ being bought, 35 or less being sold |
| The company | P/E, ROE, growth, debt from Yahoo, kept in `docs/fund.json`. Each update refreshes the 150 oldest; run the workflow with a bigger number to refresh all |
| Sectors watchlist | Every sector's 1-day, 1-week, 1-month and 3-month move from `docs/data.json`. Click a heading to sort, again to reverse. The choice is remembered in the browser. In a browser with an Upstox token (see Live page) the list, the sector's tiles and its stocks' prices are live, through `docs/live-feed.js` |
| Sector rank history | The sector score worked out again for each of the last 60 sessions |

The main page also has Rank history, Today's movers, India VIX and warnings on setups; Money & risk has "Who's in control".

## Blank closes
Late in the evening Yahoo often has the newest close for only a few stocks. `scripts/nse_fill.py` fills those blanks from NSE's own end-of-day files before the site is built.

## Live index strip (top of every page)
`docs/tape.js` shows Indian indices, USD/INR, crude oil, gold and world indices from Upstox, every 15 seconds, in a browser that has the Live page's token. A green dot means the market traded in the last few minutes; otherwise the time or date of the last trade is shown. Click one for its TradingView chart. "Hide" puts the strip away on every page (remembered in the browser, nothing is fetched meanwhile). USD/INR, crude and gold are the most traded futures contract; Upstox's US prices sit a few points off and its GIFT Nifty change uses an old close, so `scripts/world.py` ("World closes" workflow) saves the official closes in `docs/world.json` and the strip corrects itself with them. `scripts/tape_keys.py` (in the "Flows and IPOs" workflow) keeps the contract codes in `docs/tape.json`. Upstox's own `GLOBAL_INDICATOR` codes (USD/INR spot, Brent, WTI) are listed but its API refuses them.

## Live page (`live.html`)
Today's prices during market hours, from Upstox, for the person whose Upstox account it is. Sector check uses the same token for its sector list; the other pages stay end of day.

| Part | How it works |
|---|---|
| Prices | The browser asks `api.upstox.com` directly, every 15-60 seconds, up to 500 stocks per request. It needs a free, read-only Upstox **Analytics Token**, kept only in that browser (`localStorage`). **Never put a token or Upstox prices in this repo**: Upstox allows its data for private use only |
| Reference numbers | `scripts/live_base.py` writes `_live.json` to the `stock-data` branch with each daily update (sums of past closes, highs, sector index levels), from Yahoo. Upstox's stock codes are cached in `data/upstox_keys.json` |
| Sums | `docs/live-core.js`: breadth, new highs and lows, sector score (same recipe as `build.py`; RS stays at the last close), setups against their buy level and stop |
| Splits and bonuses | If Upstox's previous close differs from ours by over 2%, that stock's old prices are scaled to match |
| Volume pace | Volume so far / (20-day average x a rough share of the day done) |

Check the sums against a real session: `git clone -b stock-data --depth 1 <this repo> /tmp/sd && python tests/live_check.py /tmp/sd`

## IPO page (`ipo.html`)
| Section | How it works |
|---|---|
| Notices | Open IPOs, last-day warnings, UPI approval, allotment and listing reminders. "I've applied" / "Not for me" marks are saved in your browser. A one-line notice and a count also show on the other pages |
| Dates | Open, last day, allotment and listing on one grid |
| Compare | Minimum money = top of the price band x lot size (1 lot mainboard, 2 lots SME) |
| Is it a good time? | How many of the last 20 mainboard IPOs with a price are above their IPO price |
| Already listed | Last close (from `swing.json`) against the IPO price |

IPO dates live in `docs/ipos.json`, one line per IPO (`type`: M mainboard, S SME, I InvIT; `lo`/`hi` price band; `size` in Rs crore;
`est` = listing date is an estimate). `scripts/ipos.py` updates it from NSE's IPO lists and Zerodha's public IPO page. Details you type in
(lot, sector, size) are kept. **IPOs only on BSE SME are not picked up**: add those by hand. Shared logic: `docs/ipo-core.js`.

## Money & risk page (`money.html`)
| Section | How it works |
|---|---|
| Big money | FII/DII net cash buying, and the share of FII index futures that is long |
| Delivery | Up (or down) 1.5%+ with delivered value 2x its 20-session average, 35%+ delivery and Rs 5 Cr+ delivered |
| Deals | Net bulk and block deals of Rs 1 Cr+. Same-day round trips and transfers inside one fund house are dropped; individuals are not named |
| Results | Board-meeting dates filed with NSE |
| Red flags | ASM, GSM, ESM, insolvency, default and high pledge from NSE's surveillance file |

Flagged stocks and those with results within a few days are kept out of the Morning brief.
`scripts/flows.py` writes `docs/flows.json`; it runs from `.github/workflows/flows.yml` at 08:03 daily, at 13:03 and every 30 minutes from 18:43 to 23:13 IST on weekdays,
after each price update, and from the Refresh button.

## How it updates
`.github/workflows/daily.yml` runs at 17:11 IST every weekday: it downloads the NSE stock list,
NSE industry lists and Yahoo end-of-day prices, runs `scripts/build.py`, and commits `docs/data.json`.
GitHub Pages serves `docs/`. Run it any time from **Actions → Daily update → Run workflow**.

Sector names come from Yahoo's industry where known (cached in `data/industry_cache.json`, filled ~500 stocks
per run), otherwise the NSE industry. Tiny industries are merged into bigger groups in `scripts/groups.py`. Fix any stock's sector in `data/sector_overrides.json`, e.g.
`{"RELIANCE": "Oil & Gas Refining"}`.

## Run locally
```
pip install -r requirements.txt
python scripts/build.py            # real data
python scripts/build.py --sample   # made-up data for testing the page
cd docs && python -m http.server    # open http://localhost:8000
```

For my own analysis only. Rules, not recommendations.
