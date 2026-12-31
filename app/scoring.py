"""Dev Trust Score v1 from local data only (launches, migrations, outcomes).

Full rubric (cluster sell behaviour, bundle %, identity) needs trade-level
data — Phase 3. v1 scores what we can prove today and says 'unscored'
when history is too thin. Base graduation rate ~1.5%.
"""
import json
import statistics
import sys
import time

from db import connect

BASE_GRAD_RATE = 0.015


def score_dev(conn, dev: str) -> dict:
    rows = conn.execute(
        "SELECT * FROM launches WHERE dev_wallet=? ORDER BY created_at", (dev,)
    ).fetchall()
    n = len(rows)
    if n < 3:
        return {"dev": dev, "score": None, "verdict": "unscored",
                "reason": f"only {n} launch(es) observed", "launches": n,
                "graduated": 0, "median_gap_h": None, "notes": []}
    grads = conn.execute(
        """SELECT COUNT(*) c FROM migrations m JOIN launches l ON l.mint=m.mint
           WHERE l.dev_wallet=?""", (dev,)).fetchone()["c"]
    gaps = [rows[i + 1]["created_at"] - rows[i]["created_at"] for i in range(n - 1)]
    median_gap_h = statistics.median(gaps) / 3600 if gaps else None
    symbols = [r["symbol"] for r in rows if r["symbol"]]
    repeat_ratio = 1 - (len(set(symbols)) / len(symbols)) if symbols else 0
    dev_buys = [r["dev_buy_sol"] or 0 for r in rows]
    # 24h survival from outcomes
    surv = conn.execute(
        """SELECT COUNT(*) total, SUM(CASE WHEN o.liquidity_usd>=5000 THEN 1 ELSE 0 END) alive
           FROM outcomes o JOIN launches l ON l.mint=o.mint
           WHERE l.dev_wallet=? AND o.horizon='24h'""", (dev,)).fetchone()

    score, notes = 50.0, []
    # Launch discipline (serial launching is a negative signal)
    if n > 100: score -= 25; notes.append("serial launcher >100")
    elif n > 20: score -= 15; notes.append(f"{n} launches observed")
    if median_gap_h is not None:
        if median_gap_h < 0.17: score -= 20; notes.append("median gap <10min")
        elif median_gap_h < 1: score -= 10; notes.append("median gap <1h")
        elif median_gap_h >= 24: score += 10; notes.append("patient launcher")
    if repeat_ratio > 0.3: score -= 10; notes.append("repeat tickers")
    # Outcomes vs base rate (shrunk: need sample)
    if n >= 5:
        rate = grads / n
        if rate >= 3 * BASE_GRAD_RATE: score += 20; notes.append(f"grad rate {rate:.1%} >> base")
        elif grads == 0 and n >= 20: score -= 15; notes.append("0 graduations in 20+")
    if surv["total"]:
        alive_rate = (surv["alive"] or 0) / surv["total"]
        if alive_rate >= 0.25: score += 10; notes.append(f"24h survival {alive_rate:.0%}")
        elif alive_rate == 0 and surv["total"] >= 5: score -= 10; notes.append("all dead by 24h")
    # Dev buy size: huge dev buys = supply grab
    if dev_buys and statistics.median(dev_buys) > 5:
        score -= 10; notes.append("large median dev buy")

    score = max(0, min(100, score))
    verdict = ("paper-follow candidate" if score >= 80 else
               "watchlist" if score >= 65 else
               "ordinary, no edge" if score >= 50 else "avoid")
    return {"dev": dev, "score": round(score), "verdict": verdict, "launches": n,
            "graduated": grads, "median_gap_h": median_gap_h, "notes": notes}


def leaderboard(conn, limit=20) -> list[dict]:
    devs = conn.execute(
        "SELECT dev_wallet, COUNT(*) c FROM launches GROUP BY dev_wallet ORDER BY c DESC"
    ).fetchall()
    scored = [score_dev(conn, d["dev_wallet"]) for d in devs]
    return sorted(scored, key=lambda s: (s["score"] is not None, s["score"] or 0),
                  reverse=True)[:limit]


if __name__ == "__main__":
    conn = connect()
    if len(sys.argv) > 2 and sys.argv[1] == "dev":
        print(json.dumps(score_dev(conn, sys.argv[2]), indent=2))
    else:
        for s in leaderboard(conn):
            print(s)
