# Market Terminal (Textual)

A Bloomberg-style market terminal that runs in the terminal or in a browser via `textual serve`.

This is the Python companion to the static GitHub Pages site. It reads the same public feeds (Yahoo Finance, Binance / Coinbase / Kraken / OKX, FRED or US Treasury for the 10-year yield, public RSS). No API keys are required.

**Not investment advice.**

## Run on Windows

From the repository root (after the one-time setup below):

```
run_terminal.bat
```

Or by hand:

```
cd E:\market-terminal
.venv\Scripts\activate
cd app
textual serve "python app.py"
```

Then open the URL it prints, usually http://localhost:8000

`python app.py` also works inside a real terminal (Windows Terminal, PowerShell).

## One-time setup

Needs Python 3.12+ and git.

```
git clone https://github.com/piyaster11/market-terminal E:\market-terminal
cd E:\market-terminal
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r app\requirements.txt
```

Optional Kronos forecast fan (CPU, or CUDA if `nvidia-smi` works):

```
git clone --depth 1 https://github.com/shiyu-coder/Kronos.git
pip install -r Kronos\requirements.txt
pip install torch --index-url https://download.pytorch.org/whl/cpu
python scripts\run_kronos.py
```

On an NVIDIA GPU, install the CUDA build of torch instead of the CPU index.

## Command line

- `NVDA GP` then Enter — 2-year daily candles with the 50- and 200-day averages
- `Esc` — return to the BTC 5-minute chart / Kronos fan
- `BTC BTST` — 50/200 trend rule vs buy and hold (0.1% fees, fill on the next bar)

## Feeds

A table of every feed (panel, symbol, last value, timestamp) is printed by:

```
python scripts\check_feeds.py
```
