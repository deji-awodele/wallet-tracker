"""Buying-wallet leaderboard: the other half of dev tracking.

A dev can rotate launch wallets every coin, but the wallet that *buys*
(the dev-buy / insider / bundle wallet) is often reused because it holds
the SOL. Tracking buyers catches that persistent wallet, and it also
surfaces independent wallets that are repeatedly early on coins that do
well -- people with information we do not have.

Honesty constraints baked in:
- early_buys currently comes mostly from graduated coins, so a buyer's
  graduation share is biased upward until control (non-graduate) scans
  give every wallet a real denominator. The leaderboard therefore
  reports scanned_coins and graduated_coins separately and flags
  `denominator_biased` when a wallet has only been seen on graduates.
- "Consistent with profits" is NOT claimed from early presence alone.
  Profit needs entry/exit amounts; side/token_delta/sol_delta on new
  scans are the first step toward realised PnL per wallet.
"""
import json
import statistics
import sys

from db import connect
from early_buyers import SCHEMA, scan_mint


def _median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 2) if values else None


def buyer_leaderboard(conn, min_coins: int = 2, limit: int = 20) -> list[dict]:
    conn.executescript(SCHEMA)
    wallets = conn.execute(
        """SELECT wallet, COUNT(DISTINCT mint) coins FROM early_buys
           WHERE side IS NULL OR side='buy'
           GROUP BY wallet HAVING coins>=? ORDER BY coins DESC LIMIT ?""",
        (min_coins, limit)).fetchall()
    out = []
    for w in wallets:
        wallet = w["wallet"]
        mints = [r["mint"] for r in conn.execute(
            "SELECT DISTINCT mint FROM early_buys WHERE wallet=? AND (side IS NULL OR side='buy')", (wallet,))]
        graduated = conn.execute(
            "SELECT COUNT(*) c FROM migrations WHERE mint IN (%s)"
            % ",".join("?" * len(mints)), mints).fetchone()["c"] if mints else 0
        own_launches = conn.execute(
            "SELECT COUNT(*) c FROM launches WHERE dev_wallet=?",
            (wallet,)).fetchone()["c"]
        own_coin_buys = conn.execute(
            """SELECT COUNT(*) c FROM early_buys eb JOIN launches l
               ON l.mint=eb.mint WHERE eb.wallet=? AND l.dev_wallet=?""",
            (wallet, wallet)).fetchone()["c"]
        partners = conn.execute(
            """SELECT b.wallet partner, COUNT(DISTINCT a.mint) shared
               FROM early_buys a JOIN early_buys b
                 ON a.mint=b.mint AND b.wallet<>a.wallet
               WHERE a.wallet=? GROUP BY b.wallet
               HAVING shared>=2 ORDER BY shared DESC""", (wallet,)).fetchall()
        liq_1h = [r["liquidity_usd"] for r in conn.execute(
            """SELECT o.liquidity_usd FROM outcomes o
               JOIN early_buys eb ON eb.mint=o.mint
               WHERE eb.wallet=? AND o.horizon='1h'""", (wallet,))]
        # Classification is a hint, never proof of identity.
        if own_coin_buys:
            kind = "dev-linked (buys own launches)"
        elif own_launches:
            kind = "dev elsewhere, buys others early"
        elif partners:
            kind = "co-buy cluster member"
        else:
            kind = "independent early buyer (unclassified)"
        out.append({
            "wallet": wallet,
            "scanned_coins_bought_early": len(mints),
            "graduated_coins": graduated,
            "denominator_biased": graduated == len(mints),
            "own_launches": own_launches,
            "own_coin_buys": own_coin_buys,
            "co_buy_partners": [dict(p) for p in partners],
            "median_liquidity_usd_1h": _median(liq_1h),
            "liquidity_sample": len([v for v in liq_1h if v is not None]),
            "kind": kind,
            "profit_proven": False,
        })
    return out


def control_candidates(conn, limit: int = 3) -> list[str]:
    """Non-graduated launches with no early-buyer scan yet.

    Scanning these gives buyer wallets a denominator: without them every
    tracked buyer looks like a winner because we only looked at winners.
    """
    conn.executescript(SCHEMA)
    rows = conn.execute(
        """SELECT l.mint FROM launches l
           LEFT JOIN migrations m ON m.mint=l.mint
           LEFT JOIN early_buys eb ON eb.mint=l.mint
           WHERE m.mint IS NULL AND eb.mint IS NULL
             AND l.created_at < strftime('%s','now') - 3600
           ORDER BY l.created_at DESC LIMIT ?""", (limit,)).fetchall()
    return [r["mint"] for r in rows]


if __name__ == "__main__":
    conn = connect()
    if len(sys.argv) > 1 and sys.argv[1] == "scan-control":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        for mint in control_candidates(conn, n):
            try:
                print(mint, "early wallets:", scan_mint(conn, mint, limit=10))
            except Exception as e:  # public RPC is flaky; partial is fine
                print(mint, "scan failed:", type(e).__name__, e)
    print(json.dumps(buyer_leaderboard(conn), indent=2))
