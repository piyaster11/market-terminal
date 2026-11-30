/* Market Terminal — real data only. No mock figures. */
(() => {
  const FLAGS = {
    US: "🇺🇸", DE: "🇩🇪", GB: "🇬🇧", JP: "🇯🇵", HK: "🇭🇰", KR: "🇰🇷", CR: "◆",
  };
  const EQUITY = new Set(["NVDA","TSLA","PLTR","AMD","AAPL","MSFT","META","GOOGL","AMZN","AVGO","MSTR","COIN","SPX","CCMP","NDX","INDU","RTY","VIX","DAX","UKX","N225","HSI","KOSPI","SX5E","SPTSX","IBOV","SHCOMP","NIFTY","AS51"]);
  const CRYPTO_SET = new Set(["BTCUSD","ETHUSD","SOLUSD","XRPUSD"]);
  const COMMODITY = new Set(["XAUUSD","GC1","CL1","SI1"]);
  const MACRO_SET = new Set(["USGG10YR","DXY","EURUSD","USDJPY","XAUUSD","GC1","CL1","SI1"]);
  const KEY_HDS = ["NVDA","TSLA","PLTR","AMD","AAPL","MSFT","META","GOOGL","AMZN","AVGO","MSTR","COIN"];
  const PRIVATE_HINT = new Set(["ANTHROPIC","ANTHROPICAI","CLAUDE"]);
  const INDEX_SET = new Set(["SPX","CCMP","NDX","INDU","RTY","VIX","DAX","UKX","N225","HSI","KOSPI","SX5E","SPTSX","IBOV","SHCOMP","NIFTY","AS51"]);
  const FX_SET = new Set(["DXY","EURUSD","USDJPY"]);

  const CRYPTO_LIVE = [
    { id: "BTCUSD", binance: "BTCUSDT", coinbase: "BTC-USD", kraken: "XBTUSD", okx: "BTC-USDT" },
    { id: "ETHUSD", binance: "ETHUSDT", coinbase: "ETH-USD", kraken: "ETHUSD", okx: "ETH-USDT" },
    { id: "SOLUSD", binance: "SOLUSDT", coinbase: "SOL-USD", kraken: "SOLUSD", okx: "SOL-USDT" },
    { id: "XRPUSD", binance: "XRPUSDT", coinbase: "XRP-USD", kraken: "XRPUSD", okx: "XRP-USDT" },
  ];

  const ALIASES = {
    SPX: "SPX", SPY: "SPX", "^GSPC": "SPX", GSPC: "SPX",
    CCMP: "CCMP", "^IXIC": "CCMP", IXIC: "CCMP", COMP: "CCMP",
    NDX: "NDX", "^NDX": "NDX", QQQ: "NDX",
    INDU: "INDU", "^DJI": "INDU", DJI: "INDU", DOW: "INDU",
    RTY: "RTY", "^RUT": "RTY", RUT: "RUT", IWM: "RTY",
    VIX: "VIX", "^VIX": "VIX",
    DAX: "DAX", "^GDAXI": "DAX", GDAXI: "DAX",
    UKX: "UKX", "^FTSE": "UKX", FTSE: "UKX",
    N225: "N225", NKY: "N225", "^N225": "N225",
    HSI: "HSI", "^HSI": "HSI",
    KOSPI: "KOSPI", "^KS11": "KOSPI", KS11: "KOSPI",
    BTC: "BTCUSD", BTCUSD: "BTCUSD", BTCUSDT: "BTCUSD", BITCOIN: "BTCUSD",
    ETH: "ETHUSD", ETHUSD: "ETHUSD", ETHUSDT: "ETHUSD",
    SOL: "SOLUSD", SOLUSD: "SOLUSD", SOLUSDT: "SOLUSD",
    XRP: "XRPUSD", XRPUSD: "XRPUSD", XRPUSDT: "XRPUSD",
    GOLD: "XAUUSD", XAU: "XAUUSD", XAUUSD: "XAUUSD", "XAU=": "XAUUSD", XAUUSDX: "XAUUSD",
    GC: "GC1", GC1: "GC1", "GC=F": "GC1", GOLDFUT: "GC1",
    OIL: "CL1", CL: "CL1", CL1: "CL1", WTI: "CL1", "CL=F": "CL1",
    SILVER: "SI1", SI: "SI1", SI1: "SI1", "SI=F": "SI1",
    DXY: "DXY", "DX-Y.NYB": "DXY",
    EURUSD: "EURUSD", EUR: "EURUSD",
    USDJPY: "USDJPY", JPY: "USDJPY",
    TNX: "USGG10YR", USGG10YR: "USGG10YR", "10Y": "USGG10YR", DGS10: "USGG10YR",
  };

  const state = {
    quotes: null,
    macro: null,
    news: null,
    intra: null,
    forecast: null,
    backtest: null,
    world: null,
    historyIndex: null,
    historyCache: {},
    mapMode: "equity",
    chartMode: "fan", // fan | gp | btst | hds
    chartRange: "1D",
    gpId: null,
    hdsId: null,
    hdsTab: "current",
    holdersCache: {},
    holdersIndex: null,
    hdsOpen: false,
    newsFilter: "all",
    cryptoVenue: null,
    tip: null,
  };

  const $ = (sel) => document.querySelector(sel);

  const FALLBACK_TZ = "Asia/Bangkok";
  const TZ_MODES = ["local", "bkk", "utc"];
  const TZ_FOR_MODE = { bkk: "Asia/Bangkok", utc: "UTC" };

  function detectLocalTz() {
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (tz && typeof tz === "string") return tz;
    } catch (e) { /* fall through */ }
    return FALLBACK_TZ;
  }
  function loadTzMode() {
    try {
      const m = localStorage.getItem("mt-tz-mode");
      if (TZ_MODES.includes(m)) return m;
    } catch (e) { /* private mode */ }
    return "local";
  }
  function saveTzMode(mode) {
    try { localStorage.setItem("mt-tz-mode", mode); } catch (e) { /* ignore */ }
  }
  function activeTimeZone() {
    const mode = state.tzMode || loadTzMode();
    if (mode === "utc") return "UTC";
    if (mode === "bkk") return "Asia/Bangkok";
    return detectLocalTz() || FALLBACK_TZ;
  }
  function zonedParts(date, tz) {
    const fmt = new Intl.DateTimeFormat("en-GB", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      weekday: "short",
      hourCycle: "h23",
    });
    const o = {};
    for (const p of fmt.formatToParts(date)) {
      if (p.type !== "literal") o[p.type] = p.value;
    }
    return o;
  }
  function zoneOffsetLabel(date, tz) {
    try {
      const fmt = new Intl.DateTimeFormat("en-US", {
        timeZone: tz, timeZoneName: "shortOffset", hour: "numeric",
      });
      const name = fmt.formatToParts(date).find((p) => p.type === "timeZoneName");
      if (name && name.value) {
        return name.value.replace("GMT", "UTC").replace("UTC+", "UTC+").replace(/^UTC$/, "UTC+0");
      }
    } catch (e) { /* ignore */ }
    return tz === "UTC" ? "UTC" : "";
  }
  function zoneAbbrev(tz, date) {
    if (tz === "UTC") return "UTC";
    if (tz === "Asia/Bangkok") return "ICT";
    try {
      const name = new Intl.DateTimeFormat("en-US", {
        timeZone: tz, timeZoneName: "short",
      }).formatToParts(date).find((p) => p.type === "timeZoneName");
      if (name && name.value && !/^(GMT|UTC)/.test(name.value)) return name.value;
    } catch (e) { /* ignore */ }
    const off = zoneOffsetLabel(date, tz);
    return off || tz;
  }
  function shortZoneLabel(tz, date) {
    date = date || new Date();
    if (tz === "Asia/Bangkok") return "ICT";
    return zoneAbbrev(tz, date);
  }
  function longZoneLabel(tz, date) {
    date = date || new Date();
    const off = zoneOffsetLabel(date, tz) || "";
    if (tz === "Asia/Bangkok") return off ? `BKK · ICT (${off})` : "BKK · ICT";
    if (tz === "UTC") return "UTC";
    const abbr = zoneAbbrev(tz, date);
    return off && off !== abbr ? `${abbr} (${off})` : abbr;
  }

  function fmtNum(v, d) {
    if (v == null || Number.isNaN(v)) return "—";
    const n = Number(v);
    const abs = Math.abs(n);
    const digits = d != null ? d : (abs >= 1000 ? 2 : abs >= 100 ? 2 : abs >= 1 ? 2 : 4);
    return n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  function fmtChg(v, d) {
    if (v == null || Number.isNaN(v)) return "—";
    const sign = v > 0 ? "+" : v < 0 ? "" : "+";
    return sign + fmtNum(v, d);
  }
  function fmtPct(v) {
    if (v == null || Number.isNaN(v)) return "—";
    const sign = v > 0 ? "+" : v < 0 ? "" : "+";
    return sign + Number(v).toFixed(2) + "%";
  }
  function clsChg(v) {
    if (v == null || Number.isNaN(v) || v === 0) return "";
    return v > 0 ? "up" : "dn";
  }
  function parseIso(s) {
    if (!s) return null;
    if (s instanceof Date) return Number.isNaN(s.getTime()) ? null : s;
    let str = String(s).trim();
    // CNBC sometimes emits offsets as -0500 rather than -05:00
    str = str.replace(/([+-]\d{2})(\d{2})$/, "$1:$2");
    const d = new Date(str);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  function formatInZone(d, opts) {
    opts = opts || {};
    const tz = activeTimeZone();
    const p = zonedParts(d, tz);
    const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    const mon = months[+p.month - 1] || p.month;
    if (opts.clock) {
      return `${p.day} ${mon.toUpperCase()} ${p.year}  ·  ${p.hour}:${p.minute}:${p.second}`;
    }
    if (opts.asof) {
      const z = shortZoneLabel(tz, d);
      return `${+p.day} ${mon} ${p.year} ${p.hour}:${p.minute}:${p.second} ${z}`;
    }
    if (opts.timeOnly) {
      return `${p.hour}:${p.minute}${opts.seconds ? ":" + p.second : ""}`;
    }
    const nowp = zonedParts(opts.now || new Date(), tz);
    if (p.year === nowp.year && p.month === nowp.month && p.day === nowp.day) {
      return `${p.hour}:${p.minute}`;
    }
    return `${+p.day} ${mon}`;
  }
  function fmtTime(iso, now) {
    const d = parseIso(iso);
    if (!d) return "—";
    return formatInZone(d, { now: now });
  }
  function fmtStamp(iso) {
    const d = parseIso(iso);
    if (!d) return "—";
    return formatInZone(d, { asof: true });
  }
  function clockText(d) {
    return formatInZone(d || new Date(), { clock: true });
  }

  state.tzMode = loadTzMode();

  async function loadJSON(path) {
    const r = await fetch(path, { cache: "no-store" });
    if (!r.ok) throw new Error(path + " " + r.status);
    return r.json();
  }

  function tickerCell(id, flag) {
    const fl = FLAGS[flag] ? `<span class="flag">${FLAGS[flag]}</span>` : "";
    return `<td class="ticker">${fl}${id}</td>`;
  }

  function renderTable(el, rows, opts = {}) {
    if (!el) return;
    if (!rows || !rows.length) {
      el.innerHTML = `<div class="empty">No data yet.</div>`;
      return;
    }
    const body = rows.map((r) => {
      const tid = (r.id || "").replace(/"/g, "");
      const trOpen = tid
        ? `<tr data-ticker="${tid}" title="${opts.hdsClick ? "Open holders (HDS)" : ""}">`
        : "<tr>";
      if (r.status !== "ok" || r.last == null) {
        return `${trOpen}
          ${tickerCell(r.id, r.flag)}
          <td class="name">${r.name || ""}</td>
          <td class="num na">unavailable</td>
          <td class="num na">—</td>
          <td class="num na">—</td>
          <td class="time na">—</td>
        </tr>`;
      }
      const d = r.decimals;
      return `${trOpen}
        ${tickerCell(r.id, r.flag)}
        <td class="name">${r.name || ""}</td>
        <td class="num">${fmtNum(r.last, d)}</td>
        <td class="num ${clsChg(r.chg)}">${fmtChg(r.chg, d)}</td>
        <td class="num ${clsChg(r.chg_pct)}">${fmtPct(r.chg_pct)}</td>
        <td class="time">${fmtTime(r.time)}</td>
      </tr>`;
    }).join("");
    el.innerHTML = `<table class="qt">
      <colgroup>
        <col style="width:18%">
        <col style="width:28%">
        <col style="width:16%">
        <col style="width:14%">
        <col style="width:12%">
        <col style="width:12%">
      </colgroup>
      <thead><tr>
        <th>Ticker</th><th>Name</th>
        <th class="num">Last</th><th class="num">Net Chg</th>
        <th class="num">% Chg</th><th class="num">Time</th>
      </tr></thead>
      <tbody>${body}</tbody>
    </table>`;
  }

  function colorForPct(pct) {
    if (pct == null || Number.isNaN(pct)) return "#111111";
    // scale around ±2%
    const t = Math.max(-2, Math.min(2, pct)) / 2; // -1..1
    if (t >= 0) {
      const a = 0.15 + 0.85 * t;
      return `rgba(143,214,140,${a})`;
    }
    const a = 0.15 + 0.85 * (-t);
    return `rgba(221,90,85,${a})`;
  }

  function legendHTML() {
    const stops = [
      ["#8fd68c", "+2.0%"],
      ["#5a9a58", "+1.0%"],
      ["#333333", "+0.0%"],
      ["#8a3a38", "−1.0%"],
      ["#dd5a55", "−2.0%"],
    ];
    return stops.map(([c, l]) => `<div><span class="sw" style="background:${c}"></span>${l}</div>`).join("");
  }

  function mapDataset() {
    if (state.mapMode === "fx") return state.quotes && state.quotes.map_fx;
    if (state.mapMode === "commodity") return null;
    return state.quotes && state.quotes.map_equity;
  }

  function drawMap() {
    const svgEl = $("#world-map");
    const msg = $("#map-msg");
    const foot = $("#map-foot");
    $("#map-legend").innerHTML = legendHTML();
    if (!window.d3 || !state.world) {
      msg.hidden = false;
      msg.textContent = "World map could not be loaded.";
      return;
    }
    if (state.mapMode === "commodity") {
      d3.select(svgEl).selectAll("*").remove();
      msg.hidden = false;
      const rows = (state.macro && state.macro.rows || []).filter((r) => COMMODITY.has(r.id));
      if (!rows.length) {
        msg.textContent = "Commodity Move has no per-country series. See Gold, WTI and Silver in MACRO. Nothing on this map is estimated.";
      } else {
        msg.innerHTML = "Commodity Move is not a country choropleth — those three prices are global. Latest:<br>" +
          rows.map((r) => r.status === "ok"
            ? `${r.id} ${fmtNum(r.last, r.decimals)}  <span class="${clsChg(r.chg_pct)}">${fmtPct(r.chg_pct)}</span>`
            : `${r.id} unavailable`).join("<br>");
      }
      foot.textContent = "Global commodities (see MACRO)";
      return;
    }
    msg.hidden = true;
    const data = mapDataset() || {};
    const w = svgEl.clientWidth || 400;
    const h = svgEl.clientHeight || 200;
    const svg = d3.select(svgEl);
    svg.attr("viewBox", `0 0 ${w} ${h}`);
    svg.selectAll("*").remove();
    const proj = d3.geoEqualEarth().fitExtent([[4, 4], [w - 4, h - 8]], state.world);
    const path = d3.geoPath(proj);
    svg.append("rect").attr("width", w).attr("height", h).attr("fill", "#000");
    const g = svg.append("g");
    g.selectAll("path")
      .data(state.world.features)
      .join("path")
      .attr("d", path)
      .attr("fill", (d) => {
        const iso = d.properties && d.properties.ADM0_A3;
        const rec = data[iso];
        return rec && rec.chg_pct != null ? colorForPct(rec.chg_pct) : "#0d0d0d";
      })
      .attr("stroke", "#000")
      .attr("stroke-width", 0.4)
      .on("mousemove", (ev, d) => showTip(ev, d, data))
      .on("mouseleave", hideTip);
    foot.textContent = state.mapMode === "fx"
      ? "Local currency vs USD (where a public pair is available)"
      : "Country coloured by its equity index % change (previous or current session)";
  }

  function showTip(ev, d, data) {
    hideTip();
    const iso = d.properties && d.properties.ADM0_A3;
    const name = (d.properties && d.properties.NAME) || iso;
    const rec = data[iso];
    const tip = document.createElement("div");
    tip.className = "country-tip";
    tip.textContent = rec && rec.chg_pct != null
      ? `${name}  ${rec.id}  ${fmtPct(rec.chg_pct)}`
      : `${name}  no index in this feed`;
    document.body.appendChild(tip);
    tip.style.left = ev.pageX + 10 + "px";
    tip.style.top = ev.pageY + 10 + "px";
    state.tip = tip;
  }
  function hideTip() {
    if (state.tip) { state.tip.remove(); state.tip = null; }
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function resizeCanvas(canvas) {
    const r = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.floor(r.width * dpr));
    const h = Math.max(1, Math.floor(r.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    return { w, h, dpr, cssW: r.width, cssH: r.height };
  }

  function drawAxes(ctx, plot, xs, ys, dpr, labels) {
    const amber = cssVar("--amber") || "#e2b07a";
    const dim = "#555";
    ctx.save();
    ctx.strokeStyle = "#1a1a1a";
    ctx.lineWidth = 1;
    // horizontal grid
    ctx.font = `${10 * dpr}px IBM Plex Mono, monospace`;
    ctx.fillStyle = dim;
    ctx.textAlign = "left";
    const [x0, x1, y0, y1] = plot;
    const ymin = ys[0], ymax = ys[1];
    for (let i = 0; i < 5; i++) {
      const t = i / 4;
      const y = y0 + (y1 - y0) * (1 - t);
      const v = ymin + (ymax - ymin) * t;
      ctx.beginPath();
      ctx.moveTo(x0, y);
      ctx.lineTo(x1, y);
      ctx.stroke();
      ctx.fillText(fmtNum(v, ymax >= 1000 ? 0 : 2), 2 * dpr, y - 2 * dpr);
    }
    ctx.textAlign = "center";
    ctx.fillStyle = dim;
    labels.forEach((lb) => {
      const x = x0 + (x1 - x0) * lb.t;
      ctx.fillText(lb.text, x, y1 + 12 * dpr);
    });
    ctx.restore();
  }

  function drawLine(ctx, pts, color, width) {
    if (pts.length < 2) return;
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.stroke();
  }

  function fanColors(n) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const h = (i * 37) % 360;
      out.push(`hsla(${h}, 85%, 60%, 0.35)`);
    }
    return out;
  }

  function setChartEmpty(text) {
    const el = $("#chart-empty");
    if (!text) { el.hidden = true; el.textContent = ""; return; }
    el.hidden = false;
    el.textContent = text;
  }

  function drawFanChart() {
    const canvas = $("#plot");
    const { w, h, dpr } = resizeCanvas(canvas);
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);
    const bars = (state.intra && state.intra.bars) || [];
    if (!bars.length) {
      setChartEmpty("Gold spot 5-minute bars are unavailable.");
      return;
    }
    setChartEmpty("");
    // Gold trades ~23h on weekdays with a daily break. Start at the last gap >= 90 minutes.
    const gapMs = 90 * 60 * 1000;
    let sess = 0;
    for (let i = 1; i < bars.length; i++) {
      const a = parseIso(bars[i - 1].t), b = parseIso(bars[i].t);
      if (a && b && b - a >= gapMs) sess = i;
    }
    let hist = bars.slice(sess);
    if (hist.length < 20) hist = bars.slice(-Math.min(bars.length, 276)); // ~23h

    const goldSym = new Set(["XAUUSD", "XAU=", "GOLD"]);
    const fc = state.forecast && state.forecast.available
      && Array.isArray(state.forecast.paths) && state.forecast.paths.length
      && (!state.forecast.symbol || goldSym.has(state.forecast.symbol))
      ? state.forecast : null;
    const paths = fc && Array.isArray(fc.paths) && fc.paths.length ? fc.paths : null;
    const fTimes = fc && fc.times ? fc.times.map(parseIso) : null;
    const nPred = paths ? paths[0].length : 0;

    const t0 = parseIso(hist[0].t).getTime();
    const tHistEnd = parseIso(hist[hist.length - 1].t).getTime();
    const step = 5 * 60 * 1000;
    const tEnd = paths && fTimes && fTimes[fTimes.length - 1]
      ? fTimes[fTimes.length - 1].getTime()
      : tHistEnd + (paths ? nPred * step : 0);

    // Split x: history left ~62%, forecast right ~38% if present
    const padL = 48 * dpr, padR = 8 * dpr, padT = 10 * dpr, padB = 22 * dpr;
    const x0 = padL, x1 = w - padR, y0 = padT, y1 = h - padB;
    const split = paths ? 0.62 : 1;
    const xSplit = x0 + (x1 - x0) * split;

    function xOf(tms, isFc) {
      if (!paths) {
        return x0 + (x1 - x0) * ((tms - t0) / Math.max(tHistEnd - t0, 1));
      }
      if (tms <= tHistEnd) return x0 + (xSplit - x0) * ((tms - t0) / Math.max(tHistEnd - t0, 1));
      return xSplit + (x1 - xSplit) * ((tms - tHistEnd) / Math.max(tEnd - tHistEnd, 1));
    }

    let ymin = Infinity, ymax = -Infinity;
    hist.forEach((b) => { ymin = Math.min(ymin, b.c); ymax = Math.max(ymax, b.c); });
    if (paths) {
      paths.forEach((p) => p.forEach((v) => { if (v != null) { ymin = Math.min(ymin, v); ymax = Math.max(ymax, v); } }));
    }
    const pad = (ymax - ymin) * 0.08 || ymin * 0.01;
    ymin -= pad; ymax += pad;
    function yOf(v) { return y0 + (y1 - y0) * (1 - (v - ymin) / (ymax - ymin)); }

    const labels = [];
    const tz = activeTimeZone();
    const hourWanted = new Set([0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]);
    const stepMs = 15 * 60 * 1000;
    for (let tms = Math.floor(t0 / stepMs) * stepMs; tms <= tHistEnd; tms += stepMs) {
      if (tms < t0) continue;
      const p = zonedParts(new Date(tms), tz);
      if (p.minute === "00" && hourWanted.has(+p.hour)) {
        const frac = (xOf(tms) - x0) / (x1 - x0);
        if (frac >= 0 && frac <= 0.97) {
          labels.push({ t: frac, text: String(p.hour).padStart(2, "0") + ":00" });
        }
      }
    }
    if (paths) labels.push({ t: (xSplit - x0) / (x1 - x0) + 0.02, text: "NEXT" });

    drawAxes(ctx, [x0, x1, y0, y1], [t0, tEnd], [ymin, ymax], dpr, labels);

    const histPts = hist.map((b) => [xOf(parseIso(b.t).getTime()), yOf(b.c)]);
    drawLine(ctx, histPts, "#e6e6e6", 1.4 * dpr);

    if (paths) {
      const colors = fanColors(paths.length);
      const lastX = xOf(tHistEnd);
      const lastY = yOf(hist[hist.length - 1].c);
      paths.forEach((p, i) => {
        const pts = [[lastX, lastY]];
        p.forEach((v, j) => {
          const tms = fTimes && fTimes[j] ? fTimes[j].getTime() : tHistEnd + (j + 1) * step;
          pts.push([xOf(tms), yOf(v)]);
        });
        drawLine(ctx, pts, colors[i], 0.9 * dpr);
      });
    }

    const q = findRow("XAUUSD");
    const lastBar = hist[hist.length - 1];
    const lastPx = (q && q.last != null) ? q.last : (lastBar ? lastBar.c : null);
    const chg = (q && q.chg != null) ? q.chg : null;
    const chgPct = (q && q.chg_pct != null) ? q.chg_pct : null;
    const quote = $("#chart-quote");
    if (lastPx != null) {
      quote.innerHTML = `<div class="sym">GOLD SPOT  XAU/USD</div>
        <div>Last  ${fmtNum(lastPx, 2)}</div>
        <div class="${clsChg(chg)}">Chg  ${fmtChg(chg, 2)}  (${fmtPct(chgPct)})</div>
        <div class="k-tag">${paths ? `KRONOS · ${paths.length} PATHS` : "KRONOS FAN UNAVAILABLE"}</div>`;
    } else {
      quote.innerHTML = "";
    }

    if (!paths) {
      // Don't cover the chart; put the reason in the quote tag only.
      // If forecast object explains why, show a small caption at the bottom.
      const reason = (state.forecast && (state.forecast.reason || state.forecast.error)) ||
        "No Kronos forecast is cached. The fan is omitted rather than estimated.";
      ctx.save();
      ctx.fillStyle = "#8a8a8a";
      ctx.font = `${9 * dpr}px IBM Plex Mono, monospace`;
      ctx.textAlign = "right";
      ctx.fillText(reason.slice(0, 140), x1, y0 + 12 * dpr);
      ctx.restore();
    }
  }

  function drawCandleChart(hist, titleId) {
    const canvas = $("#plot");
    const { w, h, dpr } = resizeCanvas(canvas);
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);
    const bars = hist.bars || [];
    if (bars.length < 5) {
      setChartEmpty("Not enough daily bars to draw this chart.");
      return;
    }
    setChartEmpty("");
    // 50 / 200 SMA
    const closes = bars.map((b) => b.c);
    function sma(n) {
      const out = new Array(bars.length).fill(null);
      let s = 0;
      for (let i = 0; i < bars.length; i++) {
        s += closes[i];
        if (i >= n) s -= closes[i - n];
        if (i >= n - 1) out[i] = s / n;
      }
      return out;
    }
    const ma50 = sma(50);
    const ma200 = sma(200);
    let ymin = Infinity, ymax = -Infinity;
    bars.forEach((b, i) => {
      ymin = Math.min(ymin, b.l, ma50[i] ?? Infinity, ma200[i] ?? Infinity);
      ymax = Math.max(ymax, b.h, ma50[i] ?? -Infinity, ma200[i] ?? -Infinity);
    });
    const padL = 48 * dpr, padR = 8 * dpr, padT = 10 * dpr, padB = 22 * dpr;
    const x0 = padL, x1 = w - padR, y0 = padT, y1 = h - padB;
    const pad = (ymax - ymin) * 0.06 || 1;
    ymin -= pad; ymax += pad;
    const yOf = (v) => y0 + (y1 - y0) * (1 - (v - ymin) / (ymax - ymin));
    const n = bars.length;
    const bw = (x1 - x0) / n;
    const labels = [];
    const tzY = activeTimeZone();
    bars.forEach((b, i) => {
      const d = parseIso(b.t);
      if (!d) return;
      const zp = zonedParts(d, tzY);
      if (zp.month === "01" && +zp.day <= 3) {
        labels.push({ t: (i + 0.5) / n, text: zp.year });
      }
    });
    drawAxes(ctx, [x0, x1, y0, y1], [0, 1], [ymin, ymax], dpr, labels);

    const up = cssVar("--green") || "#8fd68c";
    const dn = cssVar("--red") || "#dd5a55";
    bars.forEach((b, i) => {
      const x = x0 + bw * (i + 0.5);
      const color = b.c >= b.o ? up : dn;
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(1, dpr * 0.8);
      ctx.beginPath();
      ctx.moveTo(x, yOf(b.h));
      ctx.lineTo(x, yOf(b.l));
      ctx.stroke();
      const bodyW = Math.max(1.2 * dpr, bw * 0.6);
      const yC = yOf(Math.max(b.o, b.c));
      const yO = yOf(Math.min(b.o, b.c));
      ctx.fillStyle = color;
      ctx.fillRect(x - bodyW / 2, yC, bodyW, Math.max(1, yO - yC));
    });
    const pts50 = ma50.map((v, i) => v == null ? null : [x0 + bw * (i + 0.5), yOf(v)]).filter(Boolean);
    const pts200 = ma200.map((v, i) => v == null ? null : [x0 + bw * (i + 0.5), yOf(v)]).filter(Boolean);
    drawLine(ctx, pts50, "#e2b07a", 1.2 * dpr);
    drawLine(ctx, pts200, "#6ea0ff", 1.2 * dpr);

    const last = bars[bars.length - 1];
    const prev = bars[bars.length - 2];
    const chg = prev ? last.c - prev.c : null;
    const pct = prev ? chg / prev.c * 100 : null;
    $("#chart-quote").innerHTML = `<div class="sym">${titleId}  GP</div>
      <div>Last  ${fmtNum(last.c, 2)}</div>
      <div class="${clsChg(chg)}">${fmtChg(chg, 2)}  (${fmtPct(pct)})</div>
      <div class="k-tag">50-day  <span style="color:#e2b07a">amber</span>  ·  200-day  <span style="color:#6ea0ff">blue</span></div>`;
  }

  function drawBacktest() {
    const canvas = $("#plot");
    const { w, h, dpr } = resizeCanvas(canvas);
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);
    const bt = state.backtest;
    if (!bt || !bt.strategy || !bt.equity || !bt.equity.length) {
      setChartEmpty((bt && (bt.reason || bt.error)) || "Backtest is unavailable — not enough real BTC daily bars.");
      $("#chart-quote").innerHTML = "";
      return;
    }
    setChartEmpty("");
    const eq = bt.equity;
    const s0 = eq[0].strategy, b0 = eq[0].buy_hold;
    const s = eq.map((e) => e.strategy / s0);
    const b = eq.map((e) => e.buy_hold / b0);
    let ymin = Math.min(...s, ...b), ymax = Math.max(...s, ...b);
    const padL = 48 * dpr, padR = 8 * dpr, padT = 10 * dpr, padB = 22 * dpr;
    const x0 = padL, x1 = w - padR, y0 = padT, y1 = h - padB;
    const pad = (ymax - ymin) * 0.08;
    ymin -= pad; ymax += pad;
    const yOf = (v) => y0 + (y1 - y0) * (1 - (v - ymin) / (ymax - ymin));
    const xOf = (i) => x0 + (x1 - x0) * (i / (eq.length - 1));
    const labels = [];
    const tzY = activeTimeZone();
    eq.forEach((e, i) => {
      const d = parseIso(e.t);
      if (!d) return;
      const zp = zonedParts(d, tzY);
      if (zp.month === "01" && +zp.day <= 8) {
        labels.push({ t: i / (eq.length - 1), text: zp.year });
      }
    });
    drawAxes(ctx, [x0, x1, y0, y1], [0, 1], [ymin, ymax], dpr, labels);
    drawLine(ctx, s.map((v, i) => [xOf(i), yOf(v)]), "#e2b07a", 1.4 * dpr);
    drawLine(ctx, b.map((v, i) => [xOf(i), yOf(v)]), "#8a8a8a", 1.2 * dpr);
    const st = bt.strategy, bh = bt.buy_hold;
    $("#chart-quote").innerHTML = `<div class="sym">BTCUSD  BTST</div>
      <div>50/200  <span class="${clsChg(st.total_return)}">${fmtPct(st.total_return * 100)}</span>
         sharpe ${st.sharpe != null ? st.sharpe.toFixed(2) : "—"}
         dd ${fmtPct(st.max_drawdown * 100)}</div>
      <div>Buy&amp;hold  <span class="${clsChg(bh.total_return)}">${fmtPct(bh.total_return * 100)}</span>
         sharpe ${bh.sharpe != null ? bh.sharpe.toFixed(2) : "—"}
         dd ${fmtPct(bh.max_drawdown * 100)}</div>
      <div class="k-tag">0.1% fees · fill next bar · holdout last 30% · amber=rule, grey=B&amp;H</div>`;
  }

  function redrawChart() {
    if (state.chartMode === "btst" || state.chartRange === "BTST") {
      $("#chart-title").textContent = "MARKET MOVE";
      $("#chart-sub").textContent = "| BTST  50/200 vs BUY & HOLD (BTC)";
      drawBacktest();
      return;
    }
    if (state.chartMode === "gp" && state.gpId) {
      const h = state.historyCache[state.gpId];
      $("#chart-title").textContent = state.gpId;
      $("#chart-sub").textContent = "| GP  2Y DAILY  ·  50 / 200";
      if (!h) {
        setChartEmpty(`History for ${state.gpId} is not cached. Only pre-generated KEY STOCKS, major indices, BTC/ETH/SOL/XRP, GOLD SPOT (XAU/USD) and a few macro symbols can open GP on this static site.`);
        $("#chart-quote").innerHTML = "";
        const canvas = $("#plot");
        const { w, h: hh } = resizeCanvas(canvas);
        canvas.getContext("2d").clearRect(0, 0, w, hh);
        return;
      }
      drawCandleChart(h, state.gpId);
      return;
    }
    $("#chart-title").textContent = "GOLD SPOT";
    $("#chart-sub").textContent = "| XAU/USD  INTRADAY  ·  5M";
    drawFanChart();
  }

  function findRow(id) {
    const pools = [];
    if (state.quotes) {
      pools.push(state.quotes.indices || [], state.quotes.stocks || []);
    }
    if (state.macro) pools.push(state.macro.rows || []);
    for (const p of pools) {
      const r = p.find((x) => x.id === id);
      if (r) return r;
    }
    return null;
  }

  function renderNews() {
    const items = (state.news && state.news.items) || [];
    const filter = state.newsFilter;
    const match = (it) => {
      const rel = it.related || [];
      if (filter === "all") return true;
      if (filter === "equities") return rel.some((x) => EQUITY.has(x));
      if (filter === "crypto") return rel.some((x) => CRYPTO_SET.has(x));
      if (filter === "commodities") return rel.some((x) => COMMODITY.has(x));
      if (filter === "macro") return rel.some((x) => MACRO_SET.has(x) || CRYPTO_SET.has(x) || COMMODITY.has(x));
      return true;
    };
    const filtered = items.filter(match);
    const top = filtered.slice(0, 10);
    const ol = $("#top-stories");
    if (!top.length) {
      ol.innerHTML = `<li class="empty">No headlines in this feed right now.</li>`;
    } else {
      ol.innerHTML = top.map((it, i) => {
        const href = it.url ? `href="${it.url}" target="_blank" rel="noopener"` : "";
        const tag = href ? `<a ${href}>${escapeHtml(it.title)}</a>` : `<span class="t">${escapeHtml(it.title)}</span>`;
        return `<li><span class="n">${i + 1}.</span>${tag}<span class="tm">${fmtTime(it.time)}</span></li>`;
      }).join("");
    }
    const tbl = $("#news-table");
    if (!filtered.length) {
      tbl.innerHTML = `<div class="empty">No headlines matched this filter.</div>`;
      return;
    }
    const rows = filtered.slice(0, 60).map((it) => {
      const href = it.url ? `href="${it.url}" target="_blank" rel="noopener"` : "";
      const hd = href ? `<a ${href}>${escapeHtml(it.title)}</a>` : escapeHtml(it.title);
      let impact = "—";
      if (it.impact && it.impact.chg_pct != null) {
        impact = `<span class="${clsChg(it.impact.chg_pct)}">${it.impact.id} ${fmtPct(it.impact.chg_pct)}</span>`;
      }
      const rel = (it.related || []).slice(0, 4).join(" · ") || "—";
      return `<tr>
        <td class="tm">${fmtTime(it.time)}</td>
        <td class="src">${escapeHtml(it.source || "")}</td>
        <td class="hd">${hd}</td>
        <td>${impact}</td>
        <td class="rel">${escapeHtml(rel)}</td>
      </tr>`;
    }).join("");
    tbl.innerHTML = `<table class="news">
      <thead><tr>
        <th style="width:7%">Time</th>
        <th style="width:14%">Source</th>
        <th>Headline</th>
        <th style="width:14%">Market Impact</th>
        <th style="width:16%">Related</th>
      </tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function applyMacro(rows) {
    renderTable($("#tbl-macro"), rows);
  }

  function renderAll() {
    if (state.quotes) {
      renderTable($("#tbl-indices"), state.quotes.indices);
      renderTable($("#tbl-stocks"), state.quotes.stocks, { hdsClick: true });
    }
    if (state.macro) applyMacro(state.macro.rows);
    renderNews();
    drawMap();
    redrawChart();
    const asof = (state.quotes && state.quotes.asof) || (state.macro && state.macro.asof);
    if (asof) $("#data-asof").textContent = "cached data " + fmtStamp(asof);
    const tzNote = $("#tz-note");
    if (tzNote) tzNote.textContent = "times in " + longZoneLabel(activeTimeZone()) + " · stored as UTC";
  }

  async function loadAll() {
    const jobs = {
      quotes: loadJSON("data/quotes.json"),
      macro: loadJSON("data/macro.json"),
      news: loadJSON("data/news.json"),
      intra: loadJSON("data/gold_intraday.json"),
      forecast: loadJSON("data/forecast.json"),
      backtest: loadJSON("data/backtest.json"),
      world: loadJSON("data/world.geojson"),
      historyIndex: loadJSON("data/history_index.json"),
      holdersIndex: loadJSON("data/holders/index.json"),
    };
    const entries = Object.entries(jobs);
    const results = await Promise.allSettled(entries.map(([, p]) => p));
    results.forEach((r, i) => {
      const key = entries[i][0];
      if (r.status === "fulfilled") state[key] = r.value;
      else {
        console.warn("failed", key, r.reason);
        if (key === "forecast") state.forecast = { available: false, reason: "forecast.json could not be loaded" };
      }
    });
    renderAll();
  }

  function resolveTicker(raw) {
    const t = raw.trim().toUpperCase().replace(/\s+/g, "");
    if (!t) return null;
    if (ALIASES[t]) return ALIASES[t];
    if (/^[A-Z0-9.^]{1,10}$/.test(t) || /^[A-Z]{2,6}=$/.test(t)) return t;
    return t;
  }

  async function openGP(id) {
    state.chartMode = "gp";
    state.gpId = id;
    state.chartRange = "1Y";
    document.querySelectorAll("#chart-tabs button").forEach((b) => {
      b.classList.toggle("is-on", b.dataset.range === "1Y");
    });
    if (!state.historyCache[id]) {
      try {
        const h = await loadJSON("data/history/" + id + ".json");
        state.historyCache[id] = h;
      } catch (e) {
        state.historyCache[id] = null;
      }
    }
    redrawChart();
  }

  function returnToFan() {
    state.chartMode = "fan";
    state.gpId = null;
    state.chartRange = "1D";
    document.querySelectorAll("#chart-tabs button").forEach((b) => {
      b.classList.toggle("is-on", b.dataset.range === "1D");
    });
    redrawChart();
  }


  function fmtShares(v) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    const a = Math.abs(n);
    if (a >= 1e12) return (n / 1e12).toFixed(2).replace(/\.00$/, "") + "T";
    if (a >= 1e9) return (n / 1e9).toFixed(2).replace(/\.00$/, "") + "B";
    if (a >= 1e6) return (n / 1e6).toFixed(2).replace(/\.00$/, "") + "M";
    return Math.round(n).toLocaleString("en-US");
  }
  function fmtPos(v) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    return Math.round(Number(v)).toLocaleString("en-US");
  }
  function fmtFileDt(s) {
    if (!s) return "—";
    const raw = String(s).trim();
    // Date-only SEC filing days stay as calendar dates (not shifted by zone).
    if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
      return raw.slice(5, 7) + "/" + raw.slice(8, 10) + "/" + raw.slice(2, 4);
    }
    const d = parseIso(raw);
    if (d) return formatInZone(d, { asof: true });
    const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return raw;
    return m[2] + "/" + m[3] + "/" + m[1].slice(2);
  }
  function fmtMoney(v) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    const a = Math.abs(n);
    if (a >= 1e9) return (n < 0 ? "-" : "") + "$" + (a / 1e9).toFixed(2) + "B";
    if (a >= 1e6) return (n < 0 ? "-" : "") + "$" + (a / 1e6).toFixed(2) + "M";
    if (a >= 1e3) return (n < 0 ? "-" : "") + "$" + (a / 1e3).toFixed(2) + "K";
    return (n < 0 ? "-" : "") + "$" + a.toFixed(2);
  }
  function fmtPx(v) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    const d = Math.abs(n) >= 100 ? 2 : 4;
    return n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function fmtPlainPct(v) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    return Number(v).toFixed(2);
  }

  function closeHDS() {
    state.hdsOpen = false;
    document.getElementById("app").classList.remove("hds-on");
    const panel = $("#hds");
    if (panel) panel.hidden = true;
    document.querySelectorAll(".menubar .menu-item").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.jump === "board" || b.textContent === "Global Markets");
    });
    const hdsTabBtn = document.querySelector('#chart-tabs button[data-range="HDS"]');
    if (hdsTabBtn) hdsTabBtn.classList.remove("is-on");
  }

  function hdsTickers() {
    const seen = new Set();
    const out = [];
    const add = (t) => {
      const id = String(t || "").toUpperCase().trim();
      if (!id || seen.has(id)) return;
      seen.add(id);
      out.push(id);
    };
    KEY_HDS.forEach(add);
    ((state.quotes && state.quotes.stocks) || []).forEach((r) => add(r.id));
    ((state.holdersIndex && state.holdersIndex.tickers) || []).forEach((x) => add(x.ticker || x));
    return out;
  }
  function isUsEquityTicker(id) {
    const t = (id || "").toUpperCase();
    if (!t) return false;
    if (hdsTickers().includes(t)) return true;
    if ((state.quotes && state.quotes.stocks || []).some((r) => r.id === t)) return true;
    return false;
  }
  function nonSecNote(id) {
    const t = (id || "").toUpperCase();
    if (PRIVATE_HINT.has(t)) {
      return t + " is a private company and has no SEC EDGAR holdings data. Private issuers are not invented here.";
    }
    if (CRYPTO_SET.has(t)) {
      return t + " is a crypto pair, not a US-listed SEC-registered equity, so there is no SEC ownership or Form 4 data.";
    }
    if (COMMODITY.has(t) || t === "USGG10YR") {
      return t + " is a macro or commodity symbol, not a US-listed SEC-registered equity, so there is no SEC ownership or Form 4 data.";
    }
    if (FX_SET.has(t)) {
      return t + " is a currency symbol, not a US-listed SEC-registered equity, so there is no SEC ownership or Form 4 data.";
    }
    if (INDEX_SET.has(t)) {
      return t + " is a market index, not a US-listed SEC-registered equity, so there is no SEC ownership or Form 4 data.";
    }
    return null;
  }
  function defaultHdsTicker() {
    if (state.hdsId && isUsEquityTicker(state.hdsId)) return state.hdsId;
    if (state.gpId && isUsEquityTicker(state.gpId)) return state.gpId;
    const list = hdsTickers();
    return list[0] || "NVDA";
  }
  function renderHdsPicker() {
    const list = hdsTickers();
    const cur = (state.hdsId || defaultHdsTicker() || "").toUpperCase();
    const sel = $("#hds-select");
    const tabs = $("#hds-ticker-tabs");
    if (sel) {
      sel.innerHTML = list.map((t) => {
        const rec = ((state.holdersIndex && state.holdersIndex.tickers) || []).find((x) => (x.ticker || x) === t);
        const name = (rec && rec.name) || "";
        const label = name ? t + " — " + name : t;
        return "<option value=\"" + t + "\"" + (t === cur ? " selected" : "") + ">" + label + "</option>";
      }).join("");
      if (cur && !list.includes(cur)) {
        sel.insertAdjacentHTML("afterbegin", "<option value=\"" + cur + "\" selected>" + cur + "</option>");
      }
    }
    if (tabs) {
      tabs.innerHTML = list.map((t) =>
        "<button type=\"button\" role=\"tab\" data-hds-ticker=\"" + t + "\" class=\"" + (t === cur ? "is-on" : "") + "\" aria-selected=\"" + (t === cur ? "true" : "false") + "\">" + t + "</button>"
      ).join("");
      const on = tabs.querySelector("button.is-on");
      if (on && on.scrollIntoView) on.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" });
    }
  }

  async function openHDS(id) {
    const ticker = (id || defaultHdsTicker() || "NVDA").toUpperCase();
    state.hdsOpen = true;
    state.hdsId = ticker;
    document.getElementById("app").classList.add("hds-on");
    const panel = $("#hds");
    if (panel) panel.hidden = false;
    document.querySelectorAll(".menubar .menu-item").forEach((b) => {
      b.classList.toggle("is-active", b.id === "menu-hds");
    });
    document.querySelectorAll("#chart-tabs button").forEach((b) => {
      b.classList.toggle("is-on", b.dataset.range === "HDS");
    });
    $("#hds-title").textContent = ticker;
    $("#hds-sub").textContent = "| HDS";
    $("#hds-meta").innerHTML = "";
    $("#hds-foot").textContent = "";
    $("#hds-body").innerHTML = '<div class="empty">Loading holders…</div>';
    renderHdsPicker();
    const blocked = nonSecNote(ticker);
    if (blocked) {
      renderHDSError(ticker, blocked);
      return;
    }
    if (!state.holdersCache[ticker]) {
      try {
        state.holdersCache[ticker] = await loadJSON("data/holders/" + ticker + ".json");
      } catch (e) {
        state.holdersCache[ticker] = null;
      }
    }
    renderHDS();
  }

  function renderHDSError(ticker, msg) {
    $("#hds-title").textContent = ticker + "  HDS";
    $("#hds-sub").textContent = "| HOLDERS";
    $("#hds-meta").innerHTML = "";
    $("#hds-body").innerHTML = '<div class="empty">' + msg + "</div>";
    $("#hds-foot").textContent = "Sources: SEC EDGAR only. No estimated or mock holdings.";
    renderHdsPicker();
  }

  function renderHDS() {
    if (!state.hdsOpen) return;
    const ticker = state.hdsId || defaultHdsTicker();
    const d = state.holdersCache[ticker];
    renderHdsPicker();
    if (!d) {
      const listed = hdsTickers().join(", ");
      const note = nonSecNote(ticker);
      renderHDSError(
        ticker,
        note || (ticker + " has no SEC ownership data in the cache. Holders are pre-generated for US-listed equities shown on this terminal (" + listed + "). Other names are not invented.")
      );
      return;
    }
    if (!d.available) {
      renderHDSError(ticker, d.reason || (ticker + " has no usable SEC EDGAR holdings data."));
      return;
    }
    const cusip = d.cusip ? 'CUSIP <span class="cusip">' + d.cusip + "</span>" : "CUSIP —";
    $("#hds-title").textContent = ticker + "  " + (d.name || "");
    $("#hds-sub").textContent = "| " + cusip.replace(/<[^>]+>/g, "");
    const meta = [];
    meta.push('<span class="k">CUSIP</span> <span class="v cusip">' + (d.cusip || "—") + "</span>");
    meta.push('<span class="k">Shrs Out</span> <span class="v">' + fmtShares(d.shares_outstanding) + "</span>");
    if (d.shares_outstanding_date) {
      meta.push('<span class="k">Shrs as of</span> <span class="v">' + fmtFileDt(d.shares_outstanding_date) + "</span>");
    }
    if (d.cik) meta.push('<span class="k">CIK</span> <span class="v">' + d.cik + "</span>");
    if (d.exchange) meta.push('<span class="k">' + d.exchange + "</span>");
    const cached = ((state.holdersIndex && state.holdersIndex.tickers) || []).length || KEY_HDS.length;
    const held = d.summary && d.summary.institutional_13g_pct != null ? fmtPlainPct(d.summary.institutional_13g_pct) : "—";
    meta.push('<span class="k">5%+ inst. % Out</span> <span class="v">' + held + "</span>");
    $("#hds-meta").innerHTML = meta.join("");
    const tab = state.hdsTab || "current";
    document.querySelectorAll("#hds-tabs button").forEach((b) => {
      b.classList.toggle("is-on", b.dataset.hds === tab);
    });
    if (tab === "insiders") renderHdsInsiders(d);
    else if (tab === "summary") renderHdsSummary(d);
    else renderHdsCurrent(d);
    const asof = d.asof ? "as of " + fmtStamp(d.asof) : "";
    $("#hds-foot").textContent = (d.source_note || "") + (asof ? "  ·  " + asof : "");
  }

  function renderHdsCurrent(d) {
    const rows = d.holders || [];
    if (!rows.length) {
      $("#hds-body").innerHTML = '<div class="empty">No current 5%+ beneficial owners or Form 4 insider positions were parsed from the latest filings.</div>';
      return;
    }
    let html = '<table class="hds"><thead><tr>';
    html += "<th></th><th>Holder Name</th><th class=\"num\">Position</th><th class=\"num\">%</th><th class=\"num\">Latest Chg</th><th>File Dt</th><th>Source</th>";
    html += "</tr></thead><tbody>";
    rows.forEach((h, i) => {
      const chg = h.latest_chg;
      let chgCls = "num";
      if (chg != null && chg < 0) chgCls += " dn";
      else if (chg != null && chg > 0) chgCls += " up";
      html += "<tr>";
      html += '<td class="idx">' + (i + 1) + ".</td>";
      html += '<td class="name" title="' + (h.role || "") + '">' + (h.name || "—") + "</td>";
      html += '<td class="num">' + fmtPos(h.position) + "</td>";
      html += '<td class="num">' + fmtPlainPct(h.pct) + "</td>";
      html += '<td class="' + chgCls + '">' + (chg == null ? "—" : fmtChg(chg, 0)) + "</td>";
      html += "<td>" + fmtFileDt(h.file_dt) + "</td>";
      html += '<td class="src">' + (h.source || "—") + (h.type === "insider" && h.role ? " · " + h.role : "") + "</td>";
      html += "</tr>";
    });
    html += "</tbody></table>";
    $("#hds-body").innerHTML = html;
  }

  function renderHdsInsiders(d) {
    const rows = d.insider_transactions || [];
    if (!rows.length) {
      $("#hds-body").innerHTML = '<div class="empty">No Form 4 transactions were parsed for this ticker.</div>';
      return;
    }
    let html = '<table class="hds"><thead><tr>';
    html += "<th>Date</th><th>Insider</th><th>Role</th><th>Type</th><th class=\"num\">Shares</th><th class=\"num\">Price</th><th class=\"num\">Value</th><th class=\"num\">Held After</th>";
    html += "</tr></thead><tbody>";
    rows.forEach((t) => {
      const side = (t.side || t.code || "—");
      const sl = String(side).toLowerCase();
      let sideCls = "";
      if (sl === "sell" || sl === "s" || sl.indexOf("dispos") === 0) sideCls = "side-sell";
      else if (sl === "buy" || sl === "p" || sl.indexOf("acquir") === 0) sideCls = "side-buy";
      html += "<tr>";
      html += "<td>" + fmtFileDt(t.date) + "</td>";
      html += '<td class="name">' + (t.insider || "—") + "</td>";
      html += '<td class="role">' + (t.role || "—") + "</td>";
      html += '<td class="' + sideCls + '">' + side + "</td>";
      html += '<td class="num">' + fmtPos(t.shares) + "</td>";
      html += '<td class="num">' + fmtPx(t.price) + "</td>";
      html += '<td class="num">' + fmtMoney(t.value) + "</td>";
      html += '<td class="num">' + fmtPos(t.held_after) + "</td>";
      html += "</tr>";
    });
    html += "</tbody></table>";
    $("#hds-body").innerHTML = html;
  }

  function renderHdsSummary(d) {
    const s = d.summary || {};
    const card = (lbl, big, sub) =>
      '<div class="hds-card"><div class="lbl">' + lbl + '</div><div class="big">' + big + '</div><div class="sub">' + (sub || "") + "</div></div>";
    let html = '<div class="hds-summary">';
    html += card(
      "INSIDER (Form 4, directors & officers)",
      (s.insider_pct != null ? fmtPlainPct(s.insider_pct) + "%" : "—"),
      (s.insider_count || 0) + " people · " + fmtPos(s.insider_shares) + " shrs"
    );
    html += card(
      "INSTITUTIONAL 5%+ (SC 13G)",
      (s.institutional_13g_pct != null ? fmtPlainPct(s.institutional_13g_pct) + "%" : "—"),
      (s.institutional_13g_count || 0) + " filers · " + fmtPos(s.institutional_13g_shares) + " shrs"
    );
    html += card(
      "OTHER 5%+ (SC 13D)",
      (s.other_13d_pct != null ? fmtPlainPct(s.other_13d_pct) + "%" : "—"),
      (s.other_13d_count || 0) + " filers · " + fmtPos(s.other_13d_shares) + " shrs"
    );
    html += card("SHARES OUTSTANDING", fmtShares(d.shares_outstanding), d.shares_outstanding_date ? "as of " + d.shares_outstanding_date : "EDGAR companyfacts");
    html += "</div>";
    html += '<div class="hds-note">' + (s.note || d.source_note || "") + "</div>";
    $("#hds-body").innerHTML = html;
  }

  function handleCommand(text) {
    const parts = text.trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return;
    const upper = parts.map((p) => p.toUpperCase());
    const hdsAt = upper.indexOf("HDS");
    if (hdsAt >= 0) {
      const rest = parts.filter((_, i) => i !== hdsAt).join(" ");
      const sym = rest ? resolveTicker(rest) : defaultHdsTicker();
      if (sym) openHDS(sym);
      else openHDS("NVDA");
      return;
    }
    if (state.hdsOpen) closeHDS();
    const last = parts[parts.length - 1].toUpperCase();
    if (last === "BTST" || (parts.length === 1 && last === "BTST")) {
      state.chartMode = "btst";
      state.chartRange = "BTST";
      document.querySelectorAll("#chart-tabs button").forEach((b) => {
        b.classList.toggle("is-on", b.dataset.range === "BTST");
      });
      redrawChart();
      return;
    }
    if (last === "GP" || last === "<GO>" || last === "GO") {
      const sym = resolveTicker(parts.slice(0, -1).join(" ") || parts[0]);
      if (sym) openGP(sym);
      return;
    }
    // bare ticker also opens GP
    const sym = resolveTicker(parts.join(" "));
    if (sym) openGP(sym);
  }

  // -------- live crypto --------
  async function fetchLiveCrypto() {
    const venues = [
      async () => {
        const symbols = CRYPTO_LIVE.map((c) => c.binance).join(",");
        // 24hr can take a list? safer one-by-one in parallel
        const rows = await Promise.all(CRYPTO_LIVE.map(async (c) => {
          const r = await fetch("https://api.binance.com/api/v3/ticker/24hr?symbol=" + c.binance);
          if (!r.ok) throw new Error("binance " + r.status);
          const d = await r.json();
          return { id: c.id, last: +d.lastPrice, chg: +d.priceChange, chg_pct: +d.priceChangePercent, time: new Date(+d.closeTime).toISOString(), source: "binance" };
        }));
        return { venue: "binance", rows };
      },
      async () => {
        const rows = await Promise.all(CRYPTO_LIVE.map(async (c) => {
          const r = await fetch("https://api.exchange.coinbase.com/products/" + c.coinbase + "/ticker");
          if (!r.ok) throw new Error("coinbase " + r.status);
          const d = await r.json();
          const s = await fetch("https://api.exchange.coinbase.com/products/" + c.coinbase + "/stats").then((x) => x.ok ? x.json() : null);
          const last = +d.price;
          const prev = s && s.open ? +s.open : null;
          const chg = prev != null ? last - prev : null;
          return { id: c.id, last, chg, chg_pct: prev ? chg / prev * 100 : null, time: d.time || new Date().toISOString(), source: "coinbase" };
        }));
        return { venue: "coinbase", rows };
      },
      async () => {
        const pair = "XBTUSD,ETHUSD,SOLUSD,XRPUSD";
        const r = await fetch("https://api.kraken.com/0/public/Ticker?pair=" + pair);
        if (!r.ok) throw new Error("kraken " + r.status);
        const d = await r.json();
        if (d.error && d.error.length) throw new Error("kraken " + d.error);
        const map = { BTCUSD: ["XXBTZUSD", "XBTUSD"], ETHUSD: ["XETHZUSD", "ETHUSD"], SOLUSD: ["SOLUSD"], XRPUSD: ["XXRPZUSD", "XRPUSD"] };
        const rows = CRYPTO_LIVE.map((c) => {
          const rec = (map[c.id] || []).map((k) => d.result[k]).find(Boolean);
          if (!rec) throw new Error("kraken missing " + c.id);
          const last = +rec.c[0];
          const prev = rec.o ? +rec.o : null;
          const chg = prev != null ? last - prev : null;
          return { id: c.id, last, chg, chg_pct: prev ? chg / prev * 100 : null, time: new Date().toISOString(), source: "kraken" };
        });
        return { venue: "kraken", rows };
      },
      async () => {
        const rows = await Promise.all(CRYPTO_LIVE.map(async (c) => {
          const r = await fetch("https://www.okx.com/api/v5/market/ticker?instId=" + c.okx);
          if (!r.ok) throw new Error("okx " + r.status);
          const d = await r.json();
          const rec = (d.data || [])[0];
          if (!rec) throw new Error("okx empty");
          const last = +rec.last;
          const prev = rec.open24h ? +rec.open24h : null;
          const chg = prev != null ? last - prev : null;
          return { id: c.id, last, chg, chg_pct: prev ? chg / prev * 100 : null, time: new Date(+rec.ts).toISOString(), source: "okx" };
        }));
        return { venue: "okx", rows };
      },
    ];

    // Prefer last working venue, then try in order
    const order = state.cryptoVenue
      ? [venues[["binance","coinbase","kraken","okx"].indexOf(state.cryptoVenue)].bind(null), ...venues]
      : venues;
    // unique
    const tried = new Set();
    for (const fn of order) {
      const name = fn.name;
      if (tried.has(fn)) continue;
      tried.add(fn);
      try {
        const out = await fn();
        state.cryptoVenue = out.venue;
        mergeCrypto(out.rows, out.venue);
        return;
      } catch (e) {
        continue;
      }
    }
    $("#crypto-asof").textContent = "crypto live feed unavailable";
  }

  function mergeCrypto(rows, venue) {
    if (!state.macro || !state.macro.rows) return;
    const by = Object.fromEntries(rows.map((r) => [r.id, r]));
    state.macro.rows = state.macro.rows.map((r) => {
      const n = by[r.id];
      if (!n) return r;
      return { ...r, last: n.last, chg: n.chg, chg_pct: n.chg_pct, time: n.time, status: "ok", source: n.source };
    });
    applyMacro(state.macro.rows);
    $("#crypto-asof").textContent = "crypto live " + venue + " " + formatInZone(new Date(), { timeOnly: true, seconds: true }) + " " + shortZoneLabel(activeTimeZone());
    // BTC stays on the crypto strip only; do not stitch live bitcoin into the gold chart.
    if (state.chartMode === "fan") redrawChart();
  }

  function mergeGoldSpot(q) {
    if (!q || !(q.last > 0)) return;
    if (state.macro && state.macro.rows) {
      state.macro.rows = state.macro.rows.map((r) => {
        if (r.id !== "XAUUSD") return r;
        const prev = r.prev != null ? r.prev : (q.chg != null ? q.last - q.chg : r.last);
        const chg = q.chg != null ? q.chg : (prev != null ? q.last - prev : r.chg);
        const chgPct = q.chg_pct != null ? q.chg_pct : (chg != null && prev ? chg / prev * 100 : r.chg_pct);
        return { ...r, last: q.last, chg, chg_pct: chgPct, prev: prev, time: q.time || r.time, status: "ok", source: q.source || r.source };
      });
      applyMacro(state.macro.rows);
    }
    if (state.intra && state.intra.bars && state.intra.bars.length) {
      const last = state.intra.bars[state.intra.bars.length - 1];
      if (last.c && Math.abs(q.last - last.c) / last.c < 0.01) {
        last.c = q.last;
        if (q.last > last.h) last.h = q.last;
        if (q.last < last.l) last.l = q.last;
      }
    }
    if (state.chartMode === "fan") redrawChart();
  }

  async function fetchLiveGold() {
    const tries = [
      async () => {
        const r = await fetch("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?requestMethod=quick&exthrs=1&noform=1&output=json&symbols=XAU%3D");
        if (!r.ok) throw new Error("cnbc " + r.status);
        const d = await r.json();
        const rec = ((d.FormattedQuoteResult || {}).FormattedQuote || [])[0];
        if (!rec || rec.last == null) throw new Error("cnbc empty");
        const num = (v) => {
          if (v == null || v === "") return null;
          const n = +String(v).replace(/,/g, "");
          return Number.isFinite(n) ? n : null;
        };
        const last = num(rec.last);
        if (!last) throw new Error("cnbc last");
        return { last, chg: num(rec.change), chg_pct: num(rec.change_pct), time: rec.last_time || new Date().toISOString(), source: "CNBC XAU=" };
      },
      async () => {
        const r = await fetch("https://api.coinbase.com/v2/prices/XAU-USD/spot");
        if (!r.ok) throw new Error("coinbase " + r.status);
        const d = await r.json();
        const last = +((d.data || {}).amount);
        if (!last) throw new Error("coinbase empty");
        return { last, chg: null, chg_pct: null, time: new Date().toISOString(), source: "Coinbase XAU-USD spot" };
      },
    ];
    for (const fn of tries) {
      try {
        mergeGoldSpot(await fn());
        return;
      } catch (e) {
        continue;
      }
    }
  }

  // -------- events --------
  $("#cmd-form").addEventListener("submit", (e) => {
    e.preventDefault();
    handleCommand($("#cmd").value);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      $("#cmd").blur();
      if (state.hdsOpen) {
        closeHDS();
        return;
      }
      returnToFan();
    }
    if (e.key === "/" && document.activeElement !== $("#cmd")) {
      e.preventDefault();
      $("#cmd").focus();
    }
  });

  $("#map-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-map]");
    if (!b) return;
    state.mapMode = b.dataset.map;
    $("#map-tabs").querySelectorAll("button").forEach((x) => x.classList.toggle("is-on", x === b));
    drawMap();
  });
  $("#chart-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-range]");
    if (!b) return;
    state.chartRange = b.dataset.range;
    $("#chart-tabs").querySelectorAll("button").forEach((x) => x.classList.toggle("is-on", x === b));
    if (b.dataset.range === "HDS") {
      openHDS(defaultHdsTicker());
      return;
    }
    if (state.hdsOpen) closeHDS();
    if (b.dataset.range === "BTST") {
      state.chartMode = "btst";
      redrawChart();
      return;
    }
    // ranges other than 1D on the fan: if GP not open, just stay on fan (intraday only is 1D).
    // 5D/1M/… for BTC daily if history is cached
    if (state.chartMode === "gp" && state.gpId) {
      redrawChart();
      return;
    }
    if (b.dataset.range === "1D") {
      returnToFan();
      return;
    }
    // longer ranges on the gold panel open GOLD SPOT daily GP (BTC GP still works via BTC GP)
    openGP("XAUUSD");
  });
  $("#news-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-filter]");
    if (!b) return;
    state.newsFilter = b.dataset.filter;
    $("#news-tabs").querySelectorAll("button").forEach((x) => x.classList.toggle("is-on", x === b));
    renderNews();
  });
  document.querySelector(".menubar").addEventListener("click", (e) => {
    if (e.target.id === "menu-hds") {
      openHDS(defaultHdsTicker());
      return;
    }
    if (state.hdsOpen && e.target.closest("button[data-jump]")) closeHDS();
    const b = e.target.closest("button[data-jump]");
    if (b) {
      const t = document.getElementById(b.dataset.jump);
      if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    if (e.target.id === "btn-refresh") loadAll();
  });
  $("#hds-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-hds]");
    if (!b) return;
    state.hdsTab = b.dataset.hds;
    renderHDS();
  });
  $("#hds-select").addEventListener("change", (e) => {
    const t = e.target.value;
    if (t) openHDS(t);
  });
  $("#hds-ticker-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-hds-ticker]");
    if (!b) return;
    openHDS(b.dataset.hdsTicker);
  });
  function tickerFromRow(e, rootSel) {
    const tr = e.target.closest(rootSel + " tr[data-ticker]");
    return tr ? tr.dataset.ticker : null;
  }
  $("#tbl-stocks").addEventListener("click", (e) => {
    const t = tickerFromRow(e, "#tbl-stocks");
    if (t) openHDS(t);
  });
  $("#tbl-indices").addEventListener("click", (e) => {
    const t = tickerFromRow(e, "#tbl-indices");
    if (t) openHDS(t);
  });
  $("#tbl-macro").addEventListener("click", (e) => {
    const t = tickerFromRow(e, "#tbl-macro");
    if (t) openHDS(t);
  });

  window.addEventListener("resize", () => {
    drawMap();
    redrawChart();
  });

  function minutesInZone(date, tz) {
    const p = zonedParts(date, tz);
    return (+p.hour) * 60 + (+p.minute);
  }
  function weekdayInZone(date, tz) {
    const w = zonedParts(date, tz).weekday;
    const map = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };
    return map[w] != null ? map[w] : -1;
  }
  function inSessions(mins, sessions) {
    return sessions.some(([a, b]) => {
      const lo = a.split(":").map(Number);
      const hi = b.split(":").map(Number);
      const x = lo[0] * 60 + lo[1], y = hi[0] * 60 + hi[1];
      return mins >= x && mins < y;
    });
  }
  function goldOpen(date) {
    // Spot / COMEX-style: Sun 18:00 ET through Fri 17:00 ET, with a daily break 17:00–18:00 ET.
    const tz = "America/New_York";
    const wd = weekdayInZone(date, tz);
    const mins = minutesInZone(date, tz);
    if (wd === 6) return false;
    if (wd === 0) return mins >= 18 * 60;
    if (wd === 5) return mins < 17 * 60;
    if (wd >= 1 && wd <= 4) return mins < 17 * 60 || mins >= 18 * 60;
    return false;
  }
  function venueOpen(venue, date) {
    if (venue.special === "gold") return goldOpen(date);
    const wd = weekdayInZone(date, venue.tz);
    if (wd === 0 || wd === 6) return false;
    return inSessions(minutesInZone(date, venue.tz), venue.sessions);
  }
  const MARKET_VENUES = [
    { id: "NY", name: "NY", tz: "America/New_York", sessions: [["09:30", "16:00"]] },
    { id: "LDN", name: "London", tz: "Europe/London", sessions: [["08:00", "16:30"]] },
    { id: "TYO", name: "Tokyo", tz: "Asia/Tokyo", sessions: [["09:00", "11:30"], ["12:30", "15:00"]] },
    { id: "HK", name: "HK", tz: "Asia/Hong_Kong", sessions: [["09:30", "12:00"], ["13:00", "16:00"]] },
    { id: "SET", name: "SET", tz: "Asia/Bangkok", sessions: [["10:00", "12:30"], ["14:00", "16:30"]] },
    { id: "XAU", name: "Gold", tz: "America/New_York", special: "gold" },
  ];
  function renderHoursStrip() {
    const el = $("#hours-strip");
    if (!el) return;
    const now = new Date();
    el.innerHTML = MARKET_VENUES.map((v) => {
      const open = venueOpen(v, now);
      const p = zonedParts(now, v.tz);
      const tm = p.hour + ":" + p.minute;
      return `<span class="h ${open ? "open" : "closed"}"><span class="nm">${v.name}</span><span class="tm">${tm}</span><span class="st">${open ? "OPEN" : "CLOSED"}</span></span>`;
    }).join("");
  }
  function syncTzToggle() {
    const mode = state.tzMode || "local";
    document.querySelectorAll("#tz-toggle button").forEach((b) => {
      b.classList.toggle("is-on", b.dataset.tz === mode);
    });
  }
  function applyTzMode(mode) {
    if (!TZ_MODES.includes(mode)) mode = "local";
    state.tzMode = mode;
    saveTzMode(mode);
    syncTzToggle();
    tickClock();
    renderAll();
    if (state.hdsOpen && state.hdsId) {
      const cached = state.holdersCache[state.hdsId];
      if (cached) {
        // re-paint foot/asof via existing renderer
        try { openHDS(state.hdsId); } catch (e) { /* already open */ }
      }
    }
  }

  function tickClock() {
    $("#clock").textContent = clockText(new Date());
    const zl = $("#clock-zone");
    if (zl) zl.textContent = longZoneLabel(activeTimeZone());
    renderHoursStrip();
  }
  tickClock();
  setInterval(tickClock, 1000);

  const tzToggle = $("#tz-toggle");
  if (tzToggle) {
    tzToggle.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-tz]");
      if (b) applyTzMode(b.dataset.tz);
    });
  }
  syncTzToggle();

  loadAll().then(() => {
    fetchLiveCrypto();
    setInterval(fetchLiveCrypto, 5000);
    fetchLiveGold();
    setInterval(fetchLiveGold, 30000);
  });
})();
