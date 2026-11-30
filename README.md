# Market Terminal

A Bloomberg-style market terminal on public data. Live at
**https://piyaster11.github.io/market-terminal/**

Inspired by [this build](https://x.com/carm1nee/status/2126861887430099262)
and [its prompt](https://x.com/carm1nee/status/2126863004679471608).
The original design is a Python Textual app; this repo ships that under `app/`
and a static GitHub Pages version under `docs/` so it can be hosted without a server.

**Not investment advice.** Numbers come from public feeds and may be delayed, incomplete, or wrong. Nothing here is a recommendation to buy or sell anything.

## What’s on the screen

- Command line and the red menu bar
- **MAJOR INDICES** and **KEY STOCKS** from Yahoo Finance
- **MACRO**: 10-year yield (FRED DGS10 when reachable, otherwise the official US Treasury daily curve, then CBOE `^TNX` labelled as such), gold, WTI, DXY, EURUSD, USDJPY, silver, plus BTC, ETH, SOL and XRP
- **MARKET IMPACT**: Natural Earth 110m countries coloured by each country’s index % change
- **MARKET MOVE | INTRADAY (BTC)**: 5-minute chart, with a Kronos 100-path forecast fan when a real forecast has been produced
- **NEWS** from public RSS, tagged to tickers
- Type `NVDA GP` and Enter for two years of daily candles with the 50- and 200-day averages. Esc returns to the fan.
- Type `AAPL HDS` (or the Holders menu / HDS tab, the ticker tabs and dropdown on that screen, or click a key-stock row) for a Bloomberg-style holders screen: current 5%+ beneficial owners and Form 4 insider positions, insider transactions, and an ownership summary. Coverage is every US-listed equity shown on the terminal. Indices, crypto, FX, commodities and non-US listings get a clear 'no SEC ownership data' note. Private companies are not invented.
- `BTC BTST` (or the BTST tab): 50/200 trend rule vs buy and hold, 0.1% fees, fill on the next bar. The last 30% of the sample is a holdout.

Crypto quotes refresh in the browser about every 5 seconds from a CORS-friendly public API (Binance, then Coinbase, Kraken or OKX). Everything else is read from `docs/data/*.json`.

If a feed fails, that cell or panel shows **unavailable**. The Kronos fan is never invented: if the model does not run, the chart is the live line only, with a reason.

## GitHub Actions

- `refresh.yml` — about every 30 minutes (`:08` and `:38`), plus manual dispatch. Writes `docs/data/*.json` and commits only when the files changed. If the holders cache is older than 20 hours, this job also refreshes it.
- `holders.yml` — daily at 11:15 UTC, plus manual dispatch. Writes `docs/data/holders/<TICKER>.json` from SEC EDGAR for the 12 key stocks (Form 4, SC 13D/13G, companyfacts shares outstanding). This is not a full 13F cap table.
- `kronos.yml` — every 3 hours (`:13`), plus manual dispatch. Runs `NeoQuasar/Kronos-small` on CPU (100 paths, 44 five-minute steps, T=1.0, top_p=0.9). If this job fails on the free runner, the site keeps showing “fan unavailable” rather than a fake path.

No API keys are stored in this repository. EDGAR calls use User-Agent `piyaster11 market-terminal piyaster11@users.noreply.github.com` and stay at or below 10 requests/second.

## Run the Textual app locally

See [app/README.md](app/README.md). On Windows, after the one-time setup:

```
run_terminal.bat
```

That starts `textual serve` (usually http://localhost:8000).

To refresh the cached JSON on your machine:

```
python scripts/check_feeds.py
```

## Layout of the repo

```
app/                 Textual app (app.py, app.tcss)
docs/                GitHub Pages site
docs/data/           Cached quotes, news, history, map, forecast
docs/data/holders/   Cached EDGAR holders / Form 4 for key stocks
scripts/refresh_data.py
scripts/refresh_holders.py
scripts/run_kronos.py
scripts/check_feeds.py
.github/workflows/   30-minute refresh, daily holders, 3-hour Kronos job
```
