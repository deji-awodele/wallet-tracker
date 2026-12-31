"""Early-buyer wallet discovery from our own data.

For graduated coins, fetch earliest transactions touching the mint via
Solana RPC and record the fee-payer wallets. Wallets that appear early on
multiple graduates = proprietary smart-money candidates, evidence-based.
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
    PRIMARY KEY (mint, wallet)
);
"""


def rpc(method: str, params: list):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params}).encode()
    req = urllib.request.Request(RPC, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read()).get("result")


def scan_mint(conn, mint: str, limit: int = 20) -> int:
    conn.executescript(SCHEMA)
    sigs = rpc("getSignaturesForAddress", [mint, {"limit": 1000}]) or []
    earliest = list(reversed(sigs))[:limit]  # RPC returns newest first
    found = 0
    for s in earliest:
        tx = rpc("getTransaction", [s["signature"],
                                    {"maxSupportedTransactionVersion": 0}])
        if not tx:
            continue
        keys = tx["transaction"]["message"]["accountKeys"]
        payer = keys[0] if isinstance(keys[0], str) else keys[0]["pubkey"]
        cur = conn.execute(
            "INSERT OR IGNORE INTO early_buys VALUES (?,?,?,?,?)",
            (mint, payer, s["signature"], s.get("slot"), int(time.time())))
        conn.execute(
            "INSERT OR IGNORE INTO wallets (address, category, first_seen) "
            "VALUES (?, 'unknown', ?)", (payer, int(time.time())))
        found += cur.rowcount
        time.sleep(0.15)  # public RPC rate limits
    conn.commit()
    return found


def repeat_wallets(conn, min_coins: int = 2) -> list[dict]:
    conn.executescript(SCHEMA)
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
