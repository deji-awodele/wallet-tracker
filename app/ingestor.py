"""PumpPortal ingestor: new launches + migrations -> SQLite.

Free tier: subscribeNewToken + subscribeMigration, no API key.
Watchdog: pump.fun does 20-30k creates/day, so silence = dead socket.
"""
import asyncio
import json
import time

import websockets

from db import connect, upsert_launch, upsert_migration

WS_URL = "wss://pumpportal.fun/api/data"
SILENCE_LIMIT = 120  # seconds without any event -> reconnect


def _log(msg: str) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"[{stamp}] [ingestor] {msg}", flush=True)


async def run(max_events: int | None = None) -> dict:
    conn = connect()
    stats = {"launches": 0, "migrations": 0, "reconnects": 0}
    seen = 0
    backoff = 2  # seconds; reset once a connection actually delivers events
    while True:
        try:
            async with websockets.connect(WS_URL, ping_interval=20, proxy=True) as ws:
                await ws.send(json.dumps({"method": "subscribeNewToken"}))
                await ws.send(json.dumps({"method": "subscribeMigration"}))
                _log("connected, subscribed to new tokens + migrations")
                last = time.time()
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=SILENCE_LIMIT)
                    except asyncio.TimeoutError:
                        raise ConnectionError("silence watchdog")
                    last = time.time()
                    try:
                        ev = json.loads(msg)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(ev, dict) or "mint" not in ev:
                        continue
                    ev["_raw"] = msg
                    now = int(time.time())
                    tx_type = ev.get("txType", "")
                    if tx_type == "create":
                        if upsert_launch(conn, ev, now):
                            stats["launches"] += 1
                    elif tx_type in ("migrate", "migration"):
                        if upsert_migration(conn, ev, now):
                            stats["migrations"] += 1
                    seen += 1
                    backoff = 2  # healthy connection: next drop retries fast
                    if max_events and seen >= max_events:
                        return stats
        except Exception as e:  # reconnect with backoff
            stats["reconnects"] += 1
            _log(f"reconnect in {backoff}s ({e})")
            if max_events:
                raise
            await asyncio.sleep(backoff)
            backoff = min(30, backoff * 2)


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else None
    print(asyncio.run(run(n)))
