"""Early-buyer wallet discovery from our own data.

For a mint, fetch its earliest transactions via Solana RPC and record the
fee-payer wallets, with buy/sell side from token-balance changes where
available. Wallets early on multiple graduates = smart-money candidates;
wallets early on many coins that went nowhere = the denominator that
keeps the first group honest. Scan graduates AND control coins.

Note: getSignaturesForAddress returns newest first, capped at 1000.
We paginate backwards with `before` so "earliest" means earliest, not
"earliest inside the newest 1000" (the old behaviour on busy coins).
Pagination is bounded; if the bound is hit the scan is partial.
"""
import json
import time
import urllib.request

from db import connect

RPC = "https://api.mainnet-beta.solana.com"
SCHEMA = """
CREATE TABLE IF NOT EXISTS early_buys (
    mint TEXT NOT NULL,
    wallet TEXT NOT NULL,
    signature TEXT,
    slot INTEGER,
    seen_at INTEGER,
    side TEXT,
    token_delta REAL,
    sol_delta REAL,
    PRIMARY KEY (mint, wallet)
);
"""


def _migrate(conn):
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(early_buys)")}
    for col, typ in (("side", "TEXT"), ("token_delta", "REAL"),
                     ("sol_delta", "REAL")):
        if col not in cols:
            conn.execute(f"ALTER TABLE early_buys ADD COLUMN {col} {typ}")
    conn.commit()


def rpc(method: str, params: list):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params}).encode()
    req = urllib.request.Request(RPC, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read()).get("result")


def _earliest_signatures(mint: str, limit: int, max_pages: int = 5) -> list:
    sigs, before = [], None
    for _ in range(max_pages):
        opts = {"limit": 1000}
        if before:
            opts["before"] = before
        page = rpc("getSignaturesForAddress", [mint, opts]) or []
        if not page:
            break
        sigs.extend(page)
        before = page[-1]["signature"]
        if len(page) < 1000:
            break
        time.sleep(0.15)
    return list(reversed(sigs))[:limit]


def _side_and_deltas(tx: dict, mint: str, payer: str):
    """Buy/sell from the payer's token-balance change on this mint."""
    meta = tx.get("meta") or {}

    def balance(entries):
        total = 0.0
        for e in entries or []:
            if e.get("owner") == payer and e.get("mint") == mint:
                total += (e.get("uiTokenAmount") or {}).get("uiAmount") or 0
        return total

    token_delta = balance(meta.get("postTokenBalances")) - \
        balance(meta.get("preTokenBalances"))
    pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
    sol_delta = (post[0] - pre[0]) / 1e9 if pre and post else None
    side = "buy" if token_delta > 0 else "sell" if token_delta < 0 else "other"
    return side, token_delta, sol_delta


def scan_mint(conn, mint: str, limit: int = 20) -> int:
    _migrate(conn)
    earliest = _earliest_signatures(mint, limit)
    found = 0
    for s in earliest:
        tx = rpc("getTransaction", [s["signature"],
                                    {"maxSupportedTransactionVersion": 0}])
        if not tx:
            continue
        keys = tx["transaction"]["message"]["accountKeys"]
        payer = keys[0] if isinstance(keys[0], str) else keys[0]["pubkey"]
        side, token_delta, sol_delta = _side_and_deltas(tx, mint, payer)
        cur = conn.execute(
            """INSERT OR IGNORE INTO early_buys
               (mint, wallet, signature, slot, seen_at, side, token_delta, sol_delta)
               VALUES (?,?,?,?,?,?,?,?)""",
            (mint, payer, s["signature"], s.get("slot"), int(time.time()),
             side, token_delta, sol_delta))
        conn.execute(
            "INSERT OR IGNORE INTO wallets (address, category, first_seen) "
            "VALUES (?, 'unknown', ?)", (payer, int(time.time())))
        found += cur.rowcount
        time.sleep(0.15)  # public RPC rate limits
    conn.commit()
    return found


def repeat_wallets(conn, min_coins: int = 2) -> list[dict]:
    _migrate(conn)
    rows = conn.execute(
        """SELECT wallet, COUNT(DISTINCT mint) coins FROM early_buys
           GROUP BY wallet HAVING coins>=? ORDER BY coins DESC""",
        (min_coins,)).fetchall()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    conn = connect()
    mints = [r["mint"] for r in conn.execute("SELECT mint FROM migrations LIMIT 5")]
    for m in mints:
        print(m, "early wallets:", scan_mint(conn, m))
    print("repeat early wallets:", repeat_wallets(conn))
