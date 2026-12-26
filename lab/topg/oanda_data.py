"""
Download XAU_USD 1-minute candles (real bid AND ask) from the OANDA practice API.

Endpoint: GET /v3/instruments/XAU_USD/candles?price=BA&granularity=M1
(max 5000 candles per request; paged forward by time). Only complete candles
are kept. Resumable: re-running continues from the last saved candle.

No API key appears in this code or in any variable: in this environment the
network proxy adds the saved OANDA practice token to requests for
api-fxpractice.oanda.com.

    python lab/topg/oanda_data.py --start 2021-12-01
"""

import argparse
import csv
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "https://api-fxpractice.oanda.com"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "gold_cache", "oanda_xauusd_m1.csv")
COLS = ["time", "bid_o", "bid_h", "bid_l", "bid_c", "ask_o", "ask_h", "ask_l", "ask_c", "volume"]


def get(params: dict) -> dict:
    url = f"{HOST}/v3/instruments/XAU_USD/candles?" + urllib.parse.urlencode(params)
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept-Datetime-Format": "RFC3339"}),
                                        timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                raise SystemExit(f"OANDA refused the request: HTTP {e.code} {e.read()[:200]!r}")
            time.sleep(2 ** attempt)
        except Exception:                      # noqa: BLE001 -- dropped connections
            time.sleep(2 ** attempt)
    raise SystemExit("OANDA did not answer after 6 tries")


def last_saved() -> str | None:
    if not os.path.exists(OUT) or os.path.getsize(OUT) < 100:
        return None
    with open(OUT, "rb") as fh:
        fh.seek(-300, os.SEEK_END)
        return fh.read().decode().strip().splitlines()[-1].split(",")[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2021-12-01")
    ap.add_argument("--end", default=None, help="default: now")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    end = a.end or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    resume = last_saved()
    cursor = resume or f"{a.start}T00:00:00Z"
    new_file = resume is None
    n_total = 0
    with open(OUT, "a", newline="") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(COLS)
        while cursor < end:
            d = get({"price": "BA", "granularity": "M1", "from": cursor, "count": 5000,
                     "includeFirst": "false" if (resume or n_total) else "true"})
            rows = [cd for cd in d.get("candles", []) if cd.get("complete")]
            if not rows:
                # a quiet gap (weekend / holiday): jump ahead 2 days
                nxt = (dt.datetime.fromisoformat(cursor.replace("Z", "+00:00")) + dt.timedelta(days=2))
                if nxt.strftime("%Y-%m-%dT%H:%M:%SZ") >= end:
                    break
                cursor = nxt.strftime("%Y-%m-%dT%H:%M:%SZ")
                continue
            for cd in rows:
                b, k = cd["bid"], cd["ask"]
                w.writerow([cd["time"][:19] + "Z", b["o"], b["h"], b["l"], b["c"],
                            k["o"], k["h"], k["l"], k["c"], cd["volume"]])
            n_total += len(rows)
            cursor = rows[-1]["time"][:19] + "Z"
            print(f"  {n_total:>9,} candles saved, up to {cursor}", flush=True)
            time.sleep(0.15)
    print(f"DONE: {n_total:,} new candles -> {OUT}")


if __name__ == "__main__":
    main()
