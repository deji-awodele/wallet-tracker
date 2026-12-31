"""CLI: dev history + tracker stats from local DB.

Usage:
  python lookup.py dev <wallet>
  python lookup.py stats
  python lookup.py recent [n]
"""
import json
import sys

from db import connect, dev_history


def main() -> None:
    conn = connect()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if cmd == "dev":
        print(json.dumps(dev_history(conn, sys.argv[2]), indent=2, default=str))
    elif cmd == "recent":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        rows = conn.execute(
            "SELECT mint, dev_wallet, name, symbol, dev_buy_sol, created_at "
            "FROM launches ORDER BY created_at DESC LIMIT ?", (n,)
        ).fetchall()
        for r in rows:
            print(dict(r))
    else:
        for table in ("launches", "migrations", "wallets", "outcomes", "paper_signals"):
            c = conn.execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"]
            print(f"{table}: {c}")
        top = conn.execute(
            "SELECT dev_wallet, COUNT(*) c FROM launches GROUP BY dev_wallet ORDER BY c DESC LIMIT 5"
        ).fetchall()
        print("top devs by launches:", [dict(r) for r in top])


if __name__ == "__main__":
    main()
