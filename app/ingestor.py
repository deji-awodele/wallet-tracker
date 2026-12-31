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


async def run(max_events: int | None = None) -> dict:
    conn = connect()
    stats = {"launches": 0, "migrations": 0, "reconnects": 0}
    seen = 0
    while True:
        try:
            async with websockets.connect(WS_URL, ping_interval=20, proxy=True) as ws:
                await ws.send(json.dumps({"method": "subscribeNewToken"}))
                await ws.send(json.dumps({"method": "subscribeMigration"}))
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
                    if max_events and seen >= max_events:
                        return stats
        except Exception as e:  # reconnect with backoff
            stats["reconnects"] += 1
            print(f"[ingestor] reconnect ({e})", flush=True)
            if max_events:
                raise
            await asyncio.sleep(min(30, 2 ** min(stats["reconnects"], 5)))


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else None
    print(asyncio.run(run(n)))
