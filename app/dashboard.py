"""Generate a static HTML dashboard from the tracker DB (portfolio piece)."""
import html
import time
from pathlib import Path

from db import connect
from narratives import report as narrative_report
from scoring import leaderboard

OUT = Path(__file__).resolve().parent.parent / "dashboard.html"


def build() -> Path:
    conn = connect()
    stats = {t: conn.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
             for t in ("launches", "migrations", "wallets", "outcomes")}
    devs = leaderboard(conn, 15)
    narratives = narrative_report(conn)
    rows = "".join(
        f"<tr><td>{html.escape(str(d['dev']))[:12]}…</td><td>{d['launches']}</td>"
        f"<td>{d['graduated']}</td><td>{d['score'] if d['score'] is not None else 'unscored'}</td>"
        f"<td>{html.escape(d['verdict'])}</td></tr>" for d in devs)
    narr = "".join(
        f"<tr><td>{html.escape(n['narrative'])}</td><td>{n['launches']}</td>"
        f"<td>{n['unique_devs']}</td><td>{n['graduated']}</td>"
        f"<td>{n['velocity_per_hour']}/h</td></tr>" for n in narratives) \
        or "<tr><td colspan=5>No clusters yet</td></tr>"
    page = f"""<!doctype html><meta charset=utf-8>
<title>Memecoin Wallet & Dev Tracker</title>
<style>body{{font-family:system-ui;background:#0b0e14;color:#e6e6e6;margin:2rem}}
table{{border-collapse:collapse;margin:1rem 0}}td,th{{border:1px solid #333;padding:.4rem .8rem}}
.card{{display:inline-block;background:#151a24;padding:1rem 1.5rem;margin:.3rem;border-radius:8px}}
.big{{font-size:1.8rem;font-weight:700}}</style>
<h1>Memecoin Wallet &amp; Dev Tracker</h1>
<p>Real-time pump.fun launch ingestion, dev Trust Scores, narrative clusters.
Paper signals only. Updated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}.</p>
<div class=card><div class=big>{stats['launches']}</div>launches tracked</div>
<div class=card><div class=big>{stats['wallets']}</div>dev wallets</div>
<div class=card><div class=big>{stats['migrations']}</div>graduations</div>
<div class=card><div class=big>{stats['outcomes']}</div>outcome snapshots</div>
<h2>Dev leaderboard</h2>
<table><tr><th>Dev</th><th>Launches</th><th>Graduated</th><th>Trust Score</th><th>Verdict</th></tr>{rows}</table>
<h2>Narrative clusters (24h)</h2>
<table><tr><th>Narrative</th><th>Launches</th><th>Devs</th><th>Graduated</th><th>Velocity</th></tr>{narr}</table>
"""
    OUT.write_text(page)
    return OUT


if __name__ == "__main__":
    print(build())
