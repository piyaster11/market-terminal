#!/usr/bin/env python3
"""Bloomberg-style market terminal (Textual). Real public data only. Not investment advice."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import DataTable, Footer, Input, Static
from textual import work

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

AMBER = "#e2b07a"
GREEN = "#8fd68c"
RED = "#dd5a55"
WHITE = "#e6e6e6"


def _load(name: str):
    p = DATA / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _fmt(v, d=2):
    if v is None:
        return "—"
    return f"{v:,.{d}f}"


def _chg(v, d=2):
    if v is None:
        return "—"
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:,.{d}f}"


def _pct(v):
    if v is None:
        return "—"
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:.2f}%"


FALLBACK_TZ = ZoneInfo("Asia/Bangkok")


def _local_tz():
    try:
        tz = datetime.now().astimezone().tzinfo
        if tz is not None:
            return tz
    except Exception:
        pass
    return FALLBACK_TZ


def _now_local() -> datetime:
    return datetime.now(_local_tz())


def _to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_local_tz())


def _tz_abbrev(dt: datetime | None = None) -> str:
    d = dt or _now_local()
    key = getattr(d.tzinfo, "key", None)
    off = d.utcoffset() or timedelta(0)
    hours, rem = divmod(int(off.total_seconds()), 3600)
    if key == "Asia/Bangkok" or (hours == 7 and rem == 0 and key in (None, "ICT")):
        return "BKK"
    name = d.tzname() or ""
    if name and name not in ("UTC", "GMT") and not name.startswith(("GMT", "UTC", "+")):
        return name
    sign = "+" if hours >= 0 else "-"
    mins = abs(rem) // 60
    if mins:
        return f"UTC{sign}{abs(hours):02d}:{mins:02d}"
    return "UTC" if hours == 0 else f"UTC{sign}{abs(hours)}"


def _t(iso):
    if not iso:
        return "—"
    try:
        raw = str(iso).strip()
        if len(raw) >= 5 and raw[-5] in "+-" and raw[-3] != ":":
            raw = raw[:-2] + ":" + raw[-2:]
        d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        return "—"
    d = _to_local(d)
    now = _now_local()
    if d.date() == now.date():
        return d.strftime("%H:%M")
    return d.strftime("%d %b")


def _venue_open(now: datetime, tz_name: str, sessions: list[tuple[str, str]] | None, special: str | None = None) -> tuple[bool, str]:
    tz = ZoneInfo(tz_name)
    local = now.astimezone(tz)
    clock = local.strftime("%H:%M")
    if special == "gold":
        # Sun 18:00 ET – Fri 17:00 ET, daily break 17:00–18:00 ET
        wd, mins = local.weekday(), local.hour * 60 + local.minute  # Mon=0
        # Convert to Sun=0 for the same rules as the site
        wd_sun = (wd + 1) % 7
        if wd_sun == 6:
            return False, clock
        if wd_sun == 0:
            return mins >= 18 * 60, clock
        if wd_sun == 5:
            return mins < 17 * 60, clock
        return mins < 17 * 60 or mins >= 18 * 60, clock
    if local.weekday() >= 5:
        return False, clock
    mins = local.hour * 60 + local.minute
    for a, b in sessions or []:
        ah, am = map(int, a.split(":"))
        bh, bm = map(int, b.split(":"))
        if ah * 60 + am <= mins < bh * 60 + bm:
            return True, clock
    return False, clock


_MARKET_VENUES = [
    ("NY", "America/New_York", [("09:30", "16:00")], None),
    ("London", "Europe/London", [("08:00", "16:30")], None),
    ("Tokyo", "Asia/Tokyo", [("09:00", "11:30"), ("12:30", "15:00")], None),
    ("HK", "Asia/Hong_Kong", [("09:30", "12:00"), ("13:00", "16:00")], None),
    ("SET", "Asia/Bangkok", [("10:00", "12:30"), ("14:00", "16:30")], None),
    ("Gold", "America/New_York", None, "gold"),
]


def _hours_line(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    bits = []
    for name, tz, sessions, special in _MARKET_VENUES:
        open_, clock = _venue_open(now, tz, sessions, special)
        st = "OPEN" if open_ else "CLOSED"
        color = "#8fd68c" if open_ else "#5c5c5c"
        bits.append(f"[#e2b07a]{name}[/] {clock}  [{color}]{st}[/]")
    return "   ".join(bits)


def _style_chg(v: float | None) -> str:
    if v is None or v == 0:
        return WHITE
    return GREEN if v > 0 else RED


class Clock(Static):
    def tick(self) -> None:
        now = _now_local()
        abbr = _tz_abbrev(now)
        self.update(f"DATA SNAPSHOT  ·  {now.strftime('%d %b %Y  ·  %H:%M:%S')} {abbr}")


class QuoteTable(DataTable):
    def on_mount(self) -> None:
        self.cursor_type = "row"
        self.zebra_stripes = False
        self.add_columns("Ticker", "Name", "Last", "Net Chg", "% Chg", "Time")

    def fill(self, rows: list[dict] | None) -> None:
        self.clear()
        if not rows:
            self.add_row("—", "unavailable", "—", "—", "—", "—")
            return
        for r in rows:
            d = r.get("decimals", 2)
            if r.get("status") != "ok" or r.get("last") is None:
                self.add_row(r.get("id", ""), r.get("name", ""), "unavailable", "—", "—", "—")
                continue
            self.add_row(
                r.get("id", ""),
                r.get("name", ""),
                _fmt(r["last"], d),
                _chg(r.get("chg"), d),
                _pct(r.get("chg_pct")),
                _t(r.get("time")),
                key=r.get("id"),
            )


class MarketTerminal(App):
    CSS_PATH = "app.tcss"
    TITLE = "MARKET TERMINAL"
    BINDINGS = [
        Binding("escape", "back_fan", "Esc fan", show=True),
        Binding("q", "quit", "Quit", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.quotes = _load("quotes.json") or {"indices": [], "stocks": []}
        self.macro = _load("macro.json") or {"rows": []}
        self.news = _load("news.json") or {"items": []}
        self.intra = _load("btc_intraday.json") or {"bars": []}
        self.forecast = _load("forecast.json") or {"available": False}
        self.backtest = _load("backtest.json")
        self.mode = "fan"
        self.gp_id = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="topbar"):
            yield Input(placeholder="TICKER GP   Enter ·  Esc returns to the BTC forecast", id="cmd")
            yield Clock(id="snapshot")
        yield Static("  Global Markets   QuickTake   Markets   News   Research   Analytics   Portfolios", id="menubar")
        yield Static(id="hours")
        with Grid(id="board"):
            with Vertical(id="indices", classes="panel"):
                yield Static("[b]▌ GLOBAL EQUITIES[/b]  [#e2b07a]| MAJOR INDICES[/]", classes="ptitle", markup=True)
                yield QuoteTable(id="tbl-indices")
            with Vertical(id="stocks", classes="panel"):
                yield Static("[b]▌ GLOBAL EQUITIES[/b]  [#e2b07a]| KEY STOCKS (US)[/]", classes="ptitle", markup=True)
                yield QuoteTable(id="tbl-stocks")
            with Vertical(id="impact", classes="panel"):
                yield Static("[b]▌ GLOBAL MARKETS[/b]  [#e2b07a]| MARKET IMPACT[/]", classes="ptitle", markup=True)
                yield Static(id="map", expand=True)
            with Vertical(id="macro", classes="panel"):
                yield Static("[b]▌ GLOBAL MACRO[/b]  [#e2b07a]| RATES · FX · COMMODITIES · CRYPTO[/]", classes="ptitle", markup=True)
                yield QuoteTable(id="tbl-macro")
            with Vertical(id="chart", classes="panel"):
                yield Static("[b]▌ MARKET MOVE[/b]  [#e2b07a]| INTRADAY (BTC)[/]", id="chart-title", classes="ptitle", markup=True)
                yield Static(id="plot", expand=True)
            with Vertical(id="stories", classes="panel"):
                yield Static("[b]▌ GLOBAL MARKET THEMES[/b]  [#e2b07a]| TOP STORIES[/]", classes="ptitle", markup=True)
                yield Static(id="stories-list", expand=True)
            with Vertical(id="news", classes="panel"):
                yield Static("[b]▌ LATEST GLOBAL NEWS[/b]  [#e2b07a]& MARKET IMPACT[/]", classes="ptitle", markup=True)
                yield Static(id="news-list", expand=True)
        yield Static(
            f"Not investment advice. Public data only; some figures may be delayed or missing.  Times in {_tz_abbrev()} · stored as UTC.  q to quit.",
            id="footer",
        )

    def on_mount(self) -> None:
        self._paint_quotes()
        self._paint_news()
        self._paint_map()
        self._paint_chart()
        self.set_interval(1, self._tick_clock)
        self.set_interval(5, self.refresh_crypto)
        self.set_interval(30, self.refresh_quotes)
        self.set_interval(120, self.refresh_news)
        self._tick_clock()

    def _tick_clock(self) -> None:
        self.query_one(Clock).tick()
        try:
            self.query_one("#hours", Static).update(_hours_line())
        except Exception:
            pass

    def _paint_quotes(self) -> None:
        self.query_one("#tbl-indices", QuoteTable).fill((self.quotes or {}).get("indices"))
        self.query_one("#tbl-stocks", QuoteTable).fill((self.quotes or {}).get("stocks"))
        self.query_one("#tbl-macro", QuoteTable).fill((self.macro or {}).get("rows"))

    def _paint_news(self) -> None:
        items = (self.news or {}).get("items") or []
        top = items[:10]
        lines = []
        for i, it in enumerate(top, 1):
            lines.append(f"[#e2b07a]{i:2d}.[/] {it.get('title','')}  [#8a8a8a]{_t(it.get('time'))}[/]")
        self.query_one("#stories-list", Static).update("\n".join(lines) or "[#8a8a8a]No headlines.[/]")
        nlines = []
        for it in items[:12]:
            imp = it.get("impact") or {}
            extra = ""
            if imp.get("chg_pct") is not None:
                col = _style_chg(imp["chg_pct"])
                extra = f"  [{col}]{imp.get('id')} {_pct(imp['chg_pct'])}[/]"
            nlines.append(f"[#8a8a8a]{_t(it.get('time'))}  {(it.get('source') or '')[:12]:<12}[/]  {it.get('title','')}{extra}")
        self.query_one("#news-list", Static).update("\n".join(nlines) or "[#8a8a8a]No headlines.[/]")

    def _paint_map(self) -> None:
        eq = (self.quotes or {}).get("map_equity") or {}
        if not eq:
            self.query_one("#map", Static).update("[#8a8a8a]Map data unavailable.[/]")
            return
        # Compact country list rather than a fake raster if shapely is missing
        parts = []
        for iso, rec in sorted(eq.items(), key=lambda kv: -(kv[1].get("chg_pct") or -999)):
            pct = rec.get("chg_pct")
            col = _style_chg(pct)
            parts.append(f"[{col}]{iso} {_pct(pct)}[/]")
        text = "Equity % change by country index\n" + "  ".join(parts)
        try:
            art = self._raster_map(eq)
            if art:
                text = art + "\n" + text
        except Exception:
            pass
        self.query_one("#map", Static).update(text)

    def _raster_map(self, eq: dict) -> str | None:
        try:
            from shapely.geometry import shape, box
        except Exception:
            return None
        geo_path = DATA / "world.geojson"
        if not geo_path.exists():
            return None
        geo = json.loads(geo_path.read_text(encoding="utf-8"))
        # very small raster of half-blocks
        W, H = 54, 16
        lon0, lon1, lat0, lat1 = -170, 190, -55, 75
        grid = [[" " for _ in range(W)] for _ in range(H)]
        color = [["#111111" for _ in range(W)] for _ in range(H)]
        def xy(lon, lat):
            x = int((lon - lon0) / (lon1 - lon0) * (W - 1))
            y = int((lat1 - lat) / (lat1 - lat0) * (H - 1))
            return x, y
        for feat in geo.get("features") or []:
            iso = (feat.get("properties") or {}).get("ADM0_A3")
            rec = eq.get(iso)
            pct = rec.get("chg_pct") if rec else None
            col = "#1a1a1a" if pct is None else ("#8fd68c" if pct >= 0 else "#dd5a55")
            try:
                geom = shape(feat["geometry"])
            except Exception:
                continue
            minx, miny, maxx, maxy = geom.bounds
            x0, y1_ = xy(minx, miny)
            x1, y0_ = xy(maxx, maxy)
            for y in range(max(0, y0_), min(H, y1_ + 1)):
                for x in range(max(0, x0), min(W, x1 + 1)):
                    grid[y][x] = "▀"
                    color[y][x] = col
        lines = []
        for y in range(H):
            run = []
            last = None
            buf = ""
            for x in range(W):
                c = color[y][x]
                ch = grid[y][x]
                if c != last and buf:
                    run.append(f"[{last}]{buf}[/]")
                    buf = ""
                buf += ch
                last = c
            if buf:
                run.append(f"[{last}]{buf}[/]")
            lines.append("".join(run))
        return "\n".join(lines)

    def _paint_chart(self) -> None:
        title = self.query_one("#chart-title", Static)
        plot = self.query_one("#plot", Static)
        if self.mode == "gp" and self.gp_id:
            title.update(f"[b]▌ {self.gp_id}[/b]  [#e2b07a]| GP  2Y DAILY  ·  50 / 200[/]")
            hist = _load(f"history/{self.gp_id}.json")
            if not hist or not hist.get("bars"):
                plot.update(f"[#8a8a8a]History for {self.gp_id} is not cached on this machine.[/]")
                return
            plot.update(self._spark_daily(hist["bars"], with_ma=True))
            return
        if self.mode == "btst":
            title.update("[b]▌ MARKET MOVE[/b]  [#e2b07a]| BTST  50/200 vs BUY & HOLD[/]")
            bt = self.backtest
            if not bt or not bt.get("strategy"):
                plot.update("[#8a8a8a]Backtest unavailable.[/]")
                return
            st, bh = bt["strategy"], bt["buy_hold"]
            sh = f"{st['sharpe']:.2f}" if st.get("sharpe") is not None else "—"
            bsh = f"{bh['sharpe']:.2f}" if bh.get("sharpe") is not None else "—"
            plot.update(
                "Rule: " + str(bt.get("rule")) + "\n"
                + "Fees: " + str(bt.get("fees")) + "\n"
                + "50/200    ret " + _pct(st["total_return"] * 100)
                + "  sharpe " + sh
                + "  maxDD " + _pct(st["max_drawdown"] * 100) + "\n"
                + "Buy&hold  ret " + _pct(bh["total_return"] * 100)
                + "  sharpe " + bsh
                + "  maxDD " + _pct(bh["max_drawdown"] * 100) + "\n"
                + "[#8a8a8a]" + str(bt.get("note") or "") + "[/]"
            )
            return
        title.update("[b]▌ MARKET MOVE[/b]  [#e2b07a]| INTRADAY (BTC)[/]")
        bars = (self.intra or {}).get("bars") or []
        if not bars:
            plot.update("[#8a8a8a]BTC 5-minute bars unavailable.[/]")
            return
        fan = ""
        if self.forecast and self.forecast.get("available") and self.forecast.get("paths"):
            fan = f"\n[#8a8a8a]Kronos fan: {len(self.forecast['paths'])} real paths cached.[/]"
        else:
            reason = (self.forecast or {}).get("reason") or "Kronos fan has not been run."
            fan = f"\n[#8a8a8a]{reason} The fan is omitted rather than estimated.[/]"
        plot.update(self._spark_line([b["c"] for b in bars[-120:]]) + fan)

    def _spark_line(self, xs: list[float], width: int = 56, height: int = 10) -> str:
        if not xs:
            return ""
        lo, hi = min(xs), max(xs)
        span = (hi - lo) or 1.0
        blocks = "▁▂▃▄▅▆▇█"
        # downsample
        step = max(1, len(xs) // width)
        samp = xs[::step][:width]
        cols = []
        for v in samp:
            idx = int((v - lo) / span * (len(blocks) - 1))
            cols.append(blocks[idx])
        last = xs[-1]
        return f"BTC {last:,.0f}\n" + "".join(cols)

    def _spark_daily(self, bars: list[dict], with_ma: bool = False) -> str:
        closes = [b["c"] for b in bars]
        head = f"Last {_fmt(closes[-1])}   bars {len(bars)}"
        if with_ma and len(closes) >= 50:
            ma50 = sum(closes[-50:]) / 50
            head += f"   50d {_fmt(ma50)}"
        if with_ma and len(closes) >= 200:
            ma200 = sum(closes[-200:]) / 200
            head += f"   200d {_fmt(ma200)}"
        return head + "\n" + self._spark_line(closes)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = (event.value or "").strip()
        if not text:
            return
        parts = text.split()
        last = parts[-1].upper()
        if last in {"BTST"}:
            self.mode = "btst"
            self._paint_chart()
            return
        if last in {"GP", "GO", "<GO>"}:
            sym = (parts[0] if len(parts) == 1 else " ".join(parts[:-1])).upper()
            self.mode = "gp"
            self.gp_id = self._alias(sym)
            self._paint_chart()
            return
        self.mode = "gp"
        self.gp_id = self._alias(text.upper())
        self._paint_chart()

    def _alias(self, sym: str) -> str:
        aliases = {
            "BTC": "BTCUSD", "ETH": "ETHUSD", "SOL": "SOLUSD", "XRP": "XRPUSD",
            "SPY": "SPX", "^GSPC": "SPX", "GSPC": "SPX",
            "QQQ": "NDX", "DJI": "INDU", "^DJI": "INDU",
            "GOLD": "GC1", "OIL": "CL1", "WTI": "CL1",
        }
        return aliases.get(sym, sym)

    def action_back_fan(self) -> None:
        self.mode = "fan"
        self.gp_id = None
        self._paint_chart()

    @work(thread=True, exclusive=True, group="crypto")
    def refresh_crypto(self) -> None:
        try:
            import refresh_data as rd
            rows = []
            for crow in rd.CRYPTO:
                q = rd.get_crypto(crow)
                if q:
                    rows.append(rd.row_from_quote(q["id"], q["name"], "CR", q, q["decimals"]))
            if not rows:
                return
            macro = self.macro or {"rows": []}
            by = {r["id"]: r for r in rows}

            def merge():
                new = []
                for r in (macro.get("rows") or []):
                    new.append(by.get(r["id"], r))
                self.macro = {**macro, "rows": new, "asof": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
                self._paint_quotes()
            self.call_from_thread(merge)
        except Exception:
            return

    @work(thread=True, exclusive=True, group="quotes")
    def refresh_quotes(self) -> None:
        # Reloads the cached JSON (written by scripts/refresh_data.py / Actions).
        def load():
            self.quotes = _load("quotes.json") or self.quotes
            self.macro = _load("macro.json") or self.macro
            self.intra = _load("btc_intraday.json") or self.intra
            self.forecast = _load("forecast.json") or self.forecast
            self._paint_quotes()
            self._paint_map()
            if self.mode == "fan":
                self._paint_chart()
        self.call_from_thread(load)

    @work(thread=True, exclusive=True, group="news")
    def refresh_news(self) -> None:
        def load():
            self.news = _load("news.json") or self.news
            self._paint_news()
        self.call_from_thread(load)


if __name__ == "__main__":
    MarketTerminal().run()
