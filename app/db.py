"""SQLite storage for launches, devs, wallets, migrations, outcomes."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "tracker.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS launches (
    mint TEXT PRIMARY KEY,
    dev_wallet TEXT NOT NULL,
    name TEXT, symbol TEXT,
    dev_buy_sol REAL,
    market_cap_sol REAL,
    bonding_curve TEXT,
    signature TEXT,
    pool TEXT DEFAULT 'pump',
    created_at INTEGER NOT NULL,
    raw_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_launches_dev ON launches(dev_wallet);
CREATE INDEX IF NOT EXISTS idx_launches_created ON launches(created_at);

CREATE TABLE IF NOT EXISTS migrations (
    mint TEXT PRIMARY KEY,
    signature TEXT,
    migrated_at INTEGER NOT NULL,
    raw_json TEXT
);

CREATE TABLE IF NOT EXISTS wallets (
    address TEXT PRIMARY KEY,
    category TEXT DEFAULT 'unknown',  -- dev|smart|insider|kol|sniper|bundler|whale|unknown
    label TEXT,
    first_seen INTEGER,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS outcomes (
    mint TEXT NOT NULL,
    horizon TEXT NOT NULL,  -- 10m|1h|24h|7d
    checked_at INTEGER NOT NULL,
    price_usd REAL, liquidity_usd REAL, market_cap_usd REAL, volume_24h REAL,
    PRIMARY KEY (mint, horizon)
);

CREATE TABLE IF NOT EXISTS paper_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mint TEXT NOT NULL,
    signal_type TEXT NOT NULL,  -- dev_launch|wallet_buy|co_buy|veto
    score REAL,
    reason TEXT,
    signal_at INTEGER NOT NULL,
    entry_mcap_usd REAL
);
"""

def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    # WAL + busy_timeout: ingestor, snapshot and health scans write/read the
    # same file concurrently; without these a writer gets "database is
    # locked" and the ingestor drops its websocket to reconnect.
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    return conn

def upsert_launch(conn, ev: dict, now: int) -> bool:
    """Insert a launch event; returns True if new."""
    cur = conn.execute(
        """INSERT OR IGNORE INTO launches
           (mint, dev_wallet, name, symbol, dev_buy_sol, market_cap_sol,
            bonding_curve, signature, pool, created_at, raw_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (ev.get("mint"), ev.get("traderPublicKey"), ev.get("name"), ev.get("symbol"),
         ev.get("solAmount"), ev.get("marketCapSol"), ev.get("bondingCurveKey"),
         ev.get("signature"), ev.get("pool", "pump"), now, ev.get("_raw")),
    )
    if ev.get("traderPublicKey"):
        conn.execute(
            "INSERT OR IGNORE INTO wallets (address, category, first_seen) VALUES (?, 'dev', ?)",
            (ev["traderPublicKey"], now),
        )
    conn.commit()
    return cur.rowcount > 0

def upsert_migration(conn, ev: dict, now: int) -> bool:
    cur = conn.execute(
        "INSERT OR IGNORE INTO migrations (mint, signature, migrated_at, raw_json) VALUES (?,?,?,?)",
        (ev.get("mint"), ev.get("signature"), now, ev.get("_raw")),
    )
    conn.commit()
    return cur.rowcount > 0

def dev_history(conn, dev_wallet: str) -> dict:
    rows = conn.execute(
        "SELECT * FROM launches WHERE dev_wallet=? ORDER BY created_at DESC", (dev_wallet,)
    ).fetchall()
    graduated = conn.execute(
        """SELECT COUNT(*) c FROM migrations m JOIN launches l ON l.mint=m.mint
           WHERE l.dev_wallet=?""", (dev_wallet,)
    ).fetchone()["c"]
    return {
        "dev_wallet": dev_wallet,
        "launches": len(rows),
        "graduated": graduated,
        "graduation_rate": (graduated / len(rows)) if rows else None,
        "coins": [dict(r) for r in rows],
    }
