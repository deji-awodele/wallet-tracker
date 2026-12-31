"""Caller audit ledger: record calls from alpha channels, score outcomes.

Intake: daily Telegram scan (agent) or manual add. Scoring reuses DexScreener
outcomes at +10m/+1h/+24h from call time. After 30 days: does any caller
have edge, with receipts?
"""
import sys
import time

from db import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,
    mint TEXT NOT NULL,
    called_at INTEGER NOT NULL,
    entry_mcap_usd REAL,
    note TEXT,
    UNIQUE(channel, mint, called_at)
);
"""


def ensure(conn):
    conn.executescript(SCHEMA)


def add_call(conn, channel: str, mint: str, called_at: int | None = None,
             entry_mcap_usd: float | None = None, note: str = "") -> bool:
    ensure(conn)
    cur = conn.execute(
        "INSERT OR IGNORE INTO calls (channel, mint, called_at, entry_mcap_usd, note) "
        "VALUES (?,?,?,?,?)",
        (channel, mint, called_at or int(time.time()), entry_mcap_usd, note))
    conn.commit()
    return cur.rowcount > 0


def scorecard(conn) -> list[dict]:
    ensure(conn)
    rows = conn.execute("""
        SELECT c.channel, COUNT(*) calls,
               AVG(CASE WHEN o1.market_cap_usd > c.entry_mcap_usd THEN 1.0 ELSE 0 END) win_1h,
               AVG(CASE WHEN c.entry_mcap_usd>0
                        THEN o1.market_cap_usd/c.entry_mcap_usd END) mult_1h,
               AVG(CASE WHEN c.entry_mcap_usd>0
                        THEN o24.market_cap_usd/c.entry_mcap_usd END) mult_24h
        FROM calls c
        LEFT JOIN outcomes o1 ON o1.mint=c.mint AND o1.horizon='1h'
        LEFT JOIN outcomes o24 ON o24.mint=c.mint AND o24.horizon='24h'
        GROUP BY c.channel""").fetchall()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    conn = connect()
    if len(sys.argv) > 3 and sys.argv[1] == "add":
        print(add_call(conn, sys.argv[2], sys.argv[3]))
    else:
        for s in scorecard(conn):
            print(s)
        print("(empty until first calls are recorded)")
