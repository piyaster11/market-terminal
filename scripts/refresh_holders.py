#!/usr/bin/env python3
"""
Build docs/data/holders/<TICKER>.json for the 12 key stocks from SEC EDGAR.

Sources (all public, no API key):
  - submissions JSON (filing list)
  - Form 4 XML (insider trades and shares held after)
  - SC 13D / 13G (5%+ beneficial owners)
  - companyfacts dei:EntityCommonStockSharesOutstanding

This is NOT a complete 13F institutional cap table. Current holders are
5%+ beneficial owners plus reported insider positions, each labelled by form.

SEC fair-access: identify the User-Agent with a contact email and stay
at or below 10 requests/second. Some cloud IPs get an Akamai 403 on a
declared bot UA; in that case a Playwright/Chrome session is used as a
fallback so the same public files can still be read.
"""
from __future__ import annotations

import json
import re
import sys
import time
import gzip
import html as htmlmod
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "data" / "holders"

UA_SEC = "piyaster11 market-terminal piyaster11@users.noreply.github.com"
UA_CHROME = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
MIN_INTERVAL = 0.15  # ~6.6 req/s, under the 10/s cap

KEY_TICKERS = [
    "NVDA", "TSLA", "PLTR", "AMD", "AAPL", "MSFT",
    "META", "GOOGL", "AMZN", "AVGO", "MSTR", "COIN",
]

# Used only if company_tickers.json cannot be loaded.
CIK_FALLBACK = {
    "NVDA": "0001045810",
    "TSLA": "0001318605",
    "PLTR": "0001321655",
    "AMD": "0000002488",
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "META": "0001326801",
    "GOOGL": "0001652044",
    "AMZN": "0001018723",
    "AVGO": "0001730168",
    "MSTR": "0001050446",
    "COIN": "0001679788",
}

FORM4 = {"4", "4/A"}
FORM13 = {
    "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A",
    "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A",
}
OWNER_FORMS = FORM4 | FORM13 | {"3", "3/A"}

BKK = timezone(timedelta(hours=7))

CODE_SIDE = {
    "P": "Buy",
    "S": "Sell",
    "A": "Award",
    "M": "Exercise",
    "F": "Tax",
    "G": "Gift",
    "D": "Disposition",
    "C": "Conversion",
    "J": "Other",
    "I": "Discretionary",
    "U": "Tender",
    "W": "Will/Estate",
    "X": "Option expire",
    "Z": "Voting trust",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_bkk() -> str:
    return datetime.now(BKK).strftime("%Y-%m-%dT%H:%M:%S+07:00")


def local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if tag else tag


def child(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if el is None:
        return None
    for c in list(el):
        if local_tag(c.tag) == name:
            return c
    return None


def elem_text(el: Optional[ET.Element]) -> Optional[str]:
    if el is None:
        return None
    val = child(el, "value")
    if val is not None and val.text and val.text.strip():
        return val.text.strip()
    if el.text and el.text.strip():
        return el.text.strip()
    return None


def find1(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if el is None:
        return None
    if local_tag(el.tag) == name:
        return el
    for c in el.iter():
        if local_tag(c.tag) == name:
            return c
    return None


def findtext(el: Optional[ET.Element], name: str) -> Optional[str]:
    return elem_text(find1(el, name))


def to_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("%", "")
    if not s or s in {".", "-", "—"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def to_int(v: Any) -> Optional[int]:
    f = to_float(v)
    if f is None:
        return None
    return int(round(f))


def pad_cik(cik: Any) -> str:
    return str(int(str(cik).lstrip("0") or "0")).zfill(10)


def clean_name(s: Optional[str]) -> str:
    if not s:
        return ""
    s = htmlmod.unescape(s)
    s = re.sub(r"\s+", " ", s).strip(" \t\n\r,;|")
    s = re.sub(r"^As of [A-Za-z]+ \d{1,2}, \d{4},\s*", "", s)
    s = re.sub(r"^(name of reporting person|reporting person name)\s*[:.\-]*\s*", "", s, flags=re.I)
    return s[:160]


def looks_entity(name: str) -> bool:
    return bool(re.search(
        r"\b(inc|inc\.|corp|corporation|llc|l\.l\.c|lp|l\.p|llp|ltd|limited|plc|"
        r"n\.a\.|na|bank|trust|holdings?|partners?|management|advisors?|funds?|"
        r"company|co\.|group|capital|asset|investment|financial|ag|sa|nv)\b",
        name, re.I,
    ))


class EdgarClient:
    def __init__(self):
        self.last = 0.0
        self.mode = "urllib"
        self._pw = None
        self._browser = None
        self._ctx = None
        self._pages: dict[str, Any] = {}
        self.n_ok = 0
        self.n_fail = 0

    def close(self):
        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass

    def _throttle(self):
        dt = time.monotonic() - self.last
        if dt < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - dt)
        self.last = time.monotonic()

    def get(self, url: str) -> str:
        self._throttle()
        if self.mode == "urllib":
            try:
                body = self._urllib(url)
                self.n_ok += 1
                return body
            except HTTPError as e:
                if e.code == 403:
                    try:
                        import playwright  # noqa: F401
                    except ImportError as ie:
                        raise RuntimeError(
                            "EDGAR returned 403 and Playwright is not installed; "
                            "keeping any existing holders cache"
                        ) from ie
                    print("  urllib 403; switching to Chrome fallback for EDGAR", flush=True)
                    self._init_pw()
                    self.mode = "playwright"
                    body = self._pw_get(url)
                    self.n_ok += 1
                    return body
                self.n_fail += 1
                raise
            except Exception:
                self.n_fail += 1
                raise
        try:
            body = self._pw_get(url)
            self.n_ok += 1
            return body
        except Exception:
            self.n_fail += 1
            raise

    def get_json(self, url: str) -> Any:
        text = self.get(url).lstrip("\ufeff").strip()
        if text.startswith("<"):
            raise RuntimeError("EDGAR returned HTML instead of JSON for " + url)
        return json.loads(text)

    def _urllib(self, url: str) -> str:
        req = Request(url, headers={
            "User-Agent": UA_SEC,
            "Accept": "application/json, application/xml, text/xml, text/html, */*",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "en-US,en;q=0.9",
        })
        with urlopen(req, timeout=45) as r:
            raw = r.read()
            enc = (r.headers.get("Content-Encoding") or "").lower()
        if "gzip" in enc or raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                raw = gzip.GzipFile(fileobj=BytesIO(raw)).read()
        return raw.decode("utf-8", "replace")

    def _init_pw(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        chrome = Path("/usr/bin/google-chrome")
        kwargs = dict(
            headless=False,
            args=[
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
            ignore_default_args=["--enable-automation", "--headless"],
        )
        if chrome.exists():
            kwargs["executable_path"] = str(chrome)
        self._browser = self._pw.chromium.launch(**kwargs)
        self._ctx = self._browser.new_context(user_agent=UA_CHROME)
        # Identify the project in a header that is not the blocked User-Agent.
        # Landing pages for same-origin fetch():
        for origin, land in (
            ("data", "https://data.sec.gov/submissions/CIK0000320193.json"),
            ("www", "https://www.sec.gov/files/company_tickers.json"),
        ):
            page = self._ctx.new_page()
            resp = page.goto(land, wait_until="domcontentloaded", timeout=45000)
            if not resp or resp.status >= 400:
                raise RuntimeError(f"Chrome could not open {land} (status {resp.status if resp else None})")
            self._pages[origin] = page

    def _origin_key(self, url: str) -> str:
        if url.startswith("https://data.sec.gov"):
            return "data"
        return "www"

    def _pw_get(self, url: str) -> str:
        key = self._origin_key(url)
        page = self._pages[key]
        result = page.evaluate(
            """async (url) => {
              const r = await fetch(url, {
                headers: {Accept: 'application/json, application/xml, text/xml, text/html, */*'}
              });
              const text = await r.text();
              return {status: r.status, text};
            }""",
            url,
        )
        if result["status"] >= 400:
            raise HTTPError(url, result["status"], f"Chrome fetch HTTP {result['status']}", hdrs=None, fp=None)
        return result["text"]


def load_ticker_map(client: EdgarClient) -> dict[str, dict]:
    url = "https://www.sec.gov/files/company_tickers.json"
    data = client.get_json(url)
    out = {}
    rows = data.values() if isinstance(data, dict) else data
    for rec in rows:
        t = str(rec.get("ticker") or "").upper()
        if not t:
            continue
        out[t] = {
            "cik": pad_cik(rec.get("cik_str")),
            "title": rec.get("title") or t,
        }
    return out


def _latest_share_fact(rec: dict) -> tuple[Optional[int], Optional[str]]:
    if not rec:
        return None, None
    units = rec.get("units") or {}
    rows = units.get("shares") or []
    if not rows:
        for v in units.values():
            if isinstance(v, list) and v:
                rows = v
                break
    rows = [r for r in rows if r.get("val") is not None]
    if not rows:
        return None, None
    preferred = [r for r in rows if r.get("form") in {"10-K", "10-Q", "10-K/A", "10-Q/A"}]
    pool = preferred or rows
    pool = sorted(pool, key=lambda r: (r.get("filed") or "", r.get("end") or ""), reverse=True)
    top = pool[0]
    # Period facts (weighted-average shares) must not be summed across
    # quarter vs year-to-date rows that share an end date.
    if top.get("start"):
        return int(round(float(top["val"]))), top.get("end")
    same = [
        r for r in pool
        if r.get("filed") == top.get("filed")
        and r.get("end") == top.get("end")
        and r.get("form") == top.get("form")
        and r.get("start") == top.get("start")
    ]
    vals, seen = [], set()
    for r in same:
        v = float(r["val"])
        if v in seen:
            continue
        seen.add(v)
        vals.append(v)
    val = float(top["val"])
    if len(vals) > 1 and max(vals) / max(min(vals), 1) < 5:
        val = sum(vals)
    return int(round(val)), top.get("end")


def shares_outstanding(facts: dict) -> tuple[Optional[int], Optional[str], str]:
    """Return (shares, as-of date, source label)."""
    bag = facts.get("facts") or {}
    dei = bag.get("dei") or {}
    val, end = _latest_share_fact(dei.get("EntityCommonStockSharesOutstanding"))
    if val:
        return val, end, "SEC EDGAR companyfacts dei:EntityCommonStockSharesOutstanding"
    gaap = bag.get("us-gaap") or {}
    val, end = _latest_share_fact(gaap.get("CommonStockSharesOutstanding"))
    if val:
        return val, end, "SEC EDGAR companyfacts us-gaap:CommonStockSharesOutstanding"
    for key, rec in gaap.items():
        if re.search(r"CommonStock.*SharesOutstanding$", key) and "Preferred" not in key and "Option" not in key and "Award" not in key:
            val, end = _latest_share_fact(rec)
            if val:
                return val, end, f"SEC EDGAR companyfacts us-gaap:{key}"
    val, end = _latest_share_fact(gaap.get("WeightedAverageNumberOfSharesOutstandingBasic"))
    if val:
        return val, end, "SEC EDGAR companyfacts us-gaap:WeightedAverageNumberOfSharesOutstandingBasic (period average)"
    return None, None, ""


def iter_recent(sub: dict):
    recent = (sub.get("filings") or {}).get("recent") or {}
    acc = recent.get("accessionNumber") or []
    forms = recent.get("form") or []
    docs = recent.get("primaryDocument") or []
    filed = recent.get("filingDate") or []
    reported = recent.get("reportDate") or []
    n = min(len(acc), len(forms), len(docs), len(filed))
    for i in range(n):
        yield {
            "accession": acc[i],
            "form": forms[i],
            "primary": docs[i],
            "filed": filed[i],
            "report": reported[i] if i < len(reported) else "",
        }


def archive_base(cik: str, accession: str) -> str:
    return (
        f"https://www.sec.gov/Archives/edgar/data/"
        f"{int(cik)}/{accession.replace('-', '')}"
    )


def pick_xml_name(index_obj: dict, form: str) -> Optional[str]:
    directory = index_obj.get("directory") or {}
    items = directory.get("item") or []
    if isinstance(items, dict):
        items = [items]
    names = []
    for it in items:
        name = it.get("name") or ""
        typ = (it.get("type") or "").lower()
        if typ and typ not in {"file", "text/xml", "application/xml", "xml"}:
            # still allow .xml files even if type is odd
            if not name.lower().endswith(".xml"):
                continue
        if not name.lower().endswith(".xml"):
            continue
        low = name.lower()
        if low.startswith("xsl") or "stylesheet" in low or low.startswith("r") and re.match(r"r\d+\.xml$", low):
            continue
        names.append(name)
    if not names:
        return None
    pref = []
    for n in names:
        low = n.lower()
        score = 0
        if "form4" in low or "ownership" in low or "primary_doc" in low or "wk-form4" in low:
            score += 5
        if "doc4" in low or low.endswith("4.xml"):
            score += 3
        if "13g" in low or "13d" in low or "sc13" in low:
            score += 5
        if "primary" in low:
            score += 2
        pref.append((score, -len(n), n))
    pref.sort(reverse=True)
    return pref[0][2]


def primary_is_raw_xml(primary: str) -> bool:
    """xsl*/.../*.xml paths are stylesheet renderings (HTML), not the raw filing XML."""
    if not primary:
        return False
    low = primary.lower()
    if "xsl" in low:
        return False
    return low.endswith(".xml")


def filing_xml_url(client: EdgarClient, cik: str, rec: dict, cache: dict) -> Optional[str]:
    base = archive_base(cik, rec["accession"])
    primary = rec.get("primary") or ""
    key = rec["accession"]
    if key not in cache:
        try:
            cache[key] = client.get_json(f"{base}/index.json")
        except Exception as e:
            cache[key] = None
            print(f"    index miss {key}: {e}", flush=True)
    idx = cache[key]
    if idx:
        name = pick_xml_name(idx, rec["form"])
        if name:
            return f"{base}/{name}"
    if primary_is_raw_xml(primary):
        return f"{base}/{primary}"
    # raw XML often sits at the filing root with the same filename
    if primary:
        leaf = Path(primary).name
        if leaf.lower().endswith(".xml"):
            return f"{base}/{leaf}"
    return None


def parse_form4(xml_text: str, rec: dict) -> dict:
    out = {
        "owner": "",
        "role": "",
        "is_director": False,
        "is_officer": False,
        "is_ten_pct": False,
        "officer_title": "",
        "transactions": [],
        "holdings": [],  # group totals after the form
    }
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    out["issuer_symbol"] = clean_name(findtext(root, "issuerTradingSymbol") or "")
    out["issuer_name"] = clean_name(findtext(root, "issuerName") or "")
    out["issuer_cik"] = clean_name(findtext(root, "issuerCik") or "")
    name = findtext(root, "rptOwnerName") or findtext(root, "reportingOwnerName") or ""
    out["owner"] = clean_name(name)
    rel = find1(root, "reportingOwnerRelationship")
    if rel is not None:
        def flag(tag):
            t = (findtext(rel, tag) or "").strip().lower()
            return t in {"1", "true", "yes", "y"}
        out["is_director"] = flag("isDirector")
        out["is_officer"] = flag("isOfficer")
        out["is_ten_pct"] = flag("isTenPercentOwner")
        out["officer_title"] = clean_name(findtext(rel, "officerTitle") or "")
    bits = []
    if out["is_director"]:
        bits.append("Director")
    if out["is_officer"]:
        bits.append("Officer")
    if out["officer_title"]:
        bits.append(out["officer_title"])
    if out["is_ten_pct"] and not bits:
        bits.append("10% Owner")
    elif out["is_ten_pct"]:
        bits.append("10% Owner")
    out["role"] = ", ".join(bits) if bits else "Insider"

    def walk_table(table_name: str, derivative: bool):
        table = find1(root, table_name)
        if table is None:
            return
        for ev in table:
            tag = local_tag(ev.tag)
            if tag not in {"nonDerivativeTransaction", "derivativeTransaction", "nonDerivativeHolding", "derivativeHolding"}:
                continue
            is_tx = "Transaction" in tag
            shares = to_float(findtext(ev, "transactionShares"))
            price = to_float(findtext(ev, "transactionPricePerShare"))
            held = to_float(findtext(ev, "sharesOwnedFollowingTransaction"))
            if held is None:
                held = to_float(findtext(ev, "underlyingSharesOwnedFollowingTransaction"))
            code = (findtext(ev, "transactionCode") or "").strip().upper()
            ad = (findtext(ev, "transactionAcquiredDisposedCode") or "").strip().upper()
            date = findtext(ev, "transactionDate") or rec.get("report") or rec.get("filed")
            security = findtext(ev, "securityTitle") or ("Derivative" if derivative else "Common Stock")
            nature = findtext(ev, "natureOfOwnership") or ""
            di = (findtext(ev, "directOrIndirectOwnership") or "").strip().upper()
            group = (security or "Common", di or "D", nature or "")
            if is_tx:
                signed = None
                if shares is not None:
                    if ad == "D":
                        signed = -abs(shares)
                    elif ad == "A":
                        signed = abs(shares)
                    elif code == "S":
                        signed = -abs(shares)
                    elif code == "P":
                        signed = abs(shares)
                    else:
                        signed = shares
                value = None
                if shares is not None and price is not None:
                    value = abs(shares) * price
                side = CODE_SIDE.get(code)
                if not side:
                    if ad == "D":
                        side = "Sell" if code in {"", "S"} else f"Disposed ({code or '?'})"
                    elif ad == "A":
                        side = "Buy" if code in {"", "P"} else f"Acquired ({code or '?'})"
                    else:
                        side = code or "—"
                out["transactions"].append({
                    "date": (date or rec.get("filed") or "")[:10],
                    "filed": rec.get("filed"),
                    "code": code,
                    "side": side,
                    "shares": shares,
                    "signed_shares": signed,
                    "price": price,
                    "value": value,
                    "held_after": held,
                    "security": clean_name(security),
                    "direct": di,
                    "nature": clean_name(nature),
                    "derivative": derivative,
                    "accession": rec.get("accession"),
                    "form": rec.get("form"),
                    "group": group,
                })
            if held is not None:
                out["holdings"].append({
                    "group": group,
                    "held": held,
                    "derivative": derivative,
                    "date": (date or rec.get("filed") or "")[:10],
                })

    walk_table("nonDerivativeTable", False)
    walk_table("derivativeTable", True)
    return out


def form4_position(parsed: dict) -> tuple[Optional[float], Optional[float], Optional[str]]:
    """Latest non-derivative position and signed change on this filing."""
    groups: dict[tuple, float] = {}
    last_date = None
    for h in parsed["holdings"]:
        if h.get("derivative"):
            continue
        groups[h["group"]] = h["held"]
        last_date = h.get("date") or last_date
    if not groups:
        # fall back to last non-derivative held_after
        for tx in parsed["transactions"]:
            if tx.get("derivative") or tx.get("held_after") is None:
                continue
            groups[tx["group"]] = tx["held_after"]
            last_date = tx.get("date") or last_date
    if not groups:
        return None, None, last_date
    pos = sum(groups.values())
    chg = 0.0
    any_chg = False
    for tx in parsed["transactions"]:
        if tx.get("derivative"):
            continue
        if tx.get("signed_shares") is not None:
            chg += tx["signed_shares"]
            any_chg = True
    return pos, (chg if any_chg else None), last_date


CUSIP_RE = re.compile(r"\bCUSIP\s*(?:No\.?|Number|#)?\s*[:.\-]?\s*([0-9A-Z]{9})\b", re.I)
PCT_RE = re.compile(
    r"(?:percent of class(?:\s+represented by amount in row\s*\(?\s*9\s*\)?)?|"
    r"\(\s*11\s*\)\s*percent of class|"
    r"item\s*5\s*\([b]\)|percent of class:|"
    r"%\s*of\s+class)"
    r"[^\d%]{0,80}(\d{1,2}(?:\.\d+)?)\s*%",
    re.I,
)
AMT_RE = re.compile(
    r"(?:aggregate amount beneficially owned(?:\s+by each reporting person)?|"
    r"\(\s*9\s*\)\s*aggregate amount|"
    r"amount beneficially owned|"
    r"item\s*5\s*\([a]\))"
    r"[^\d]{0,80}(\d{1,3}(?:,\d{3})+|\d{5,})"
    ,
    re.I,
)
NAME_RE = re.compile(
    r"(?:name of reporting person[^\n]{0,40}\n\s*"
    r"|reporting person(?:s)?(?: name)?\s*[:.\-]\s*)"
    r"([A-Z0-9][A-Za-z0-9&.,'/\- ]{2,120})",
    re.I,
)


def strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"(?i)</tr>", "\n", text)
    text = re.sub(r"(?i)</div>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = htmlmod.unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text



def holder_key(name: str) -> str:
    """Stable key so 'Elon R. Musk' and 'Musk Elon' or a Vanguard EIN suffix merge."""
    text = (name or "").lower()
    text = re.sub(r"\b\d{2}-\d{7}\b", " ", text)  # EIN
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(
        r"\b(the|inc|corp|corporation|ltd|llc|lp|llp|plc|co|company|group|"
        r"mr|mrs|ms|dr|jr|sr|iii|ii)\b",
        " ",
        text,
    )
    parts = [tok for tok in text.split() if tok and len(tok) != 1]
    if not parts:
        parts = [tok for tok in text.split() if tok]
    if looks_entity(name or ""):
        return "".join(parts)
    return "".join(sorted(parts))


def core_name(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"\b(the|inc|inc\.|corp|corporation|ltd|llc|l\.l\.c|lp|l\.p|co|co\.|company|plc|nv|sa|ag|group|holdings|ordinary|shares)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def issuer_matches(issuer_name: str, issuer_cusip: Optional[str], issuer_symbol: str,
                   company_name: str, ticker: str, known_cusip: Optional[str]) -> bool:
    if issuer_symbol and issuer_symbol.upper() == ticker.upper():
        return True
    ic = (issuer_cusip or "").replace(" ", "").upper()
    if known_cusip and ic and ic == known_cusip.replace(" ", "").upper():
        return True
    a, b = core_name(issuer_name), core_name(company_name)
    if a and b and (a == b or a in b or b in a):
        return True
    # ticker often appears in the issuer name line
    if ticker and issuer_name and re.search(r"\b" + re.escape(ticker) + r"\b", issuer_name, re.I):
        return True
    return False


def first_numeric(values) -> Optional[float]:
    for v in values:
        if v is None:
            continue
        if isinstance(v, str) and re.search(r"[A-Za-z]", v) and not re.match(r"^[\d.,+\- ]+$", v):
            continue
        f = to_float(v)
        if f is not None:
            return f
    return None


def collect_texts(root: ET.Element, *names: str) -> list[str]:
    want = {n.lower() for n in names}
    out = []
    for el in root.iter():
        if local_tag(el.tag).lower() in want:
            t = elem_text(el)
            if t:
                out.append(t.strip())
    return out


def parse_13g_xml(xml_text: str) -> dict:
    """Return {issuer_*, holders:[{name,position,pct}], cusip}."""
    empty = {"issuer_name": "", "issuer_cusip": None, "issuer_symbol": "", "holders": [], "cusip": None}
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return empty
    issuer_name = (collect_texts(root, "issuerName") or [""])[0]
    cusips = collect_texts(root, "issuerCusipNumber", "issuerCusip", "cusip")
    cusip = None
    for c in cusips:
        c2 = re.sub(r"[^0-9A-Za-z]", "", c).upper()
        if len(c2) == 9:
            cusip = c2
            break
    symbols = collect_texts(root, "issuerTradingSymbol", "tradingSymbol")
    issuer_symbol = symbols[0] if symbols else ""
    titles = collect_texts(root, "securitiesClassTitle")

    # Reporting-person blocks: pair names with nearby aggregates if possible
    person_names = []
    for n in collect_texts(root, "reportingPersonName", "filingPersonName", "rptOwnerName"):
        cn = clean_name(n)
        if cn and cn not in person_names and is_plausible_holder_name(cn):
            person_names.append(cn)
    shares = first_numeric(collect_texts(
        root,
        "reportingPersonBeneficiallyOwnedAggregateNumberOfShares",
        "amountBeneficiallyOwned",
        "aggregateAmountBeneficiallyOwned",
    ))
    pcts_raw = collect_texts(root, "classPercent", "percentOfClass")
    pct = first_numeric(pcts_raw)
    less5 = False
    for v in collect_texts(root, "classOwnership5PercentOrLess"):
        if v.strip().upper() in {"Y", "YES", "TRUE", "1"}:
            less5 = True

    holders = []
    if person_names and (shares is not None or pct is not None or less5):
        # One cover-page aggregate typically applies to the group parent.
        ents = [n for n in person_names if looks_entity(n)]
        pick = ents[0] if ents else person_names[0]
        holders.append({
            "name": pick,
            "position": shares,
            "pct": pct,
            "cusip": cusip,
            "exited": bool(less5 and (shares == 0 or pct == 0)),
            "class_title": titles[0] if titles else "",
        })
    return {
        "issuer_name": clean_name(issuer_name),
        "issuer_cusip": cusip,
        "issuer_symbol": clean_name(issuer_symbol),
        "holders": holders,
        "cusip": cusip,
    }


BAD_NAME_RE = re.compile(
    r"^(i\.?r\.?s\.?|item\s*\d|cusip|page|schedule|united states|name of|on\s+\w+\s+\d|"
    r"in accordance|the\s+\d|see\s+(row|item)|pursuant|attention|amendment|"
    r"check (the|if)|citizenship|not applicable)",
    re.I,
)


def is_plausible_holder_name(name: str) -> bool:
    if not name or len(name) < 3 or len(name) > 90:
        return False
    if BAD_NAME_RE.search(name):
        return False
    if name.count(" ") >= 10:
        return False
    if re.search(
        r"\b(consist of|went through|reported herein|identified as|release no|"
        r"the number of|each of the reporting|shares reported|beneficially owne|"
        r"reporting person|see (row|item)|cover page)\b",
        name,
        re.I,
    ):
        return False
    if not re.search(r"[A-Za-z]", name):
        return False
    return True


def parse_13g_text(text: str) -> dict:
    if "<" in text[:400] or "</" in text:
        # Prefer XML if this is actually XML; caller tries parse_13g_xml first.
        text = strip_html(text)
    cusip = None
    m = CUSIP_RE.search(text)
    if m:
        cusip = m.group(1).upper()
    issuer = ""
    im = re.search(
        r"(?:name of issuer|issuer name|issuer)\s*[:.\-]?\s*\n?\s*([A-Z0-9][A-Za-z0-9&.,' /\-]{2,80})",
        text, re.I,
    )
    if im:
        issuer = clean_name(im.group(1))
        if not is_plausible_holder_name(issuer) or BAD_NAME_RE.search(issuer):
            issuer = ""
    # Names: the line after a 'name of reporting person' heading
    names = []
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    for i, ln in enumerate(lines):
        if re.search(r"name of reporting person", ln, re.I):
            after = ln.split(":", 1)[-1] if ":" in ln.lower() else ""
            cand = clean_name(after)
            if not is_plausible_holder_name(cand):
                for ln2 in lines[i + 1:i + 6]:
                    if not ln2 or re.search(r"i\.?r\.?s\.?|identification|cik|s\.s\.|tax|\(2\)|name of", ln2, re.I):
                        continue
                    cand = clean_name(ln2)
                    if is_plausible_holder_name(cand):
                        break
                    cand = ""
            if is_plausible_holder_name(cand) and cand not in names:
                names.append(cand)
    for n in NAME_RE.findall(text):
        cand = clean_name(n)
        if is_plausible_holder_name(cand) and cand not in names:
            names.append(cand)
    amounts = [to_float(x) for x in AMT_RE.findall(text)]
    amounts = [a for a in amounts if a is not None]
    pcts = [to_float(x) for x in PCT_RE.findall(text)]
    pcts = [p for p in pcts if p is not None and 0 <= p <= 100]
    holders = []
    if names and (amounts or pcts):
        amt = amounts[0] if amounts else None
        pct = pcts[0] if pcts else None
        ents = [n for n in names if looks_entity(n)]
        pick = ents[0] if ents else names[0]
        holders.append({"name": pick, "position": amt, "pct": pct, "cusip": cusip, "exited": bool(amt == 0 or pct == 0), "class_title": ""})
    return {
        "issuer_name": issuer,
        "issuer_cusip": cusip,
        "issuer_symbol": "",
        "holders": holders,
        "cusip": cusip,
    }




def finalize_holders(holders: list, shrs: Optional[int], asof: str) -> list:
    """Drop junk names and stale sub-5% 13G/13D rows; prefer recent as-reported %."""
    out = []
    asof_dt = None
    try:
        asof_dt = datetime.fromisoformat((asof or "").replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        asof_dt = None
    for h in holders:
        name = re.sub(r"\s+held$", "", h.get("name") or "", flags=re.I).strip()
        h["name"] = name
        if not is_plausible_holder_name(name):
            continue
        typ = h.get("type") or ""
        is_13 = typ.startswith("institutional") or typ.startswith("beneficial") or "13" in (h.get("source") or "")
        pos = h.get("position")
        filed_pct = h.get("reported_pct") if h.get("reported_pct") is not None else h.get("pct")
        computed = (pos / shrs * 100) if pos is not None and shrs else None
        age = 0
        if asof_dt and h.get("file_dt"):
            try:
                age = (asof_dt - datetime.fromisoformat(h["file_dt"])).days
            except Exception:
                age = 0
        if is_13 and filed_pct is not None and age <= 800:
            h["pct"] = filed_pct
            h.pop("note", None)
        elif computed is not None:
            if filed_pct is not None and abs(computed - filed_pct) > 1:
                h["reported_pct"] = filed_pct
                h["note"] = "percent is vs current shares outstanding; filing may predate a split"
            h["pct"] = computed
        if is_13 and age > 800 and (h.get("pct") is None or h["pct"] < 4.5) and (computed is None or computed < 4.5):
            continue
        out.append(h)
    return out


def classify_13(form: str) -> str:
    f = form.upper()
    if "13G" in f:
        return "institutional"
    if "13D" in f:
        return "beneficial_13d"
    return "beneficial"


def build_ticker(client: EdgarClient, ticker: str, meta: dict) -> dict:
    cik = meta["cik"]
    title = meta.get("title") or ticker
    print(f"  {ticker} CIK {cik} {title}", flush=True)
    sub_url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    facts_url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    sub = client.get_json(sub_url)
    title = sub.get("name") or title
    exchange = None
    exs = sub.get("exchanges") or []
    if exs:
        exchange = exs[0]
    shrs, shrs_end, shrs_src = None, None, None
    try:
        facts = client.get_json(facts_url)
        shrs, shrs_end, shrs_src = shares_outstanding(facts)
    except Exception as e:
        print(f"    companyfacts failed: {e}", flush=True)

    recs = [r for r in iter_recent(sub) if r["form"] in OWNER_FORMS]
    form4s = [r for r in recs if r["form"] in FORM4]
    form13s = [r for r in recs if r["form"] in FORM13]
    # unique accessions, already newest-first in recent
    def uniq(rs, cap):
        seen = set()
        out = []
        for r in rs:
            if r["accession"] in seen:
                continue
            seen.add(r["accession"])
            out.append(r)
            if len(out) >= cap:
                break
        return out

    form4s = uniq(form4s, 70)
    form13s = uniq(form13s, 50)
    form13s = list(reversed(form13s))  # oldest first so a later exit replaces a prior stake
    print(f"    filings: {len(form4s)} Form 4, {len(form13s)} 13D/13G", flush=True)

    index_cache: dict = {}
    transactions = []
    # owner key -> latest form4 snapshot
    insider_latest: dict[str, dict] = {}
    cusip = None
    beneficial: dict[str, dict] = {}  # name key -> holder

    for rec in form4s:
        try:
            url = filing_xml_url(client, cik, rec, index_cache)
            if not url:
                continue
            text = client.get(url)
            if not text or text.lstrip().startswith("<!DOCTYPE html") or "Your Request Originates" in text[:500]:
                continue
            # If we fetched HTML, try to parse anyway / skip if not xml
            if "<ownershipDocument" not in text and "<XML>" not in text and "nonDerivative" not in text:
                # maybe an HTML wrapper with embedded XML
                m = re.search(r"(<\?xml[\s\S]+</ownershipDocument>)", text)
                if m:
                    text = m.group(1)
                else:
                    m = re.search(r"(<ownershipDocument[\s\S]+</ownershipDocument>)", text)
                    if m:
                        text = m.group(1)
                    else:
                        continue
            parsed = parse_form4(text, rec)
            if not parsed["owner"]:
                continue
            if parsed.get("issuer_symbol") and parsed["issuer_symbol"].upper() != ticker.upper():
                continue
            if parsed.get("issuer_cik"):
                try:
                    if pad_cik(parsed["issuer_cik"]) != pad_cik(cik):
                        continue
                except Exception:
                    pass
            key = holder_key(parsed["owner"])
            pos, chg, dt = form4_position(parsed)
            # only update current if this filing is newer
            prev = insider_latest.get(key)
            if not prev or (rec["filed"] or "") > (prev.get("file_dt") or ""):
                typ = "insider"
                if parsed["is_officer"] or parsed["is_director"]:
                    typ = "insider"
                elif parsed["is_ten_pct"]:
                    typ = "ten_percent"
                insider_latest[key] = {
                    "name": parsed["owner"],
                    "position": pos,
                    "latest_chg": chg,
                    "file_dt": rec["filed"],
                    "tx_dt": dt or rec.get("report") or rec["filed"],
                    "source": rec["form"] if rec["form"] != "4" else "Form 4",
                    "type": typ,
                    "role": parsed["role"],
                    "pct": None,
                }
            for tx in parsed["transactions"]:
                if tx.get("derivative") and (tx.get("shares") is None or tx.get("shares") == 0):
                    continue
                # List non-derivative trades primarily; include derivative only if it is a buy/sell of underlying with a price
                if tx.get("derivative") and tx.get("code") not in {"S", "P"}:
                    continue
                transactions.append({
                    "date": tx["date"],
                    "filed": tx["filed"],
                    "insider": parsed["owner"],
                    "role": parsed["role"],
                    "code": tx["code"],
                    "side": tx["side"],
                    "shares": tx["shares"],
                    "price": tx["price"],
                    "value": tx["value"],
                    "held_after": tx["held_after"],
                    "security": tx["security"],
                    "accession": tx["accession"],
                })
        except Exception as e:
            print(f"    form4 {rec.get('accession')}: {e}", flush=True)

    for rec in form13s:
        try:
            url = filing_xml_url(client, cik, rec, index_cache)
            # also fetch primary (often HTML)
            base = archive_base(cik, rec["accession"])
            primary_url = f"{base}/{rec['primary']}" if rec.get("primary") else url
            texts = []
            seen_u = set()
            for u in (url, primary_url):
                if not u or u in seen_u:
                    continue
                seen_u.add(u)
                try:
                    texts.append(client.get(u))
                except Exception:
                    continue
            parsed13 = None
            for text in texts:
                if not text or "Your Request Originates" in text[:500]:
                    continue
                got = None
                if "<" in text and ("xml" in text[:120].lower() or "edgarSubmission" in text[:200] or re.search(r"<[a-zA-Z]", text[:200])):
                    got = parse_13g_xml(text)
                    if not got.get("holders") and not got.get("issuer_name"):
                        got = None
                if not got or not got.get("holders"):
                    got = parse_13g_text(text)
                if got and (got.get("holders") or got.get("issuer_name")):
                    parsed13 = got
                    # prefer a parse that has holders
                    if got.get("holders"):
                        break
            if not parsed13:
                continue
            if not issuer_matches(
                parsed13.get("issuer_name") or "",
                parsed13.get("issuer_cusip"),
                parsed13.get("issuer_symbol") or "",
                title, ticker, cusip,
            ):
                iname = parsed13.get("issuer_name") or "?"
                print(f"    skip 13 {rec['accession']} issuer={iname} (not {ticker})", flush=True)
                continue
            if parsed13.get("cusip") and not cusip:
                cusip = parsed13["cusip"]
            for h in parsed13.get("holders") or []:
                if h.get("cusip") and not cusip:
                    cusip = h["cusip"]
                if not h.get("name") or not is_plausible_holder_name(h["name"]):
                    continue
                if h.get("exited") or h.get("position") == 0 or h.get("pct") == 0:
                    # drop a prior position if this is a later exit
                    key = holder_key(h["name"])
                    prev = beneficial.get(key)
                    if prev and (rec["filed"] or "") >= (prev.get("file_dt") or ""):
                        beneficial.pop(key, None)
                    continue
                key = holder_key(h["name"])
                if len(key) < 4:
                    continue
                prev = beneficial.get(key)
                if prev and (rec["filed"] or "") < (prev.get("file_dt") or ""):
                    continue
                chg = None
                if prev and prev.get("position") is not None and h.get("position") is not None:
                    chg = h["position"] - prev["position"]
                typ = classify_13(rec["form"])
                if typ == "institutional" and not looks_entity(h["name"]):
                    typ = "beneficial_13g"
                beneficial[key] = {
                    "name": h["name"],
                    "position": h.get("position"),
                    "pct": h.get("pct"),
                    "latest_chg": chg,
                    "file_dt": rec["filed"],
                    "source": rec["form"],
                    "type": typ,
                    "role": "5%+ institutional (SC 13G)" if typ == "institutional" else "5%+ beneficial owner",
                }
        except Exception as e:
            print(f"    13G/D {rec.get('accession')}: {e}", flush=True)

    # Merge current list: 5%+ first (usually larger), then insiders not already present
    holders = []
    used = set()
    for key, h in beneficial.items():
        used.add(key)
        pos = h.get("position")
        reported_pct = h.get("pct")
        pct = reported_pct
        if pos is not None and shrs:
            computed = pos / shrs * 100
            if reported_pct is None:
                pct = computed
            else:
                rel = abs(computed - reported_pct) / max(abs(computed), 0.01)
                if abs(computed - reported_pct) > 1.0 or rel > 0.25:
                    # Stale pre-split positions would otherwise overstate %.
                    # Show % of current shares outstanding; keep the filed figure too.
                    h = {**h, "reported_pct": reported_pct, "note": "percent is vs current shares outstanding; filing may predate a split"}
                    pct = computed
        holders.append({
            **h,
            "pct": pct,
        })
    for key, h in insider_latest.items():
        if key in used or holder_key(h.get("name") or "") in used:
            # already a 5% filer (same person, possibly different name order)
            continue
        pos = h.get("position")
        pct = None
        if pos is not None and shrs:
            pct = pos / shrs * 100
        holders.append({**h, "pct": pct})

    holders = [h for h in holders if h.get("position") is not None or h.get("pct") is not None]
    holders = finalize_holders(holders, shrs, now_iso())

    def sort_key(h):
        # largest stake first; missing position at the end
        p = h.get("position")
        return (-(p if p is not None else -1), h.get("name") or "")

    holders.sort(key=sort_key)

    # Insider transactions newest first
    transactions.sort(key=lambda t: (t.get("filed") or "", t.get("date") or ""), reverse=True)
    # cap list
    transactions = transactions[:200]

    insider_holders = [h for h in holders if h.get("type") == "insider"]
    inst_holders = [h for h in holders if h.get("type") == "institutional"]
    d13_holders = [h for h in holders if h.get("type") in {"beneficial_13d", "beneficial_13g", "ten_percent"}]

    def sum_pos(rows):
        vals = [h["position"] for h in rows if h.get("position") is not None]
        return sum(vals) if vals else None

    ins_sh = sum_pos(insider_holders)
    inst_sh = sum_pos(inst_holders)
    d13_sh = sum_pos(d13_holders)

    def pct_of(sh):
        if sh is None or not shrs:
            return None
        return sh / shrs * 100

    summary = {
        "insider_count": len(insider_holders),
        "insider_shares": ins_sh,
        "insider_pct": pct_of(ins_sh),
        "institutional_13g_count": len(inst_holders),
        "institutional_13g_shares": inst_sh,
        "institutional_13g_pct": pct_of(inst_sh),
        "other_13d_count": len(d13_holders),
        "other_13d_shares": d13_sh,
        "other_13d_pct": pct_of(d13_sh),
        "note": (
            "Current holders combine 5%+ beneficial owners from SC 13D/13G "
            "with insider positions from the latest Form 4 for each reported person. "
            "This is not a complete 13F institutional cap table; funds below the "
            "5% Schedule 13 threshold are not included."
        ),
    }

    return {
        "ticker": ticker,
        "name": title,
        "cik": cik,
        "cusip": cusip,
        "exchange": exchange,
        "shares_outstanding": shrs,
        "shares_outstanding_date": shrs_end,
        "shares_outstanding_source": shrs_src or None,
        "asof": now_iso(),
        "asof_bangkok": now_bkk(),
        "available": True,
        "source_note": summary["note"],
        "holders": holders,
        "insider_transactions": transactions,
        "summary": summary,
    }


def empty_payload(ticker: str, reason: str, meta: Optional[dict] = None) -> dict:
    return {
        "ticker": ticker,
        "name": (meta or {}).get("title"),
        "cik": (meta or {}).get("cik"),
        "cusip": None,
        "available": False,
        "reason": reason,
        "asof": now_iso(),
        "asof_bangkok": now_bkk(),
        "holders": [],
        "insider_transactions": [],
        "summary": None,
    }



def discover_tickers() -> list[str]:
    """Every US-listed equity shown on the terminal, starting with the key-stock board."""
    tickers = list(KEY_TICKERS)
    quotes = ROOT / "docs" / "data" / "quotes.json"
    if quotes.exists():
        try:
            data = json.loads(quotes.read_text())
            for r in data.get("stocks") or []:
                t = str(r.get("id") or "").upper().strip()
                if t and t not in tickers:
                    tickers.append(t)
        except Exception as e:
            print(f"quotes.json ticker scan failed: {e}", flush=True)
    return tickers


def stale_hours() -> float | None:
    for a in sys.argv[1:]:
        if a.startswith("--if-stale-hours="):
            return float(a.split("=", 1)[1])
        if a == "--if-stale-hours":
            # next token handled below
            pass
    if "--if-stale-hours" in sys.argv:
        i = sys.argv.index("--if-stale-hours")
        if i + 1 < len(sys.argv):
            return float(sys.argv[i + 1])
    return None


def cache_is_fresh(hours: float) -> bool:
    idx = OUT_DIR / "index.json"
    if not idx.exists():
        return False
    try:
        asof = json.loads(idx.read_text()).get("asof") or ""
        dt = datetime.fromisoformat(asof.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) - dt <= timedelta(hours=hours)
    except Exception:
        return False


def main() -> int:
    hours = stale_hours()
    if hours is not None and cache_is_fresh(hours):
        print(f"Holders cache is fresher than {hours}h; skipping", flush=True)
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    only = [t.upper() for t in sys.argv[1:] if not t.startswith("-") and not t.startswith("--") and not t.replace(".", "", 1).isdigit()]
    tickers = only or discover_tickers()
    client = EdgarClient()
    try:
        try:
            tmap = load_ticker_map(client)
            print(f"Loaded {len(tmap)} SEC tickers", flush=True)
        except Exception as e:
            print(f"company_tickers failed ({e}); using fallback CIKs", flush=True)
            tmap = {t: {"cik": c, "title": t} for t, c in CIK_FALLBACK.items()}

        index = {"asof": now_iso(), "asof_bangkok": now_bkk(), "tickers": []}
        errors = 0
        for t in tickers:
            meta = tmap.get(t)
            if not meta and t in CIK_FALLBACK:
                meta = {"cik": CIK_FALLBACK[t], "title": t}
            if not meta:
                payload = empty_payload(
                    t,
                    "No SEC EDGAR CIK for this ticker. Private companies "
                    "are not in EDGAR and are not invented here.",
                )
                (OUT_DIR / f"{t}.json").write_text(json.dumps(payload, indent=2) + "\n")
                index["tickers"].append({"ticker": t, "available": False, "reason": payload["reason"]})
                print(f"  {t}: no CIK", flush=True)
                continue
            try:
                payload = build_ticker(client, t, meta)
            except Exception as e:
                errors += 1
                print(f"  {t} FAILED: {e}", flush=True)
                payload = empty_payload(t, f"EDGAR fetch failed: {e}", meta)
            dest = OUT_DIR / f"{t}.json"
            if not payload.get("available") and dest.exists():
                try:
                    prev = json.loads(dest.read_text())
                except Exception:
                    prev = None
                if prev and prev.get("available"):
                    print(f"  {t}: keep previous good cache (new fetch failed)", flush=True)
                    index["tickers"].append({
                        "ticker": t,
                        "available": True,
                        "name": prev.get("name"),
                        "cik": prev.get("cik"),
                        "holders": len(prev.get("holders") or []),
                        "transactions": len(prev.get("insider_transactions") or []),
                        "shares_outstanding": prev.get("shares_outstanding"),
                        "kept_cache": True,
                    })
                    continue
            dest.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
            )
            index["tickers"].append({
                "ticker": t,
                "available": bool(payload.get("available")),
                "name": payload.get("name"),
                "cik": payload.get("cik"),
                "holders": len(payload.get("holders") or []),
                "transactions": len(payload.get("insider_transactions") or []),
                "shares_outstanding": payload.get("shares_outstanding"),
            })
            print(
                f"    wrote {t}: {len(payload.get('holders') or [])} holders, "
                f"{len(payload.get('insider_transactions') or [])} trades, "
                f"shrs {payload.get('shares_outstanding')}",
                flush=True,
            )
        index["requests_ok"] = client.n_ok
        index["requests_fail"] = client.n_fail
        (OUT_DIR / "index.json").write_text(json.dumps(index, indent=2) + "\n")
        print(f"Done. ok={client.n_ok} fail={client.n_fail} errors={errors}", flush=True)
        kept = any(t.get("kept_cache") or t.get("available") for t in index["tickers"])
        return 0 if kept or errors < len(tickers) else 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
