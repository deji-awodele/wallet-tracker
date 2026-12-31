"""Outcome snapshots via DexScreener: price/liquidity at +10m/+1h/+24h/+7d.

Free API, no key: GET /tokens/v1/solana/{mint,mint,...} (max 30, 300/min).
Run periodically (cron); each run fills due horizons for known launches.
"""
import json
import time
import urllib.request

from db import connect

HORIZONS = {"10m": 600, "1h": 3600, "24h": 86400, "7d": 604800}
API = "https://api.dexscreener.com/tokens/v1/solana/"


def fetch(mints: list[str]) -> dict:
    req = urllib.request.Request(API + ",".join(mints),
                                 headers={"User-Agent": "wallet-tracker/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        pairs = json.loads(resp.read())
    best: dict[str, dict] = {}
    for p in pairs or []:
        mint = (p.get("baseToken") or {}).get("address")
        if not mint:
            continue
        liq = (p.get("liquidity") or {}).get("usd") or 0
        if mint not in best or liq > best[mint]["liquidity_usd"]:
            best[mint] = {
                "price_usd": float(p["priceUsd"]) if p.get("priceUsd") else None,
                "liquidity_usd": liq,
                "market_cap_usd": p.get("marketCap") or p.get("fdv"),
                "volume_24h": (p.get("volume") or {}).get("h24"),
            }
    return best


def run(now: int | None = None) -> dict:
    now = now or int(time.time())
    conn = connect()
    stats = {}
    for horizon, secs in HORIZONS.items():
        due = conn.execute(
            """SELECT l.mint FROM launches l
               LEFT JOIN outcomes o ON o.mint=l.mint AND o.horizon=?
               WHERE o.mint IS NULL AND l.created_at <= ? AND l.created_at > ?
               LIMIT 300""",
            (horizon, now - secs, now - secs - 86400 * 2),
        ).fetchall()
        mints = [r["mint"] for r in due]
        done = 0
        for i in range(0, len(mints), 30):
            batch = mints[i:i + 30]
            try:
                data = fetch(batch)
            except Exception as e:
                print(f"[outcomes] fetch failed: {e}", flush=True)
                continue
            for mint in batch:
                d = data.get(mint, {"price_usd": None, "liquidity_usd": 0,
                                    "market_cap_usd": None, "volume_24h": None})
                conn.execute(
                    "INSERT OR IGNORE INTO outcomes VALUES (?,?,?,?,?,?,?)",
                    (mint, horizon, now, d["price_usd"], d["liquidity_usd"],
                     d["market_cap_usd"], d["volume_24h"]),
                )
                done += 1
            conn.commit()
            time.sleep(0.25)  # stay well under 300/min
        stats[horizon] = done
    return stats


if __name__ == "__main__":
    print(run())
