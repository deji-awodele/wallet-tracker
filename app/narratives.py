"""Narrative tracker: cluster launches by name/symbol tokens.

Narratives show up in launch names before they trend on X: when 20 coins
named after the same meme/animal/event launch in an hour, someone is
coordinating or copying a runner. We measure launch velocity per token
cluster and which clusters graduate — signal before the timeline notices.
X/news confirmation is a later layer; launch flow is the leading indicator.
"""
import re
import time
from collections import Counter, defaultdict

from db import connect

STOP = {"coin", "token", "sol", "pump", "fun", "the", "a", "ai", "inu", "pepe",
        "doge", "cat", "dog", "moon", "based", "official", "new", "baby"}


def tokens(name: str, symbol: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{3,}", f"{name or ''} {symbol or ''}".lower())
    return {w for w in words if w not in STOP}


def report(conn, hours: int = 24, min_launches: int = 3) -> list[dict]:
    since = int(time.time()) - hours * 3600
    rows = conn.execute(
        "SELECT * FROM launches WHERE created_at>=?", (since,)).fetchall()
    clusters: dict[str, list] = defaultdict(list)
    for r in rows:
        for t in tokens(r["name"], r["symbol"]):
            clusters[t].append(r)
    graduated = {r["mint"] for r in conn.execute("SELECT mint FROM migrations")}
    out = []
    for tok, coins in clusters.items():
        if len(coins) < min_launches:
            continue
        devs = {c["dev_wallet"] for c in coins}
        grads = sum(1 for c in coins if c["mint"] in graduated)
        span_h = max(0.01, (max(c["created_at"] for c in coins)
                            - min(c["created_at"] for c in coins)) / 3600)
        out.append({
            "narrative": tok, "launches": len(coins), "unique_devs": len(devs),
            "graduated": grads, "velocity_per_hour": round(len(coins) / span_h, 1),
            "examples": [c["symbol"] for c in coins[:5]],
        })
    return sorted(out, key=lambda x: (x["graduated"], x["launches"]), reverse=True)


if __name__ == "__main__":
    conn = connect()
    for c in report(conn):
        print(c)
    if not report(conn):
        print("no clusters yet (need 3+ launches sharing a name token)")
