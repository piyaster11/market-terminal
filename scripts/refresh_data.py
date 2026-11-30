#!/usr/bin/env python3
"""Fetch real market data into docs/data/*.json. No API keys. Never writes mock numbers."""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

try:
    import pandas as pd
except ImportError:
    pd = None

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
HIST = DATA / "history"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

INDICES = [
    ("SPX", "^GSPC", "S&P 500", "US"),
    ("CCMP", "^IXIC", "Nasdaq Composite", "US"),
    ("NDX", "^NDX", "Nasdaq 100", "US"),
    ("INDU", "^DJI", "Dow Jones Industrial Avg", "US"),
    ("RTY", "^RUT", "Russell 2000", "US"),
    ("VIX", "^VIX", "CBOE Volatility Index", "US"),
    ("DAX", "^GDAXI", "DAX", "DE"),
    ("UKX", "^FTSE", "FTSE 100", "GB"),
    ("N225", "^N225", "Nikkei 225", "JP"),
    ("HSI", "^HSI", "Hang Seng", "HK"),
    ("KOSPI", "^KS11", "KOSPI Composite", "KR"),
]

STOCKS = [
    ("NVDA", "NVDA", "NVIDIA Corp", "US"),
    ("TSLA", "TSLA", "Tesla Inc", "US"),
    ("PLTR", "PLTR", "Palantir Tech Inc", "US"),
    ("AMD", "AMD", "Adv Micro Devices", "US"),
    ("AAPL", "AAPL", "Apple Inc", "US"),
    ("MSFT", "MSFT", "Microsoft Corp", "US"),
    ("META", "META", "Meta Platforms", "US"),
    ("GOOGL", "GOOGL", "Alphabet Inc", "US"),
    ("AMZN", "AMZN", "Amazon.com Inc", "US"),
    ("AVGO", "AVGO", "Broadcom Inc", "US"),
    ("MSTR", "MSTR", "Strategy Inc", "US"),
    ("COIN", "COIN", "Coinbase Global Inc", "US"),
]

# Extra equity indices used only to colour the map
MAP_INDICES = [
    ("SPX", "^GSPC", "USA"),
    ("SPTSX", "^GSPTSE", "CAN"),
    ("IBOV", "^BVSP", "BRA"),
    ("UKX", "^FTSE", "GBR"),
    ("SX5E", "^STOXX50E", "EUR"),
    ("N225", "^N225", "JPN"),
    ("SHCOMP", "000001.SS", "CHN"),
    ("NIFTY", "^NSEI", "IND"),
    ("AS51", "^AXJO", "AUS"),
    ("DAX", "^GDAXI", "DEU"),
    ("HSI", "^HSI", "HKG"),
    ("KOSPI", "^KS11", "KOR"),
]

EUROZONE = {
    "AUT", "BEL", "CYP", "EST", "FIN", "FRA", "GRC", "IRL", "ITA",
    "LVA", "LTU", "LUX", "MLT", "NLD", "PRT", "SVK", "SVN", "ESP",
}

# FX: (id, yahoo, name, iso_countries, invert_vs_usd)
FX = [
    ("DXY", "DX-Y.NYB", "US Dollar Index", ["USA"], False),
    ("EURUSD", "EURUSD=X", "EUR / USD", list(EUROZONE), False),
    ("GBPUSD", "GBPUSD=X", "GBP / USD", ["GBR"], False),
    ("AUDUSD", "AUDUSD=X", "AUD / USD", ["AUS"], False),
    ("NZDUSD", "NZDUSD=X", "NZD / USD", ["NZL"], False),
    ("USDCAD", "CAD=X", "USD / CAD", ["CAN"], True),
    ("USDJPY", "JPY=X", "USD / JPY", ["JPN"], True),
    ("USDCNY", "CNY=X", "USD / CNY", ["CHN"], True),
    ("USDINR", "INR=X", "USD / INR", ["IND"], True),
    ("USDBRL", "BRL=X", "USD / BRL", ["BRA"], True),
    ("USDKRW", "KRW=X", "USD / KRW", ["KOR"], True),
    ("USDHKD", "HKD=X", "USD / HKD", ["HKG"], True),
    ("USDCHF", "CHF=X", "USD / CHF", ["CHE"], True),
    ("USDSEK", "SEK=X", "USD / SEK", ["SWE"], True),
    ("USDNOK", "NOK=X", "USD / NOK", ["NOR"], True),
    ("USDMXN", "MXN=X", "USD / MXN", ["MEX"], True),
    ("USDZAR", "ZAR=X", "USD / ZAR", ["ZAF"], True),
    ("USDTHB", "THB=X", "USD / THB", ["THA"], True),
]

YFINANCE_MACRO = [
    ("GC1", "GC=F", "Gold Fut (USD/oz)", 2),
    ("CL1", "CL=F", "WTI Crude (USD/bbl)", 2),
    ("DXY", "DX-Y.NYB", "US Dollar Index", 3),
    ("EURUSD", "EURUSD=X", "EUR / USD", 4),
    ("USDJPY", "JPY=X", "USD / JPY", 2),
    ("SI1", "SI=F", "Silver Fut (USD/oz)", 2),
]

CRYPTO = [
    ("BTCUSD", "BTC/USDT", "BTCUSDT", "BTC-USD", "BTC-USDT", "XBTUSD", "XXBTZUSD", "Bitcoin (USD)", 0),
    ("ETHUSD", "ETH/USDT", "ETHUSDT", "ETH-USD", "ETH-USDT", "ETHUSD", "XETHZUSD", "Ethereum (USD)", 2),
    ("SOLUSD", "SOL/USDT", "SOLUSDT", "SOL-USD", "SOL-USDT", "SOLUSD", "SOLUSD", "Solana (USD)", 2),
    ("XRPUSD", "XRP/USDT", "XRPUSDT", "XRP-USD", "XRP-USDT", "XRPUSD", "XXRPZUSD", "XRP (USD)", 4),
]

RSS_FEEDS = [
    ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
    ("CNBC Markets", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("Google News Markets", "https://news.google.com/rss/search?q=stock+market+OR+federal+reserve+OR+nasdaq&hl=en-US&gl=US&ceid=US:en"),
    ("Google News Crypto", "https://news.google.com/rss/search?q=bitcoin+OR+ethereum+OR+crypto&hl=en-US&gl=US&ceid=US:en"),
    ("Google News Commodities", "https://news.google.com/rss/search?q=oil+prices+OR+gold+prices+OR+treasury+yield&hl=en-US&gl=US&ceid=US:en"),
]

KEYWORDS = {
    "NVDA": r"\bnvidia\b|\bjensen huang\b|\bcuda\b|\bgpu demand\b",
    "TSLA": r"\btesla\b|\belon musk\b|\boptimus\b",
    "PLTR": r"\bpalantir\b",
    "AMD": r"\bamd\b|\blisa su\b",
    "AAPL": r"\bapple\b|\biphone\b|\btim cook\b",
    "MSFT": r"\bmicrosoft\b|\bazure\b|\bsatya\b",
    "META": r"\bmeta platforms\b|\bfacebook\b|\binstagram\b|\bzuckerberg\b",
    "GOOGL": r"\balphabet\b|\bgoogle\b|\bgemini 4\b|\bandroid\b",
    "AMZN": r"\bamazon\b|\baws\b|\bbezos\b",
    "AVGO": r"\bbroadcom\b",
    "MSTR": r"\bmicrostrategy\b|\bstrategy inc\b|\bsaylor\b",
    "COIN": r"\bcoinbase\b",
    "SPX": r"\bs&p 500\b|\bs&p500\b|\bwall street\b|\bstock market\b|\bequities\b",
    "CCMP": r"\bnasdaq composite\b",
    "NDX": r"\bnasdaq[- ]?100\b|\bnasdaq\b",
    "INDU": r"\bdow jones\b|\bthe dow\b",
    "VIX": r"\bvix\b|\bvolatility index\b|\bfear gauge\b",
    "DAX": r"\bdax\b|\bgerman stocks\b",
    "UKX": r"\bftse\b|\blondon stocks\b",
    "N225": r"\bnikkei\b|\bjapan stocks\b",
    "HSI": r"\bhang seng\b|\bhong kong stocks\b",
    "KOSPI": r"\bkospi\b|\bkorea stocks\b",
    "BTCUSD": r"\bbitcoin\b|\bbtc\b|\bcrypto\b",
    "ETHUSD": r"\bethereum\b|\beth\b",
    "SOLUSD": r"\bsolana\b",
    "XRPUSD": r"\bxrp\b|\bripple\b",
    "XAUUSD": r"\bgold\b|\bbullion\b|\bxau\b",
    "GC1": r"\bgold futures\b|\bcomex gold\b",
    "CL1": r"\bwti\b|\bcrude\b|\boil price\b|\brent\b",
    "SI1": r"\bsilver\b",
    "USGG10YR": r"\b10[- ]?year\b|\btreasury yield\b|\btreasuries\b|\bbond yield\b",
    "DXY": r"\bdollar index\b|\bdxy\b|\bus dollar\b|\bgreenback\b",
    "EURUSD": r"\beuro\b|\beurusd\b",
    "USDJPY": r"\byen\b|\busdjpy\b",
}

FEED_LOG: list[dict] = []


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_feed(panel: str, call: str, symbol: str, value, ts: str | None, ok: bool, err: str = ""):
    FEED_LOG.append({
        "panel": panel, "call": call, "symbol": symbol,
        "value": value, "timestamp": ts, "ok": ok, "error": err,
    })


def http_get(url: str, timeout: int = 12, retries: int = 1) -> bytes:
    last = None
    for i in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last = e
            time.sleep(0.8 * (i + 1))
    raise last


def http_json(url: str, timeout: int = 12):
    return json.loads(http_get(url, timeout=timeout))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# --------------- Yahoo ---------------
def yahoo_chart(symbol: str, range_: str = "5d", interval: str = "1d") -> dict | None:
    enc = quote(symbol, safe="")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}"
        f"?range={range_}&interval={interval}&events=div%2Csplit"
    )
    try:
        data = http_json(url)
    except Exception:
        try:
            data = http_json(url.replace("query1.", "query2."))
        except Exception as e:
            return None
    result = (data.get("chart") or {}).get("result")
    if not result:
        return None
    return result[0]


def quote_from_chart(symbol: str) -> dict | None:
    r = yahoo_chart(symbol, "5d", "1d")
    if not r:
        return None
    meta = r.get("meta") or {}
    ts = r.get("timestamp") or []
    ind = (r.get("indicators") or {}).get("quote") or [{}]
    closes = (ind[0] or {}).get("close") or []
    pairs = [(t, c) for t, c in zip(ts, closes) if c is not None]
    last = meta.get("regularMarketPrice")
    if last is None and pairs:
        last = pairs[-1][1]
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    if pairs:
        # official previous close: last completed session before the latest last
        if last is not None and len(pairs) >= 2:
            # if last matches today's close (or live price), prev is prior close
            prev = pairs[-2][1] if abs(pairs[-1][1] - float(last)) < 1e-6 or True else prev
            # Prefer the close of the previous date
            last_ts = pairs[-1][0]
            last_day = datetime.fromtimestamp(last_ts, timezone.utc).date()
            prior = [p for p in pairs if datetime.fromtimestamp(p[0], timezone.utc).date() < last_day]
            if prior:
                prev = prior[-1][1]
            elif len(pairs) >= 2:
                prev = pairs[-2][1]
        elif prev is None and len(pairs) >= 2:
            prev = pairs[-2][1]
        t_use = meta.get("regularMarketTime") or (pairs[-1][0] if pairs else None)
    else:
        t_use = meta.get("regularMarketTime")
    if last is None:
        return None
    last = float(last)
    prev = float(prev) if prev is not None else None
    chg = (last - prev) if prev not in (None, 0) else None
    chg_pct = (chg / prev * 100.0) if chg is not None and prev else None
    return {
        "yahoo": symbol,
        "last": last,
        "prev": prev,
        "chg": chg,
        "chg_pct": chg_pct,
        "time": datetime.fromtimestamp(int(t_use), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t_use else None,
        "name": meta.get("shortName") or meta.get("longName") or symbol,
        "currency": meta.get("currency"),
        "exchange": meta.get("exchangeName"),
    }


def history_from_chart(symbol: str, range_: str = "2y", interval: str = "1d") -> dict | None:
    r = yahoo_chart(symbol, range_, interval)
    if not r:
        return None
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0] or {}
    adj = ((r.get("indicators") or {}).get("adjclose") or [{}])
    bars = []
    for i, t in enumerate(ts):
        o, h, l, c = (q.get("open") or [None]*len(ts))[i], (q.get("high") or [None]*len(ts))[i], (q.get("low") or [None]*len(ts))[i], (q.get("close") or [None]*len(ts))[i]
        v = (q.get("volume") or [None]*len(ts))[i]
        if c is None:
            continue
        bars.append({
            "t": datetime.fromtimestamp(int(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "o": o, "h": h, "l": l, "c": c, "v": v,
        })
    if not bars:
        return None
    return {"symbol": symbol, "interval": interval, "bars": bars, "asof": now_iso()}


# --------------- yfinance optional ---------------
def try_yfinance_quote(symbol: str) -> dict | None:
    try:
        import yfinance as yf
        t = yf.Ticker(symbol)
        info = {}
        # fast_info is lighter
        fi = getattr(t, "fast_info", None)
        last = prev = ts = None
        if fi is not None:
            try:
                last = float(fi["last_price"]) if fi.get("last_price") is not None else None
            except Exception:
                try:
                    last = float(fi.last_price)
                except Exception:
                    last = None
            try:
                prev = float(fi["previous_close"]) if fi.get("previous_close") is not None else None
            except Exception:
                try:
                    prev = float(fi.previous_close)
                except Exception:
                    prev = None
        if last is None:
            hist = t.history(period="5d", interval="1d", auto_adjust=False)
            if hist is None or hist.empty:
                return None
            last = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else None
            ts = hist.index[-1].to_pydatetime()
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            else:
                ts = ts.astimezone(timezone.utc)
            tiso = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            tiso = now_iso()
        if last is None:
            return None
        chg = (last - prev) if prev not in (None, 0) else None
        chg_pct = (chg / prev * 100.0) if chg is not None and prev else None
        return {"yahoo": symbol, "last": last, "prev": prev, "chg": chg, "chg_pct": chg_pct, "time": tiso}
    except Exception:
        return None



CNBC_SYMBOLS = {
    "^GSPC": ".SPX", "^IXIC": ".IXIC", "^NDX": ".NDX", "^DJI": ".DJI",
    "^RUT": ".RUT", "^VIX": ".VIX", "^GDAXI": ".GDAXI", "^FTSE": ".FTSE",
    "^N225": ".N225", "^HSI": ".HSI", "^KS11": ".KS11",
    "^STOXX50E": ".STOXX50", "^GSPTSE": ".GSPTSE", "^BVSP": ".BVSP",
    "000001.SS": ".SSEC", "^NSEI": ".NSEI", "^AXJO": ".AXJO",
    "GC=F": "@GC.1", "CL=F": "@CL.1", "SI=F": "@SI.1", "DX-Y.NYB": ".DXY",
    "EURUSD=X": "EUR=", "JPY=X": "JPY=", "GBPUSD=X": "GBP=", "AUDUSD=X": "AUD=",
    "NZDUSD=X": "NZD=", "CAD=X": "CAD=", "CNY=X": "CNY=", "INR=X": "INR=",
    "BRL=X": "BRL=", "KRW=X": "KRW=", "HKD=X": "HKD=", "CHF=X": "CHF=",
    "SEK=X": "SEK=", "NOK=X": "NOK=", "MXN=X": "MXN=", "ZAR=X": "ZAR=",
    "THB=X": "THB=", "^TNX": "US10Y",
    "XAU=": "XAU=", "XAUUSD": "XAU=",
}
for _s, _, _, _ in STOCKS:
    CNBC_SYMBOLS[_s] = _s


def parse_num(s):
    if s is None:
        return None
    s = str(s).strip().replace(",", "").replace("$", "").replace("%", "")
    if s.upper() in ("UNCH", "UNCH.", "FLAT"):
        return 0.0
    if s.upper() in ("", "N/A", "NA", "--", "-", "NULL"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_cnbc_last_time(lt) -> str | None:
    """Convert a CNBC last_time string to UTC ISO. Date-only values keep the old noon-ish stamp."""
    if lt is None or lt == "":
        return None
    if isinstance(lt, (int, float)) and lt > 10_000_000_000:
        return datetime.fromtimestamp(int(lt) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(lt, (int, float)) and lt > 1_000_000_000:
        return datetime.fromtimestamp(int(lt), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    s = str(lt).strip()
    m = re.match(
        r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})$",
        s,
    )
    if m:
        head, off = m.group(1), m.group(2)
        if off == "Z":
            return head + "Z"
        if ":" not in off:
            off = off[:3] + ":" + off[3:]
        dt = datetime.strptime(head + off, "%Y-%m-%dT%H:%M:%S%z")
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s) or re.match(r"^\d{4}-\d{2}-\d{2}[ T]", s):
        return s[:10] + "T21:00:00Z"
    return None


def cnbc_quote(yahoo_symbol: str) -> dict | None:
    sym = CNBC_SYMBOLS.get(yahoo_symbol) or CNBC_SYMBOLS.get(yahoo_symbol.upper())
    if not sym:
        # plain tickers, FX/metals spots (EUR=, XAU=) and CNBC futures (@GC.1)
        if (re.match(r"^[A-Z.]{1,10}$", yahoo_symbol)
                or re.match(r"^[A-Z]{2,6}=$", yahoo_symbol)
                or yahoo_symbol.startswith("@")):
            sym = yahoo_symbol
        else:
            return None
    url = (
        "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
        f"?requestMethod=quick&exthrs=1&noform=1&output=json&symbols={quote(sym, safe='')}"
    )
    try:
        d = http_json(url, timeout=12)
    except Exception:
        return None
    recs = ((d.get("FormattedQuoteResult") or {}).get("FormattedQuote")) or []
    rec = recs[0] if recs else None
    if not rec or rec.get("last") in (None, "") or rec.get("code") in (1, "1"):
        return None
    last = parse_num(rec.get("last"))
    chg = parse_num(rec.get("change"))
    chg_pct = parse_num(rec.get("change_pct"))
    prev = parse_num(rec.get("previous_day_closing"))
    if last is None:
        return None
    if chg is None and prev not in (None, 0):
        chg = last - prev
    if chg_pct is None and prev not in (None, 0) and chg is not None:
        chg_pct = chg / prev * 100.0
    tiso = parse_cnbc_last_time(rec.get("last_time") or rec.get("last_time_msec") or rec.get("last_time_fmt"))
    return {
        "yahoo": yahoo_symbol, "last": last, "prev": prev, "chg": chg, "chg_pct": chg_pct,
        "time": tiso, "name": rec.get("name") or rec.get("shortName"),
        "source": f"CNBC {sym}",
    }


def nasdaq_quote(symbol: str) -> dict | None:
    # US common stocks on Nasdaq/NYSE via Nasdaq's public quote API
    if not re.match(r"^[A-Z]{1,5}$", symbol):
        return None
    url = f"https://api.nasdaq.com/api/quote/{symbol}/info?assetclass=stocks"
    try:
        d = http_json(url, timeout=12)
    except Exception:
        return None
    pd_ = ((d.get("data") or {}).get("primaryData")) or {}
    last = parse_num(pd_.get("lastSalePrice"))
    chg = parse_num(pd_.get("netChange"))
    chg_pct = parse_num(pd_.get("percentageChange"))
    if last is None:
        return None
    ts = pd_.get("lastTradeTimestamp") or ""
    tiso = None
    try:
        tiso = datetime.strptime(ts.replace(",", ""), "%b %d %Y").strftime("%Y-%m-%dT21:00:00Z")
    except Exception:
        pass
    return {
        "yahoo": symbol, "last": last, "chg": chg, "chg_pct": chg_pct,
        "time": tiso, "source": f"Nasdaq {symbol}",
    }



def nasdaq_history(symbol: str, assetclass: str = "stocks", years: float = 2.1) -> dict | None:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=int(365 * years) + 20)
    url = (
        f"https://api.nasdaq.com/api/quote/{symbol}/historical"
        f"?assetclass={assetclass}&fromdate={start.strftime('%Y-%m-%d')}"
        f"&todate={end.strftime('%Y-%m-%d')}&limit=999"
    )
    try:
        d = http_json(url, timeout=20)
    except Exception:
        return None
    rows = (((d.get("data") or {}).get("tradesTable") or {}).get("rows")) or []
    bars = []
    for row in rows:
        ds = (row.get("date") or "").replace(",", "")
        dt = None
        for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%b %d %Y"):
            try:
                dt = datetime.strptime(ds.strip(), fmt)
                break
            except ValueError:
                pass
        c = parse_num(row.get("close") or row.get("value"))
        if not dt or c is None:
            continue
        bars.append({
            "t": dt.strftime("%Y-%m-%dT00:00:00Z"),
            "o": parse_num(row.get("open")),
            "h": parse_num(row.get("high")),
            "l": parse_num(row.get("low")),
            "c": c,
            "v": parse_num(row.get("volume")),
        })
    bars.sort(key=lambda b: b["t"])
    seen, out = set(), []
    for b in bars:
        if b["t"] in seen:
            continue
        seen.add(b["t"])
        out.append(b)
    if len(out) < 30:
        return None
    return {"symbol": symbol, "interval": "1d", "bars": out, "asof": now_iso(), "source": f"Nasdaq historical {symbol}"}

def treasury_10y_html() -> dict | None:
    year = datetime.now(timezone.utc).year
    url = (
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
        f"TextView?type=daily_treasury_yield_curve&field_tdr_date_value={year}"
    )
    try:
        raw = http_get(url, timeout=20, retries=1).decode("utf-8", "replace")
    except Exception:
        return None
    rows = re.findall(r"<tr[^>]*>[\s\S]*?</tr>", raw)
    parsed = []
    for row in rows:
        txt = re.sub(r"<[^>]+>", " ", row)
        txt = re.sub(r"\s+", " ", txt).strip()
        m = re.match(r"(\d{2}/\d{2}/\d{4})\s+(.*)", txt)
        if not m:
            continue
        date_s, rest = m.group(1), m.group(2).split()
        # columns after date: 1.5mo? the first data row sample ended with 10 Yr then 20, 30
        # From the 01/02/2026 row, 10 Yr is the value just before the last two (20y, 30y)
        # Safer: use the field class if present
        cell = re.search(r"views-field-field-bc-10year[^>]*>([^<]+)", row)
        if cell:
            val = parse_num(cell.group(1))
        else:
            nums = [parse_num(x) for x in rest]
            nums = [n for n in nums if n is not None]
            if len(nums) < 3:
                continue
            val = nums[-3]  # 10y, 20y, 30y typically last three
        if val is None:
            continue
        try:
            iso = datetime.strptime(date_s, "%m/%d/%Y").strftime("%Y-%m-%d")
        except ValueError:
            continue
        parsed.append((iso, val))
    if len(parsed) < 2:
        return None
    parsed.sort()
    d, v = parsed[-1]
    _, p = parsed[-2]
    chg = v - p
    return {
        "id": "USGG10YR", "name": "US 10Y Treasury Yield",
        "last": v, "prev": p, "chg": chg, "chg_pct": (chg / p * 100.0) if p else None,
        "time": d + "T00:00:00Z",
        "source": "US Treasury daily yield curve (10 Yr)", "decimals": 3,
    }


def cnbc_10y() -> dict | None:
    q = cnbc_quote("^TNX")  # mapped to US10Y
    if not q or q.get("last") is None:
        return None
    last = q["last"]
    # CNBC may return 4.936 already as a percent, or 4.936%
    return {
        "id": "USGG10YR", "name": "US 10Y Treasury Yield",
        "last": last, "prev": q.get("prev"), "chg": q.get("chg"),
        "chg_pct": q.get("chg_pct"), "time": q.get("time"),
        "source": "CNBC US10Y", "decimals": 3,
    }

def get_quote(symbol: str, panel: str, call: str = "yahoo") -> dict | None:
    q = None
    src = None
    try:
        q = quote_from_chart(symbol)
        if q:
            src = "yahoo_chart"
    except Exception:
        q = None
    if q is None:
        q = cnbc_quote(symbol)
        if q:
            src = q.get("source") or "cnbc"
    if q is None:
        q = nasdaq_quote(symbol)
        if q:
            src = q.get("source") or "nasdaq"
    if q is None:
        log_feed(panel, call, symbol, None, None, False, "unavailable")
        return None
    log_feed(panel, src, symbol, q["last"], q.get("time"), True)
    q["source"] = src
    return q


from concurrent.futures import ThreadPoolExecutor, as_completed

def get_quotes_many(jobs: list[tuple], panel: str, workers: int = 8) -> dict:
    """jobs: list of (id, yahoo, *rest). Returns id -> quote or None."""
    out = {}
    def one(job):
        id_, y = job[0], job[1]
        return id_, get_quote(y, panel)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one, job) for job in jobs]
        for f in as_completed(futs):
            id_, q = f.result()
            out[id_] = q
    return out



# --------------- Crypto ---------------
def binance_ticker(sym: str) -> dict | None:
    url = f"https://api.binance.com/api/v3/ticker/24hr?symbol={sym}"
    try:
        d = http_json(url, timeout=12)
        last = float(d["lastPrice"])
        chg = float(d["priceChange"])
        chg_pct = float(d["priceChangePercent"])
        ts = datetime.fromtimestamp(int(d["closeTime"]) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"last": last, "chg": chg, "chg_pct": chg_pct, "time": ts, "source": "binance"}
    except Exception:
        return None


def coinbase_ticker(product: str) -> dict | None:
    try:
        d = http_json(f"https://api.exchange.coinbase.com/products/{product}/ticker", timeout=12)
        last = float(d["price"])
        stats = http_json(f"https://api.exchange.coinbase.com/products/{product}/stats", timeout=12)
        prev = float(stats.get("open") or 0) or None
        chg = (last - prev) if prev else None
        chg_pct = (chg / prev * 100.0) if chg is not None and prev else None
        ts = d.get("time") or now_iso()
        if ts.endswith("+00:00"):
            ts = ts.replace("+00:00", "Z")
        return {"last": last, "chg": chg, "chg_pct": chg_pct, "time": ts, "source": "coinbase"}
    except Exception:
        return None


def kraken_ticker(pair: str, result_key: str | None = None) -> dict | None:
    try:
        d = http_json(f"https://api.kraken.com/0/public/Ticker?pair={pair}", timeout=12)
        res = d.get("result") or {}
        if not res:
            return None
        k = result_key if result_key in res else next(iter(res))
        rec = res[k]
        last = float(rec["c"][0])
        # 24h open ≈ last / (1 + pct) is not given; use vwap/open if present
        # Kraken 'o' is today's opening price
        prev = float(rec["o"]) if rec.get("o") else None
        chg = (last - prev) if prev else None
        chg_pct = (chg / prev * 100.0) if chg is not None and prev else None
        return {"last": last, "chg": chg, "chg_pct": chg_pct, "time": now_iso(), "source": "kraken"}
    except Exception:
        return None


def okx_ticker(inst: str) -> dict | None:
    try:
        d = http_json(f"https://www.okx.com/api/v5/market/ticker?instId={inst}", timeout=12)
        rec = (d.get("data") or [None])[0]
        if not rec:
            return None
        last = float(rec["last"])
        open24 = float(rec.get("open24h") or 0) or None
        chg = (last - open24) if open24 else None
        chg_pct = (chg / open24 * 100.0) if chg is not None and open24 else None
        ts = datetime.fromtimestamp(int(rec["ts"]) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"last": last, "chg": chg, "chg_pct": chg_pct, "time": ts, "source": "okx"}
    except Exception:
        return None


def ccxt_ticker(exchange: str, symbol: str) -> dict | None:
    try:
        import ccxt
        ex = getattr(ccxt, exchange)({"enableRateLimit": True, "timeout": 15000})
        t = ex.fetch_ticker(symbol)
        last = float(t["last"])
        chg = t.get("change")
        chg_pct = t.get("percentage")
        prev = t.get("open") or t.get("previousClose")
        if chg is None and prev:
            chg = last - float(prev)
        if chg_pct is None and prev:
            chg_pct = chg / float(prev) * 100.0
        ts = now_iso()
        if t.get("timestamp"):
            ts = datetime.fromtimestamp(int(t["timestamp"]) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"last": last, "chg": chg, "chg_pct": chg_pct, "time": ts, "source": f"ccxt.{exchange}"}
    except Exception:
        return None


def get_crypto(row) -> dict | None:
    did, ccxt_sym, b_sym, cb_sym, okx_sym, kr_sym, kr_key, name, decimals = row
    for fn, args, call in (
        (binance_ticker, (b_sym,), "binance"),
        (ccxt_ticker, ("binance", ccxt_sym), "ccxt.binance"),
        (coinbase_ticker, (cb_sym,), "coinbase"),
        (kraken_ticker, (kr_sym, kr_key), "kraken"),
        (okx_ticker, (okx_sym,), "okx"),
        (ccxt_ticker, ("kraken", ccxt_sym.replace("USDT", "USD")), "ccxt.kraken"),
    ):
        try:
            q = fn(*args)
        except Exception:
            q = None
        if q and q.get("last") is not None:
            q["id"] = did
            q["name"] = name
            q["decimals"] = decimals
            log_feed("MACRO", call, did, q["last"], q.get("time"), True)
            return q
    log_feed("MACRO", "crypto", did, None, None, False, "all venues failed")
    return None


def binance_klines(symbol: str, interval: str, limit: int = 400, start_ms: int | None = None) -> list[dict]:
    urls = [
        f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}",
        f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}",
        f"https://api.binance.us/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}",
    ]
    last_err = None
    raw = None
    for url in urls:
        if start_ms is not None:
            url += f"&startTime={start_ms}"
        try:
            raw = http_json(url, timeout=15)
            if raw:
                break
        except Exception as e:
            last_err = e
            raw = None
    if not raw:
        raise last_err or RuntimeError("binance klines empty")
    bars = []
    for k in raw:
        bars.append({
            "t": datetime.fromtimestamp(int(k[0]) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4]), "v": float(k[5]),
        })
    return bars


def okx_5m(inst: str = "BTC-USDT", limit: int = 400) -> list[dict]:
    raw = http_json(f"https://www.okx.com/api/v5/market/candles?instId={inst}&bar=5m&limit={min(limit, 300)}", timeout=15)
    rows = raw.get("data") or []
    bars = []
    for k in rows:
        bars.append({
            "t": datetime.fromtimestamp(int(k[0]) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4]), "v": float(k[5]),
        })
    bars.sort(key=lambda b: b["t"])
    return bars


def coinbase_5m(product: str = "BTC-USD", limit: int = 400) -> list[dict]:
    raw = http_json(f"https://api.exchange.coinbase.com/products/{product}/candles?granularity=300", timeout=15)
    bars = []
    for k in raw[:limit]:
        bars.append({
            "t": datetime.fromtimestamp(int(k[0]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "o": float(k[3]), "h": float(k[2]), "l": float(k[1]), "c": float(k[4]), "v": float(k[5]),
        })
    bars.sort(key=lambda b: b["t"])
    return bars


def fetch_btc_5m(limit: int = 400) -> tuple[list[dict], str]:
    errors = []
    for name, fn in (
        ("binance", lambda: binance_klines("BTCUSDT", "5m", limit)),
        ("okx", lambda: okx_5m("BTC-USDT", limit)),
        ("coinbase", lambda: coinbase_5m("BTC-USD", limit)),
    ):
        try:
            bars = fn()
            if bars and len(bars) >= 50:
                return bars[-limit:], name
            errors.append(f"{name}: {len(bars) if bars else 0} bars")
        except Exception as e:
            errors.append(f"{name}: {e}")
    raise RuntimeError(" | ".join(errors) or "all 5m venues failed")


def cnbc_price_bars(symbol: str, interval: str, start: datetime, end: datetime) -> dict:
    """CNBC harmony bars. XAU= is Gold / US Dollar Spot (not COMEX futures, not PAXG)."""
    a = start.strftime("%Y%m%d") + "000000"
    b = end.strftime("%Y%m%d%H%M%S")
    url = (
        "https://ts-api.cnbc.com/harmony/app/bars/"
        f"{quote(symbol, safe='=')}/{interval.upper()}/{a}/{b}/adjusted/EST5EDT.json"
    )
    data = http_json(url, timeout=30)
    raw = ((data.get("barData") or {}).get("priceBars")) or []
    bars = []
    for item in raw:
        c = parse_num(item.get("close"))
        if c is None:
            continue
        ms = item.get("tradeTimeinMills")
        if ms is None:
            continue
        t = datetime.fromtimestamp(int(ms) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        bars.append({
            "t": t,
            "o": parse_num(item.get("open")),
            "h": parse_num(item.get("high")),
            "l": parse_num(item.get("low")),
            "c": c,
            "v": parse_num(item.get("volume")) or 0,
        })
    meta = data.get("barData") or {}
    status = data.get("status")
    if status == "ERROR" and not bars:
        raise RuntimeError(data.get("statusMessage") or "CNBC bars error")
    return {
        "bars": bars,
        "symbol": meta.get("symbol") or symbol,
        "name": meta.get("companyName"),
        "exchange": meta.get("exchange"),
        "source": f"CNBC {symbol} {interval.upper()}",
    }


def fetch_gold_5m(limit: int = 400) -> tuple[list[dict], str]:
    now = datetime.now(timezone.utc)
    rec = cnbc_price_bars("XAU=", "5M", now - timedelta(days=10), now + timedelta(hours=2))
    bars = rec["bars"]
    if len(bars) < 50:
        raise RuntimeError(f"CNBC XAU= 5M returned {len(bars)} bars")
    return bars[-limit:], rec["source"]


def fetch_gold_daily(years: int = 5) -> tuple[list[dict], str]:
    now = datetime.now(timezone.utc)
    rec = cnbc_price_bars("XAU=", "1D", now - timedelta(days=365 * years + 10), now + timedelta(days=1))
    bars = rec["bars"]
    if len(bars) < 50:
        raise RuntimeError(f"CNBC XAU= 1D returned {len(bars)} bars")
    return bars, rec["source"]


def gold_spot_quote() -> dict | None:
    q = cnbc_quote("XAU=")
    if q and q.get("last"):
        return q
    try:
        d = http_json("https://api.coinbase.com/v2/prices/XAU-USD/spot", timeout=12)
        amt = parse_num((d.get("data") or {}).get("amount"))
        if amt:
            return {
                "yahoo": "XAU=", "last": amt, "prev": None, "chg": None, "chg_pct": None,
                "time": now_iso(), "name": "Gold / US Dollar Spot",
                "source": "Coinbase XAU-USD spot",
            }
    except Exception:
        return None
    return None


def binance_daily_paged(symbol: str, years: int = 10) -> list[dict]:
    start = datetime.now(timezone.utc) - timedelta(days=365 * years + 10)
    start_ms = int(start.timestamp() * 1000)
    all_bars: list[dict] = []
    while True:
        batch = binance_klines(symbol, "1d", 1000, start_ms)
        if not batch:
            break
        all_bars.extend(batch)
        last_t = datetime.strptime(batch[-1]["t"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        nxt = last_t + timedelta(days=1)
        if nxt >= datetime.now(timezone.utc) - timedelta(hours=1) or len(batch) < 1000:
            break
        start_ms = int(nxt.timestamp() * 1000)
        time.sleep(0.15)
    # de-dupe by t
    seen = set()
    out = []
    for b in all_bars:
        if b["t"] in seen:
            continue
        seen.add(b["t"])
        out.append(b)
    return out


# --------------- 10Y yield ---------------
def fred_dgs10() -> dict | None:
    urls = [
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10",
        "https://fred.stlouisfed.org/data/DGS10.csv",
    ]
    for url in urls:
        try:
            raw = http_get(url, timeout=20, retries=1).decode("utf-8", "replace")
        except Exception:
            continue
        rows = []
        for line in raw.splitlines():
            if not line or line.startswith("DATE") or line.startswith("observation"):
                # DGS10.txt has a preamble
                if "," in line and line.upper().startswith("DATE"):
                    continue
                if not re.match(r"\d{4}-\d{2}-\d{2}", line):
                    continue
            parts = re.split(r"[,\s]+", line.strip())
            if len(parts) < 2 or not re.match(r"\d{4}-\d{2}-\d{2}", parts[0]):
                continue
            val = parts[1].strip()
            if val in (".", "", "ND"):
                continue
            try:
                rows.append((parts[0], float(val)))
            except ValueError:
                continue
        if len(rows) >= 2:
            d, v = rows[-1]
            _, p = rows[-2]
            chg = v - p
            return {
                "id": "USGG10YR", "name": "US 10Y Treasury Yield",
                "last": v, "prev": p, "chg": chg, "chg_pct": (chg / p * 100.0) if p else None,
                "time": d + "T00:00:00Z", "source": "fredgraph.csv DGS10", "decimals": 3,
            }
    return None


def treasury_10y() -> dict | None:
    year = datetime.now(timezone.utc).year
    urls = [
        (
            f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"daily-treasury-rates.csv/all/{year}"
            f"?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
        ),
        (
            f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"TextView?type=daily_treasury_yield_curve&field_tdr_date_value={year}"
        ),
    ]
    for url in urls:
        try:
            raw = http_get(url, timeout=20, retries=1).decode("utf-8", "replace")
        except Exception:
            continue
        # CSV has Date, 1 Mo, ... 10 Yr ...
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        header = None
        idx = None
        rows = []
        for ln in lines:
            cols = [c.strip().strip('"') for c in ln.split(",")]
            if header is None:
                joined = ",".join(cols).lower()
                if "10 yr" in joined or "10-yr" in joined or "10yr" in joined:
                    header = cols
                    for i, c in enumerate(cols):
                        cl = c.lower().replace(" ", "")
                        if cl in ("10yr", "10-yr") or c.lower() == "10 yr":
                            idx = i
                            break
                continue
            if idx is None or len(cols) <= idx:
                continue
            try:
                val = float(cols[idx])
            except ValueError:
                continue
            rows.append((cols[0], val))
        if len(rows) >= 2:
            # treasury dates are often MM/DD/YYYY, newest first
            def parse_d(s):
                for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d-%b-%Y"):
                    try:
                        return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
                    except ValueError:
                        pass
                return s
            rows_sorted = sorted(rows, key=lambda r: parse_d(r[0]))
            d, v = rows_sorted[-1]
            _, p = rows_sorted[-2]
            chg = v - p
            iso = parse_d(d) + "T00:00:00Z"
            return {
                "id": "USGG10YR", "name": "US 10Y Treasury Yield",
                "last": v, "prev": p, "chg": chg, "chg_pct": (chg / p * 100.0) if p else None,
                "time": iso, "source": "US Treasury daily yield curve (10 Yr)", "decimals": 3,
            }
    return None


def tnx_10y() -> dict | None:
    q = get_quote("^TNX", "MACRO", "yahoo ^TNX")
    if not q:
        return None
    # ^TNX is yield * 10, e.g. 41.23 => 4.123%
    last = q["last"] / 10.0
    prev = (q["prev"] / 10.0) if q.get("prev") is not None else None
    chg = (last - prev) if prev is not None else None
    return {
        "id": "USGG10YR", "name": "US 10Y Treasury Yield",
        "last": last, "prev": prev, "chg": chg,
        "chg_pct": (chg / prev * 100.0) if chg is not None and prev else None,
        "time": q.get("time"), "source": "Yahoo ^TNX / 10 (CBOE 10Y yield, not FRED DGS10)", "decimals": 3,
    }


def get_10y() -> dict | None:
    for fn, name in ((fred_dgs10, "FRED DGS10"), (treasury_10y_html, "US Treasury HTML"),
                     (treasury_10y, "US Treasury CSV"), (cnbc_10y, "CNBC US10Y"), (tnx_10y, "Yahoo ^TNX")):
        try:
            q = fn()
        except Exception as e:
            log_feed("MACRO", name, "USGG10YR", None, None, False, str(e)[:160])
            q = None
        if q:
            log_feed("MACRO", q["source"], "USGG10YR", q["last"], q.get("time"), True)
            return q
    log_feed("MACRO", "10Y", "USGG10YR", None, None, False, "all sources failed")
    return None


# --------------- News ---------------
def parse_rss(source: str, url: str) -> list[dict]:
    items = []
    try:
        raw = http_get(url, timeout=18, retries=1)
    except Exception as e:
        log_feed("NEWS", "rss", source, None, None, False, str(e)[:160])
        return items
    try:
        import feedparser
        feed = feedparser.parse(raw)
        entries = feed.entries or []
        src_name = source
        for e in entries:
            title = (e.get("title") or "").strip()
            if not title:
                continue
            link = e.get("link") or ""
            published = e.get("published") or e.get("updated") or ""
            tiso = None
            if getattr(e, "published_parsed", None):
                tiso = datetime(*e.published_parsed[:6], tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            elif getattr(e, "updated_parsed", None):
                tiso = datetime(*e.updated_parsed[:6], tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            items.append({"source": src_name, "title": title, "url": link, "time": tiso or now_iso()})
        log_feed("NEWS", "feedparser", source, len(items), now_iso(), True)
        return items
    except ImportError:
        pass
    # very small fallback parser
    text = raw.decode("utf-8", "replace")
    blocks = re.findall(r"<item\b[\s\S]*?</item>", text, re.I)[:40]
    for b in blocks:
        def tag(n):
            m = re.search(rf"<{n}[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{n}>", b, re.I | re.S)
            return re.sub("<[^>]+>", "", m.group(1)).strip() if m else ""
        title = tag("title")
        if not title:
            continue
        items.append({"source": source, "title": title, "url": tag("link"), "time": tag("pubDate") or now_iso()})
    log_feed("NEWS", "rss-fallback", source, len(items), now_iso(), True)
    return items


def tag_story(title: str) -> list[str]:
    t = title.lower()
    hits = []
    for sym, pat in KEYWORDS.items():
        if re.search(pat, t, re.I):
            hits.append(sym)
    return hits


# --------------- Backtest ---------------
def backtest_ma(bars: list[dict], fast: int = 50, slow: int = 200, fee: float = 0.001) -> dict | None:
    if len(bars) < slow + 5:
        return None
    closes = [b["c"] for b in bars]
    times = [b["t"] for b in bars]
    # fill on next bar's close (next bar after signal). Parent: "fill on the next bar".
    def sma(i, n):
        return sum(closes[i - n + 1:i + 1]) / n

    pos = 0  # 0 or 1
    cash = 1.0
    shares = 0.0
    eq = []
    strat_rets = []
    bh_shares = (1.0 * (1 - fee)) / closes[slow]  # buy & hold enters on first valid next bar after slow is ready
    # actually enter BH at the same first fill bar
    first_fill = None
    trades = 0
    for i in range(slow - 1, len(closes) - 1):
        signal = 1 if sma(i, fast) > sma(i, slow) else 0
        # fill at next bar close i+1
        fill_i = i + 1
        px = closes[fill_i]
        if first_fill is None:
            first_fill = fill_i
            bh_shares = (1.0 * (1 - fee)) / px
        if signal != pos:
            if pos == 1 and shares > 0:
                cash = shares * px * (1 - fee)
                shares = 0.0
                trades += 1
            if signal == 1 and cash > 0:
                shares = (cash * (1 - fee)) / px
                cash = 0.0
                trades += 1
            pos = signal
        value = cash + shares * px
        bh = bh_shares * px
        eq.append({"t": times[fill_i], "strategy": value, "buy_hold": bh})
        if len(eq) >= 2:
            strat_rets.append(eq[-1]["strategy"] / eq[-2]["strategy"] - 1)

    def stats(values, rets):
        if not values:
            return None
        start, end = values[0], values[-1]
        total = end / start - 1
        n = len(values)
        # annualize as daily
        years = max(n / 252.0, 1e-9)
        cagr = (end / start) ** (1 / years) - 1 if start > 0 and end > 0 else None
        if rets:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / max(len(rets) - 1, 1)
            std = math.sqrt(var)
            sharpe = (mean / std * math.sqrt(252)) if std > 0 else None
        else:
            sharpe = None
        peak = values[0]
        maxdd = 0.0
        for v in values:
            peak = max(peak, v)
            dd = v / peak - 1
            maxdd = min(maxdd, dd)
        return {
            "total_return": total,
            "cagr": cagr,
            "sharpe": sharpe,
            "max_drawdown": maxdd,
            "end_value": end,
        }

    s_vals = [e["strategy"] for e in eq]
    b_vals = [e["buy_hold"] for e in eq]
    bh_rets = []
    for i in range(1, len(b_vals)):
        bh_rets.append(b_vals[i] / b_vals[i - 1] - 1)
    # holdout = last 30% (judges only)
    cut = int(len(eq) * 0.7)
    def slice_stats(e_slice):
        if len(e_slice) < 3:
            return None
        sv = [e["strategy"] for e in e_slice]
        bv = [e["buy_hold"] for e in e_slice]
        # rebase to 1
        sv = [v / sv[0] for v in sv]
        bv = [v / bv[0] for v in bv]
        sr = [sv[i] / sv[i - 1] - 1 for i in range(1, len(sv))]
        br = [bv[i] / bv[i - 1] - 1 for i in range(1, len(bv))]
        return {"strategy": stats(sv, sr), "buy_hold": stats(bv, br)}

    # downsample equity to ~400 points for the web chart
    step = max(1, len(eq) // 400)
    eq_out = eq[::step]
    if eq_out[-1] is not eq[-1]:
        eq_out.append(eq[-1])
    return {
        "symbol": "BTCUSD",
        "rule": "Long when SMA50 > SMA200, else cash. Fill on the next bar close.",
        "fees": "0.1% per side",
        "interval": "1d",
        "bars": len(bars),
        "start": times[first_fill] if first_fill is not None else times[0],
        "end": times[-1],
        "trades": trades,
        "strategy": stats(s_vals, strat_rets),
        "buy_hold": stats(b_vals, bh_rets),
        "in_sample": slice_stats(eq[:cut]),
        "holdout_last_30pct": slice_stats(eq[cut:]),
        "equity": eq_out,
        "asof": now_iso(),
        "note": "The last 30% of the sample is a holdout: the rule is not tuned on it. Not investment advice.",
    }


# --------------- Geojson ---------------
def simplify_geojson(src: Path, dest: Path) -> None:
    geo = json.loads(src.read_text(encoding="utf-8"))
    out_feats = []
    for f in geo.get("features") or []:
        p = f.get("properties") or {}
        props = {
            "ADM0_A3": p.get("ADM0_A3") or p.get("ISO_A3") or p.get("ISO_A3_EH"),
            "NAME": p.get("NAME") or p.get("ADMIN") or p.get("NAME_EN"),
        }
        geom = f.get("geometry")
        if not geom:
            continue
        def quant(c):
            if isinstance(c, list):
                return [quant(x) for x in c]
            if isinstance(c, float):
                return round(c, 3)
            return c
        geom = {"type": geom["type"], "coordinates": quant(geom["coordinates"])}
        out_feats.append({"type": "Feature", "properties": props, "geometry": geom})
    write_json(dest, {"type": "FeatureCollection", "features": out_feats})


# --------------- Main ---------------
def row_from_quote(id_, name, flag, q, decimals=2):
    if not q:
        return {
            "id": id_, "name": name, "flag": flag, "last": None, "chg": None,
            "chg_pct": None, "time": None, "status": "unavailable", "decimals": decimals,
        }
    return {
        "id": id_, "name": name, "flag": flag,
        "last": q["last"], "chg": q.get("chg"), "chg_pct": q.get("chg_pct"),
        "time": q.get("time"), "status": "ok", "source": q.get("source"),
        "decimals": decimals, "yahoo": q.get("yahoo"),
    }


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    HIST.mkdir(parents=True, exist_ok=True)

    # Geojson
    src = Path("/tmp/ne_110m_admin_0_countries.geojson")
    dest = DATA / "world.geojson"
    if src.exists() and not dest.exists():
        simplify_geojson(src, dest)
    elif not dest.exists():
        # try download
        urls = [
            "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson",
            "https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json",
        ]
        for u in urls:
            try:
                raw = http_get(u, timeout=40, retries=1)
                Path("/tmp/ne_download.geojson").write_bytes(raw)
                if u.endswith("countries-110m.json"):
                    dest.write_bytes(raw)  # topojson; JS will need to handle? skip if natural earth works
                else:
                    simplify_geojson(Path("/tmp/ne_download.geojson"), dest)
                break
            except Exception as e:
                log_feed("MARKET IMPACT", "geojson", "world", None, None, False, str(e)[:160])
    if dest.exists():
        log_feed("MARKET IMPACT", "naturalearth", "world.geojson", dest.stat().st_size, now_iso(), True)

    quotes = {"asof": now_iso(), "indices": [], "stocks": []}
    lookup = {}  # id -> row

    print("Fetching major indices...", flush=True)
    iq = get_quotes_many(INDICES, "MAJOR INDICES")
    for id_, y, name, flag in INDICES:
        row = row_from_quote(id_, name, flag, iq.get(id_), 2)
        quotes["indices"].append(row)
        lookup[id_] = row

    print("Fetching key stocks...", flush=True)
    sq = get_quotes_many(STOCKS, "KEY STOCKS")
    for id_, y, name, flag in STOCKS:
        row = row_from_quote(id_, name, flag, sq.get(id_), 2)
        quotes["stocks"].append(row)
        lookup[id_] = row

    print("Fetching map indices...", flush=True)
    map_equity = {}
    extra_needed = [t for t in MAP_INDICES if t[0] not in lookup or lookup[t[0]]["status"] != "ok"]
    if extra_needed:
        mq = get_quotes_many(extra_needed, "MARKET IMPACT")
        for id_, y, iso in extra_needed:
            q = mq.get(id_)
            lookup[id_] = row_from_quote(id_, id_, "", q, 2)
    for id_, y, iso in MAP_INDICES:
        row = lookup.get(id_)
        if not row:
            row = row_from_quote(id_, id_, "", None, 2)
            lookup[id_] = row
        if row["status"] == "ok" and row.get("chg_pct") is not None:
            if iso == "EUR":
                for c in EUROZONE:
                    if c == "DEU":
                        continue  # Germany uses DAX when available
                    map_equity[c] = {"id": id_, "chg_pct": row["chg_pct"], "time": row.get("time")}
            else:
                map_equity[iso] = {"id": id_, "chg_pct": row["chg_pct"], "time": row.get("time")}
        elif iso == "EUR":
            log_feed("MARKET IMPACT", "yahoo", id_, None, None, False, "unavailable")

    # If DAX failed, eurozone already has STOXX50E including DEU unless we skipped DEU
    if "DEU" not in map_equity and lookup.get("SX5E") and lookup["SX5E"]["status"] == "ok":
        map_equity["DEU"] = {"id": "SX5E", "chg_pct": lookup["SX5E"]["chg_pct"], "time": lookup["SX5E"].get("time")}

    print("Fetching FX for currency map...", flush=True)
    map_fx = {}
    fx_rows = {}
    fxq = get_quotes_many(FX, "MARKET IMPACT")
    for id_, y, name, countries, invert in FX:
        q = fxq.get(id_)
        if not q or q.get("chg_pct") is None:
            continue
        pct = -q["chg_pct"] if invert else q["chg_pct"]
        fx_rows[id_] = {**q, "local_chg_pct": pct, "name": name}
        for c in countries:
            map_fx[c] = {"id": id_, "chg_pct": pct, "time": q.get("time")}

    print("Fetching macro...", flush=True)
    macro = {"asof": now_iso(), "rows": []}
    # crypto first, as in the design
    crypto_rows = []
    for crow in CRYPTO:
        q = get_crypto(crow)
        if q:
            crypto_rows.append(row_from_quote(q["id"], q["name"], "CR", q, q["decimals"]))
            lookup[q["id"]] = crypto_rows[-1]
        else:
            crypto_rows.append(row_from_quote(crow[0], crow[7], "CR", None, crow[8]))
    macro["rows"].extend(crypto_rows)

    already = {r["id"]: r for r in macro["rows"]}
    need = [t for t in YFINANCE_MACRO if t[0] not in fx_rows]
    mq = get_quotes_many(need, "MACRO") if need else {}
    for id_, y, name, decimals in YFINANCE_MACRO:
        q = fx_rows.get(id_) or mq.get(id_)
        row = row_from_quote(id_, name, "", q, decimals)
        macro["rows"].append(row)
        lookup[id_] = row

    ten = get_10y()
    ten_row = row_from_quote("USGG10YR", "US 10Y Treasury Yield", "US", ten, 3)
    if ten:
        ten_row["source"] = ten.get("source")
    # insert 10Y after CL1, before DXY as in the design: GC, CL, 10Y, DXY, EUR, JPY, SI
    ids_order = [r["id"] for r in macro["rows"]]
    # current: cryptos + GC CL DXY EUR JPY SI
    # rebuild in design order
    byid = {r["id"]: r for r in macro["rows"]}
    byid["USGG10YR"] = ten_row
    gq = gold_spot_quote()
    gold_row = row_from_quote("XAUUSD", "Gold Spot (XAU/USD)", "", gq, 2)
    if gq:
        gold_row["source"] = gq.get("source") or "CNBC XAU="
        gold_row["name"] = "Gold Spot (XAU/USD)"
    byid["XAUUSD"] = gold_row
    lookup["XAUUSD"] = gold_row
    order = ["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "XAUUSD", "GC1", "CL1", "USGG10YR", "DXY", "EURUSD", "USDJPY", "SI1"]
    macro["rows"] = [byid[i] for i in order if i in byid]
    lookup["USGG10YR"] = ten_row

    quotes["map_equity"] = map_equity
    quotes["map_fx"] = map_fx
    quotes["asof"] = now_iso()
    write_json(DATA / "quotes.json", quotes)
    write_json(DATA / "macro.json", macro)

    print("Fetching BTC 5m bars...", flush=True)
    existing_intra = None
    existing_path = DATA / "btc_intraday.json"
    if existing_path.exists():
        try:
            existing_intra = json.loads(existing_path.read_text(encoding="utf-8"))
        except Exception:
            existing_intra = None
    btc_intraday = {"symbol": "BTCUSD", "interval": "5m", "bars": [], "asof": now_iso(), "status": "unavailable"}
    try:
        bars5, src = fetch_btc_5m(400)
        btc_intraday = {"symbol": "BTCUSD", "interval": "5m", "bars": bars5, "asof": now_iso(), "status": "ok", "source": src}
        log_feed("MARKET MOVE", f"{src} klines 5m", "BTCUSDT", bars5[-1]["c"], bars5[-1]["t"], True)
    except Exception as e:
        try:
            h = history_from_chart("BTC-USD", "5d", "5m")
            if h and h["bars"]:
                btc_intraday = {"symbol": "BTCUSD", "interval": "5m", "bars": h["bars"][-400:], "asof": now_iso(), "status": "ok", "source": "yahoo BTC-USD"}
                log_feed("MARKET MOVE", "yahoo 5m", "BTC-USD", h["bars"][-1]["c"], h["bars"][-1]["t"], True)
            else:
                raise RuntimeError("empty")
        except Exception as e2:
            log_feed("MARKET MOVE", "5m", "BTCUSD", None, None, False, f"{e} | {e2}"[:200])
            if existing_intra and len(existing_intra.get("bars") or []) >= 50:
                btc_intraday = existing_intra
                btc_intraday["kept_existing"] = True
                log_feed("MARKET MOVE", "cached 5m", "BTCUSD", existing_intra["bars"][-1]["c"], existing_intra["bars"][-1]["t"], True)
    write_json(DATA / "btc_intraday.json", btc_intraday)

    print("Fetching GOLD SPOT (XAU=) 5m bars...", flush=True)
    gold_path = DATA / "gold_intraday.json"
    existing_gold = None
    if gold_path.exists():
        try:
            existing_gold = json.loads(gold_path.read_text(encoding="utf-8"))
        except Exception:
            existing_gold = None
    gold_intraday = {"symbol": "XAUUSD", "interval": "5m", "bars": [], "asof": now_iso(), "status": "unavailable"}
    try:
        gbars, gsrc = fetch_gold_5m(400)
        gold_intraday = {
            "symbol": "XAUUSD",
            "name": "GOLD SPOT (XAU/USD)",
            "interval": "5m",
            "bars": gbars,
            "asof": now_iso(),
            "status": "ok",
            "source": gsrc,
            "note": "CNBC XAU= Gold / US Dollar Spot. Not COMEX futures and not PAXG/XAUT.",
        }
        log_feed("GOLD SPOT", gsrc, "XAU=", gbars[-1]["c"], gbars[-1]["t"], True)
    except Exception as e:
        log_feed("GOLD SPOT", "5m", "XAU=", None, None, False, str(e)[:200])
        if existing_gold and len(existing_gold.get("bars") or []) >= 50:
            gold_intraday = existing_gold
            gold_intraday["kept_existing"] = True
            log_feed("GOLD SPOT", "cached 5m", "XAU=", existing_gold["bars"][-1]["c"], existing_gold["bars"][-1]["t"], True)
        else:
            gold_intraday = existing_gold or gold_intraday
            if not (gold_intraday.get("bars")):
                print("Gold 5m fetch failed and no cache to keep:", e, file=sys.stderr)
    if gold_intraday.get("bars"):
        write_json(gold_path, gold_intraday)
    elif existing_gold and existing_gold.get("bars"):
        print("Leaving existing gold_intraday.json in place (empty fetch).", flush=True)
    else:
        write_json(gold_path, gold_intraday)

    print("Fetching daily history for GP and backtest...", flush=True)
    history_index = {"asof": now_iso(), "tickers": {}}
    # indices + stocks + BTC
    hist_jobs = [(id_, y) for id_, y, *_ in INDICES] + [(id_, y) for id_, y, *_ in STOCKS]
    hist_jobs += [("SX5E", "^STOXX50E"), ("SPTSX", "^GSPTSE"), ("IBOV", "^BVSP"),
                  ("SHCOMP", "000001.SS"), ("NIFTY", "^NSEI"), ("AS51", "^AXJO"),
                  ("GC1", "GC=F"), ("CL1", "CL=F"), ("SI1", "SI=F"),
                  ("DXY", "DX-Y.NYB"), ("EURUSD", "EURUSD=X"), ("USDJPY", "JPY=X")]

    def _one_hist(job):
        id_, y = job
        try:
            h = history_from_chart(y, "2y", "1d")
            return id_, y, h, None
        except Exception as e:
            return id_, y, None, str(e)[:160]
    with ThreadPoolExecutor(max_workers=8) as ex:
        for id_, y, h, err in ex.map(_one_hist, hist_jobs):
            if h and h.get("bars"):
                write_json(HIST / f"{id_}.json", {"id": id_, "yahoo": y, **h})
                history_index["tickers"][id_] = {"yahoo": y, "bars": len(h["bars"]), "start": h["bars"][0]["t"], "end": h["bars"][-1]["t"]}
                log_feed("GP", "yahoo 2y", id_, len(h["bars"]), h["bars"][-1]["t"], True)
            else:
                log_feed("GP", "yahoo 2y", id_, None, None, False, err or "empty")
                # Nasdaq fallback for US stocks and a few indices
                ns = {"CCMP": ("COMP", "index"), "NDX": ("NDX", "index")}.get(id_)
                if ns is None and re.match(r"^[A-Z]{1,5}$", id_):
                    ns = (id_, "stocks")
                if ns:
                    try:
                        h2 = nasdaq_history(ns[0], ns[1])
                        if h2 and h2.get("bars"):
                            write_json(HIST / f"{id_}.json", {"id": id_, "yahoo": y, **h2})
                            history_index["tickers"][id_] = {"yahoo": y, "bars": len(h2["bars"]), "start": h2["bars"][0]["t"], "end": h2["bars"][-1]["t"], "source": h2.get("source")}
                            log_feed("GP", "nasdaq 2y", id_, len(h2["bars"]), h2["bars"][-1]["t"], True)
                    except Exception as e2:
                        log_feed("GP", "nasdaq 2y", id_, None, None, False, str(e2)[:160])

    # BTC daily ~10y for backtest + 2y already covered
    btc_daily = None
    existing = HIST / "BTCUSD.json"
    if existing.exists():
        try:
            prev = json.loads(existing.read_text(encoding="utf-8"))
            btc_daily = prev.get("bars") or None
            if btc_daily:
                history_index["tickers"]["BTCUSD"] = {"yahoo": "BTC-USD", "bars": len(btc_daily), "start": btc_daily[0]["t"], "end": btc_daily[-1]["t"]}
                log_feed("GP", "cached 1d", "BTCUSD", len(btc_daily), btc_daily[-1]["t"], True)
        except Exception:
            btc_daily = None
    if btc_daily is None:
        try:
            btc_daily = binance_daily_paged("BTCUSDT", 10)
            if btc_daily:
                write_json(HIST / "BTCUSD.json", {"id": "BTCUSD", "yahoo": "BTC-USD", "interval": "1d", "bars": btc_daily, "asof": now_iso(), "source": "binance"})
                history_index["tickers"]["BTCUSD"] = {"yahoo": "BTC-USD", "bars": len(btc_daily), "start": btc_daily[0]["t"], "end": btc_daily[-1]["t"]}
                log_feed("GP", "binance 1d", "BTCUSD", len(btc_daily), btc_daily[-1]["t"], True)
        except Exception as e:
            try:
                h = history_from_chart("BTC-USD", "10y", "1d")
                if h and h["bars"]:
                    btc_daily = h["bars"]
                    write_json(HIST / "BTCUSD.json", {"id": "BTCUSD", "yahoo": "BTC-USD", **h, "source": "yahoo"})
                    history_index["tickers"]["BTCUSD"] = {"yahoo": "BTC-USD", "bars": len(btc_daily), "start": btc_daily[0]["t"], "end": btc_daily[-1]["t"]}
                    log_feed("GP", "yahoo 10y", "BTCUSD", len(btc_daily), btc_daily[-1]["t"], True)
                else:
                    log_feed("GP", "BTC daily", "BTCUSD", None, None, False, str(e)[:160])
            except Exception as e2:
                log_feed("GP", "BTC daily", "BTCUSD", None, None, False, f"{e} | {e2}"[:200])

    # ETH/SOL/XRP 2y from binance if possible
    for did, inst in (("ETHUSD", "ETHUSDT"), ("SOLUSD", "SOLUSDT"), ("XRPUSD", "XRPUSDT")):
        cached = HIST / f"{did}.json"
        if cached.exists():
            try:
                prev = json.loads(cached.read_text(encoding="utf-8"))
                bars = prev.get("bars") or []
                if bars:
                    history_index["tickers"][did] = {"bars": len(bars), "start": bars[0]["t"], "end": bars[-1]["t"]}
                    log_feed("GP", "cached 1d", did, len(bars), bars[-1]["t"], True)
                    continue
            except Exception:
                pass
        try:
            bars = binance_daily_paged(inst, 2)
            if bars:
                write_json(HIST / f"{did}.json", {"id": did, "interval": "1d", "bars": bars, "asof": now_iso(), "source": "binance"})
                history_index["tickers"][did] = {"bars": len(bars), "start": bars[0]["t"], "end": bars[-1]["t"]}
                log_feed("GP", "binance 1d", did, len(bars), bars[-1]["t"], True)
        except Exception as e:
            log_feed("GP", "binance 1d", did, None, None, False, str(e)[:160])

    # Gold spot daily for XAU GP / GOLD GP (spot, not GC=F futures)
    gold_hist_path = HIST / "XAUUSD.json"
    existing_gh = None
    if gold_hist_path.exists():
        try:
            existing_gh = json.loads(gold_hist_path.read_text(encoding="utf-8"))
        except Exception:
            existing_gh = None
    gold_daily = (existing_gh or {}).get("bars") if existing_gh else None
    if gold_daily:
        history_index["tickers"]["XAUUSD"] = {
            "cnbc": "XAU=", "bars": len(gold_daily),
            "start": gold_daily[0]["t"], "end": gold_daily[-1]["t"],
        }
        log_feed("GP", "cached 1d", "XAUUSD", len(gold_daily), gold_daily[-1]["t"], True)
    try:
        gdaily, gsrc = fetch_gold_daily(5)
        if gdaily:
            write_json(gold_hist_path, {
                "id": "XAUUSD", "cnbc": "XAU=", "interval": "1d",
                "bars": gdaily, "asof": now_iso(), "source": gsrc,
                "name": "GOLD SPOT (XAU/USD)",
                "note": "CNBC XAU= Gold / US Dollar Spot. Not COMEX futures and not PAXG/XAUT.",
            })
            history_index["tickers"]["XAUUSD"] = {
                "cnbc": "XAU=", "bars": len(gdaily),
                "start": gdaily[0]["t"], "end": gdaily[-1]["t"],
            }
            log_feed("GP", gsrc, "XAUUSD", len(gdaily), gdaily[-1]["t"], True)
            gold_daily = gdaily
        elif existing_gh and existing_gh.get("bars"):
            print("Leaving existing XAUUSD daily history (empty fetch).", flush=True)
    except Exception as e:
        log_feed("GP", "CNBC XAU= 1D", "XAUUSD", None, None, False, str(e)[:200])
        if existing_gh and existing_gh.get("bars"):
            print("Keeping cached XAUUSD daily history after failed fetch.", flush=True)

    write_json(DATA / "history_index.json", history_index)

    print("Running 50/200 backtest on BTC...", flush=True)
    if btc_daily and len(btc_daily) >= 220:
        bt = backtest_ma(btc_daily)
        write_json(DATA / "backtest.json", bt)
        if bt and bt.get("strategy"):
            log_feed("BTST", "50/200 vs BH", "BTCUSD", bt["strategy"]["total_return"], bt.get("end"), True)
    else:
        write_json(DATA / "backtest.json", {"available": False, "reason": "Not enough BTC daily bars to run the 50/200 backtest.", "asof": now_iso()})
        log_feed("BTST", "50/200 vs BH", "BTCUSD", None, None, False, "insufficient bars")

    # Keep an existing GOLD fan if present; never invent one.
    # A leftover BTC fan must not be drawn on the GOLD SPOT panel.
    fc_path = DATA / "forecast.json"
    prev_fc = None
    if fc_path.exists():
        try:
            prev_fc = json.loads(fc_path.read_text(encoding="utf-8"))
        except Exception:
            prev_fc = None
    gold_syms = {"XAUUSD", "XAU=", "GOLD"}
    if prev_fc and prev_fc.get("available") and prev_fc.get("paths"):
        if prev_fc.get("symbol") not in gold_syms:
            write_json(DATA / "forecast_btc.json", prev_fc)
            write_json(fc_path, {
                "available": False,
                "symbol": "XAUUSD",
                "reason": "Kronos gold forecast has not been run yet. The previous BTC fan was retired when the panel switched to GOLD SPOT.",
                "asof": now_iso(),
            })
    elif not prev_fc:
        write_json(fc_path, {
            "available": False,
            "symbol": "XAUUSD",
            "reason": "Kronos gold forecast has not been run yet.",
            "asof": now_iso(),
        })

    print("Fetching news...", flush=True)
    stories = []
    for src, url in RSS_FEEDS:
        stories.extend(parse_rss(src, url))
    # de-dupe by normalised title
    seen = set()
    uniq = []
    for s in stories:
        key = re.sub(r"\W+", " ", s["title"].lower()).strip()
        if key in seen or not key:
            continue
        seen.add(key)
        s["related"] = tag_story(s["title"])
        impact = None
        for rel in s["related"]:
            row = lookup.get(rel)
            if row and row.get("chg_pct") is not None:
                impact = {"id": rel, "chg_pct": row["chg_pct"]}
                break
        s["impact"] = impact
        uniq.append(s)
    def tkey(s):
        return s.get("time") or ""
    uniq.sort(key=tkey, reverse=True)
    uniq = uniq[:80]
    news = {"asof": now_iso(), "items": uniq}
    write_json(DATA / "news.json", news)
    log_feed("NEWS", "merged", "rss", len(uniq), now_iso(), True)

    write_json(DATA / "feeds.json", {"asof": now_iso(), "feeds": FEED_LOG})

    # pretty table
    print("\n{:<16} {:<28} {:<12} {:<16} {:<22} {}".format("PANEL", "CALL", "SYMBOL", "VALUE", "TIMESTAMP", "OK"))
    for f in FEED_LOG:
        val = f["value"]
        if isinstance(val, float):
            val_s = f"{val:.4f}"
        else:
            val_s = str(val) if val is not None else "—"
        print("{:<16} {:<28} {:<12} {:<16} {:<22} {} {}".format(
            f["panel"][:16], f["call"][:28], f["symbol"][:12], val_s[:16],
            (f["timestamp"] or "—")[:22], "Y" if f["ok"] else "N", f.get("error") or "",
        ))
    ok_n = sum(1 for f in FEED_LOG if f["ok"])
    print(f"\n{ok_n}/{len(FEED_LOG)} feeds ok  asof {now_iso()}")
    return 0 if ok_n else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
