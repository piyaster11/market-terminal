#!/usr/bin/env python3
"""Run a real Kronos-small 100-path forecast on BTC 5-minute bars.

Never writes a fake fan. If the model cannot run, forecast.json is marked
available=false with the reason.
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
KRONOS_DIR = ROOT / "Kronos"


def write_forecast(obj: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    dest = DATA / "forecast.json"
    tmp = dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(dest)


def fail(reason: str, **extra) -> int:
    write_forecast({
        "available": False,
        "reason": reason,
        "asof": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **extra,
    })
    print("Kronos unavailable:", reason, file=sys.stderr)
    return 2


def main() -> int:
    intra_path = DATA / "btc_intraday.json"
    if not intra_path.exists():
        return fail("btc_intraday.json is missing. Run scripts/refresh_data.py first.")
    intra = json.loads(intra_path.read_text(encoding="utf-8"))
    bars = intra.get("bars") or []
    if len(bars) < 50:
        return fail(f"Not enough BTC 5-minute bars to run Kronos ({len(bars)}).")

    # Prefer a local clone; otherwise try to import from a sibling checkout.
    if (KRONOS_DIR / "model").is_dir():
        sys.path.insert(0, str(KRONOS_DIR))
    try:
        from model import Kronos, KronosTokenizer, KronosPredictor
    except Exception as e:
        return fail(
            "Could not import Kronos. Clone https://github.com/shiyu-coder/Kronos "
            "into the repo root (folder Kronos/) and install its requirements plus torch.",
            error=str(e)[:400],
        )

    try:
        import pandas as pd
        import torch
    except Exception as e:
        return fail("pandas and torch are required to run Kronos.", error=str(e)[:400])

    device = "cpu"
    if torch.cuda.is_available():
        device = "cuda:0"
    lookback = min(400, len(bars))
    window = bars[-lookback:]
    df = pd.DataFrame({
        "open": [b["o"] for b in window],
        "high": [b["h"] for b in window],
        "low": [b["l"] for b in window],
        "close": [b["c"] for b in window],
        "volume": [b.get("v") or 0 for b in window],
    })
    x_ts = pd.to_datetime([b["t"] for b in window], utc=True)
    last_t = x_ts.iloc[-1].to_pydatetime()
    if last_t.tzinfo is None:
        last_t = last_t.replace(tzinfo=timezone.utc)
    y_ts = pd.to_datetime(
        [last_t + timedelta(minutes=5 * (i + 1)) for i in range(44)], utc=True
    )

    print(f"Loading Kronos-small on {device}  lookback={lookback}  bars_ahead=44", flush=True)
    try:
        tokenizer = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
        model = Kronos.from_pretrained("NeoQuasar/Kronos-small")
        predictor = KronosPredictor(model, tokenizer, device=device, max_context=512)
    except Exception as e:
        traceback.print_exc()
        return fail("Failed to load NeoQuasar/Kronos-small or the tokenizer.", error=str(e)[:400])

    # predict() averages samples, so take 100 separate paths from predict_batch:
    # 50 copies of the same window, sample_count=1, run twice.
    paths = []
    try:
        for batch_i in range(2):
            print(f"predict_batch {batch_i+1}/2 (50 paths)...", flush=True)
            pred_list = predictor.predict_batch(
                df_list=[df] * 50,
                x_timestamp_list=[x_ts] * 50,
                y_timestamp_list=[y_ts] * 50,
                pred_len=44,
                T=1.0,
                top_p=0.9,
                sample_count=1,
                verbose=True,
            )
            for pred_df in pred_list:
                paths.append([float(v) for v in pred_df["close"].tolist()])
    except Exception as e:
        traceback.print_exc()
        return fail("Kronos predict_batch failed. No fan will be drawn.", error=str(e)[:400])

    if len(paths) != 100 or any(len(p) != 44 for p in paths):
        return fail(
            f"Kronos returned an unexpected shape ({len(paths)} paths). No fan will be drawn."
        )

    times = [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in y_ts.to_pydatetime()]
    write_forecast({
        "available": True,
        "model": "NeoQuasar/Kronos-small",
        "tokenizer": "NeoQuasar/Kronos-Tokenizer-base",
        "device": device,
        "lookback": lookback,
        "horizon": 44,
        "interval": "5m",
        "T": 1.0,
        "top_p": 0.9,
        "n_paths": 100,
        "last_close": float(window[-1]["c"]),
        "last_time": window[-1]["t"],
        "times": times,
        "paths": paths,
        "asof": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "100 independently sampled paths. Not investment advice.",
    })
    print(f"Wrote {DATA / 'forecast.json'}  {len(paths)} paths  last_close={window[-1]['c']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(fail("Unexpected Kronos error. See the job log."))
