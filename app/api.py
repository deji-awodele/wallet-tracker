"""Live dashboard API (FastAPI) + auto-refreshing page.

Run: uvicorn api:app --port 8000  (from app/)
Endpoints: /api/stats /api/devs /api/narratives /api/recent
"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from db import connect
from narratives import report as narrative_report
from scoring import leaderboard

app = FastAPI(title="Memecoin Wallet & Dev Tracker")


@app.get("/api/stats")
def stats():
    conn = connect()
    out = {t: conn.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
           for t in ("launches", "migrations", "wallets", "outcomes")}
    out["graduation_rate"] = (out["migrations"] / out["launches"]
                              if out["launches"] else 0)
    return out


@app.get("/api/devs")
def devs(limit: int = 20):
    return leaderboard(connect(), limit)


@app.get("/api/narratives")
def narratives(hours: int = 24):
    return narrative_report(connect(), hours=hours)


@app.get("/api/recent")
def recent(n: int = 20):
    conn = connect()
    rows = conn.execute(
        "SELECT mint, dev_wallet, name, symbol, dev_buy_sol, created_at "
        "FROM launches ORDER BY created_at DESC LIMIT ?", (n,)).fetchall()
    return [dict(r) for r in rows]


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


PAGE = """<!doctype html><meta charset=utf-8>
<title>Memecoin Wallet & Dev Tracker</title>
<style>body{font-family:system-ui;background:#0b0e14;color:#e6e6e6;margin:2rem}
table{border-collapse:collapse;margin:1rem 0}td,th{border:1px solid #333;padding:.4rem .8rem}
.card{display:inline-block;background:#151a24;padding:1rem 1.5rem;margin:.3rem;border-radius:8px}
.big{font-size:1.8rem;font-weight:700}</style>
<h1>Memecoin Wallet &amp; Dev Tracker</h1>
<p>Live pump.fun ingestion · dev Trust Scores · narrative clusters · paper only.
Auto-refreshes every 15s. <span id=ts></span></p>
<div id=cards></div>
<h2>Dev leaderboard</h2><table id=devs></table>
<h2>Narrative clusters (24h)</h2><table id=narr></table>
<script>
async function load(){
  const s=await(await fetch('/api/stats')).json();
  document.getElementById('cards').innerHTML=
    [['launches tracked',s.launches],['dev wallets',s.wallets],
     ['graduations',s.migrations],['outcome snapshots',s.outcomes],
     ['graduation rate',(s.graduation_rate*100).toFixed(1)+'%']]
    .map(([k,v])=>`<div class=card><div class=big>${v}</div>${k}</div>`).join('');
  const d=await(await fetch('/api/devs')).json();
  document.getElementById('devs').innerHTML=
    '<tr><th>Dev</th><th>Launches</th><th>Graduated</th><th>Trust Score</th><th>Verdict</th></tr>'+
    d.map(x=>`<tr><td>${x.dev.slice(0,12)}…</td><td>${x.launches}</td><td>${x.graduated}</td>`+
      `<td>${x.score??'unscored'}</td><td>${x.verdict}</td></tr>`).join('');
  const n=await(await fetch('/api/narratives')).json();
  document.getElementById('narr').innerHTML=
    '<tr><th>Narrative</th><th>Launches</th><th>Devs</th><th>Graduated</th><th>Velocity</th></tr>'+
    (n.map(x=>`<tr><td>${x.narrative}</td><td>${x.launches}</td><td>${x.unique_devs}</td>`+
      `<td>${x.graduated}</td><td>${x.velocity_per_hour}/h</td></tr>`).join('')
     ||'<tr><td colspan=5>No clusters yet</td></tr>');
  document.getElementById('ts').textContent='Updated '+new Date().toLocaleTimeString();
}
load(); setInterval(load,15000);
</script>"""
