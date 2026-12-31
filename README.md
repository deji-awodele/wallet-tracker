# Memecoin Wallet & Dev Tracker

Tracks pump.fun launches, dev wallets, smart/insider/KOL wallets, migrations
(graduations) and outcomes, to find devs who don't rug and wallets that know
first. Paper signals only until the 30-day / 100-signal gate is passed.
Risk capital: $50-200. No custody, no auto-trading, agent never holds keys.

## Phase 1 (live)
- `app/ingestor.py` — PumpPortal websocket (new tokens + migrations) -> SQLite, silence watchdog + reconnect
- `app/db.py` — launches, migrations, wallets, outcomes, paper_signals
- `app/lookup.py` — `dev <wallet>` history, `stats`, `recent`
- `app/outcomes.py` — DexScreener snapshots at +10m/+1h/+24h/+7d

Run: `.venv/bin/python app/ingestor.py` (collect forever) or with a number for a bounded test.
Next: outcome snapshots (DexScreener +10m/+1h/+24h), dev Trust Score, wallet watchlist + co-buy alerts, LaunchLab/DBC programs.
Design: feasibility-build-plan-2026-12-31.md
- `app/scoring.py` — Dev Trust Score v1 (launch discipline, graduation vs base rate, 24h survival); unscored if <3 launches
- `app/narratives.py` — launch-name clusters + velocity (narratives appear in launch flow before X trends)
- `app/caller_ledger.py` — alpha-channel call recording + outcome scorecard
- `app/early_buyers.py` — earliest wallets on graduated coins via Solana RPC; repeat wallets = smart-money candidates
- `app/dashboard.py` — static HTML dashboard (stats, dev leaderboard, narrative clusters)
- `app/api.py` — FastAPI live dashboard (`uvicorn api:app --port 8000` from app/): /api/stats, /api/devs, /api/narratives, /api/recent, auto-refreshing page
