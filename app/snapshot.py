"""Regenerate snapshot.json from the tracker DB (dashboard feed)."""
import json
import time

from buyers import buyer_leaderboard
from db import connect
from narratives import report
from scoring import leaderboard

if __name__ == "__main__":
    conn = connect()
    stats = {t: conn.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
             for t in ("launches", "migrations", "wallets", "outcomes")}
    snap = {"generated_at": int(time.time()), "stats": stats,
            "devs": leaderboard(conn, 15), "narratives": report(conn),
            "buyers": buyer_leaderboard(conn, min_coins=2, limit=15)}
    with open("../snapshot.json", "w") as f:
        json.dump(snap, f, indent=2)
    print(stats)
