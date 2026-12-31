# Memecoin wallet/dev tracker — technical feasibility & build plan
Researched 31 Dec 2026. No signups, no keys created. Capital context: $50–200 risk, slow progress, paper-audit first.

## Verdict
Feasible cheaply in Python. The launch firehose is free (PumpPortal websocket, no key for new-token/migration streams). The expensive/hard parts are NOT ingestion — they are (1) historical dev backfill, (2) bundle/insider detection at scale, (3) avoiding false "good dev" scores from fresh wallets. Build ingestion + own database first; buy enrichment only for tokens that pass filters. Do not pay for alpha APIs at this capital.

Key structural fact: most launchpads are brands on 3 programs:
- pump.fun: `6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P` (+ PumpSwap AMM `pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA`)
- Raydium LaunchLab: `LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj` = LetsBonk, StonkFun, cook.meme etc (platform PDA distinguishes brand)
- Meteora DBC: `dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN` = Bags, Jupiter Studio, Believe, Moonshot/Moonit (DBC configs)
Believe website offline / near-zero fees late 2026; Moonit "back soon", Moonshot app quiet (~9 launches/24h). Cover pump + LaunchLab + DBC programs and you cover the market; brand attribution is metadata, not separate integrations.

## Data sources

### 1. PumpPortal (third-party, unofficial) — primary firehose, free
- WS `wss://pumpportal.fun/api/data`, send `{"method":"subscribeNewToken"}`; also `subscribeMigration` free.
- Event fields: mint, traderPublicKey (=creator/dev), name, symbol, uri, solAmount (dev initial buy), marketCapSol, vTokensInBondingCurve, vSolInBondingCurve, signature/txType.
- Trade streams (`subscribeTokenTrade` keys:[mint], `subscribeAccountTrade` keys:[wallet]): need API key + linked wallet ≥0.02 SOL, 0.01 SOL per 10,000 events. Cheap but custodial-ish key/wallet link — use only if needed; prefer own RPC for tracked wallets.
- Rules: ONE connection, multiplex subscriptions; watchdog reconnect if no event ~10 min (socket can silently stall); pump does 20k-30k creations/day so silence = dead stream.
- Risk: unofficial, no SLA, can ban/change pricing. Mitigate: abstract ingestor interface + RPC fallback (below).

### 2. Solana RPC direct (official, ground truth) — fallback + verification
- Public `https://api.mainnet.solana.com` / `wss://api.mainnet.solana.com`: 100 req/10s/IP, 40/10s single method, 40 conns, 100MB/30s, not for production.
- `logsSubscribe` mentions=[programId] for pump/LaunchLab/DBC programs → signatures → `getTransaction` (maxSupportedTransactionVersion 0/1) parse create ix. This is how you survive PumpPortal dying. Volume: pump alone ~20-30k creates/day + trades huge — subscribe logs, filter create/migrate log strings before fetching tx.
- Bonding curve PDA: seeds ["bonding-curve", mint] under pump program. Account layout (IDL): discriminator 8B, virtual_token_reserves u64@8, virtual_sol_reserves u64@16, real_token_reserves u64@24, real_sol_reserves u64@32, token_total_supply u64@40, complete bool@48, creator pubkey@49. Newer curves append fields (quote_mint, creator_fee_bps...) — parse prefix, tolerate longer accounts.
- Dev history backfill: `getProgramAccounts` pump program, memcmp discriminator@0 + creator@49 → all bonding curves by that creator (heavy; many providers limit/disable; use dataSlice). Alternative: `getSignaturesForAddress(creator, limit≤1000, before=...)` + parse creates — expensive for active wallets.
- Holders: `getTokenLargestAccounts(mint)` (top 20), `getTokenAccountsByOwner`, DAS `getTokenAccounts` via Helius for full holder lists.

### 3. Helius (official infra) — free tier is enough to start
- Free: 1M credits/mo, 10 RPC req/s, DAS/Enhanced 2 req/s, LaserStream WS standard methods, 5 webhooks (100k addresses each), Parsed Streams 1 credit/event, WS metered 2 credits/0.1MB.
- Developer $49/mo: 10M credits, 50 rps, enhanced WS (transactionSubscribe), 50 webhooks. Business $499 for mainnet gRPC.
- Costs: standard RPC 1 credit, DAS/getProgramAccounts/Parsed Events 10, Enhanced Tx/Wallet API 100, getTransactionsForAddress 10+/100 tx (Developer+).
- Use: webhooks or Parsed Streams on watchlist wallets (devs/KOLs) instead of polling; DAS for holders/metadata; Parsed Events for backfill decoding. Budget: free 1M credits ≈ don't stream whole pump program through Helius (20-30k creates/day + trades would burn it); stream only watchlist.
- Endpoints: `https://mainnet.helius-rpc.com/?api-key=KEY`, `wss://mainnet.helius-rpc.com/?api-key=KEY`, DAS JSON-RPC methods (getAsset, getTokenAccounts), webhooks via dashboard/API.

### 4. DexScreener (official public API, no key)
- Base `https://api.dexscreener.com`. 300 req/min: `/tokens/v1/solana/{mints≤30}`, `/token-pairs/v1/solana/{mint}`, `/latest/dex/pairs/solana/{pairs}`, `/latest/dex/search?q=`. 60/min: token-profiles, token-boosts, orders.
- Gives: price, liquidity, volume, txns, fdv/mcap, pairCreatedAt, boosts/orders (paid promotion signal).
- No new-pairs endpoint, no holders, no creator. Use for outcome tracking (did token survive/graduate, liquidity at +1h/+24h) batching 30 mints/call — very cheap.

### 5. GMGN (official-ish API, key required)
- Key from gmgn.ai/ai; `gmgn-cli` (npm) or REST `https://openapi.gmgn.ai` / api.gmgn.ai/v1 routes: token info/security/holders/traders, wallet portfolio/activity, trending/trenches. Leaky bucket ~rate 10 capacity 10 on token routes (per skill docs). IPv4 only (401/403 on IPv6).
- Gives the labels we want: sniper, bundler, rat_trader (insider), smart_degen, renowned; rug_ratio, renounced mint/freeze, holder concentration.
- Risk: key issuance/ToS for automated use unclear, undocumented limits, trading endpoints exist — use read-only, never give it a funded private key. Treat as enrichment for shortlisted tokens, not firehose. Verify current docs at build time; endpoints changed during 2026.

### 6. RugCheck (free, no key for reads)
- `GET https://api.rugcheck.xyz/v1/tokens/{mint}/report/summary` (small, ~0.8s) and `/report` (huge/slow — avoid hot path). Fields: risks[], score_normalised (high=risky), lpLockedPct, topHolders, creator, creatorTokens[] (dev's other tokens!), markets.
- Rate limit header ~15/IP window observed; undocumented. Cache aggressively, only for filtered tokens. creatorTokens is a cheap dev-history seed — verify on-chain before trusting.

### 7. Kolscan (unofficial API, no key observed)
- `https://api.kolscan.io` POST /leaderboard {timeframe,page,limit}, GET /wallet/{addr}, /wallet/{addr}/trades. Fields: pnl, win_rate, roi, twitter.
- Risk: undocumented/unofficial, may break/block. Use to seed KOL watchlist + check "caller bought before posting", cache daily, never depend on it.

### 8. Bubblemaps (paid API, free web app)
- API Starter ~$170/mo 100k credits, Standard ~$850/mo; no free API tier; maps refresh ≤6h, new launches lag. NOT worth it at $50-200 capital. Use free web map manually for final checks; build own cluster detection (below).

### 9. Bitquery / aggregators (paid, later)
- Bitquery: GraphQL/WS/gRPC, pump+LaunchLab+DBC decoded, history to Jun 2024. Personal $29-49/mo no streaming, Pro $69-99/mo streaming metered. Worth it only for backtesting dev scores historically. MemecoinAPI etc: pay-per-call $0.001-0.003, stream $0.002/min — possible cheap enrichment, unofficial, verify.
- Official pump.fun Developer API: api.pump.fun/v1, $10/mo/org, identity verification, 2 rps/50k/day — profiles/positions/callouts/leaderboards only, NO new-coin stream, terms forbid profiling/tracking people. Skip for tracker core; maybe later for callout scoring if ToS allows.

## How to do the three hard things

### A. New launches + creator, near-real-time
PumpPortal subscribeNewToken (primary) + subscribeMigration; RPC logsSubscribe on 3 programs (fallback/LaunchLab+DBC coverage, since PumpPortal is pump-only). Dedupe by mint+signature. Store raw event JSON. Expect 20-30k pump creates/day: filter at ingest (dev buy size, name/symbol heuristics, known-dev lookup) — store all creates (small rows), enrich <1%.

### B. Dev wallet history & outcomes
Own DB is the moat: every create seen → dev profile accumulates (launches, graduations, median peak mcap, % dead <1h, dev sell behaviour). Backfill on first sight of interesting dev: RugCheck creatorTokens + getProgramAccounts creator memcmp + signatures parse. Outcome job: DexScreener batch at +10m/+1h/+6h/+24h/+7d, migration events, bonding curve complete flag. Score only devs with ≥3-5 launches; fresh wallet = unknown, never "clean". Watch funding source: devs rotate wallets — link wallets by shared funder (first SOL transfer source) to build dev clusters.

### C. Bundle/sniper/insider detection (own computation)
For shortlisted token: fetch launch slot txs (getBlock / signatures for mint, earliest first). Signals:
- Buys in same slot as create by non-creator wallets (Jito bundle: ≤5 txs atomic, tip to Jito tip accounts; multi-signer single tx also counts)
- Shared funding: early buyers funded by same wallet / same amount / minutes before launch (trace first inbound SOL, 1-2 hops)
- Uniform buy sizes, fresh wallets (age <1d, few txs)
- Supply % bought slot0-2 and % still held now (transfers to fresh wallets = still held)
- Dev+linked cluster % of supply; top10 concentration excl. curve/pool
Thresholds: bundled still-held >10% caution, >25% high risk (tool consensus). Cross-check GMGN tags + RugCheck insiders when available. This needs getTransaction per early tx — only for filtered tokens, cache forever.

## Recommended architecture (Python, cheap)
- Ingestor: asyncio + websockets, one PumpPortal conn + one RPC logsSubscribe conn (3 programs), watchdog reconnect, writes to Postgres (or SQLite WAL for MVP; Postgres when scoring queries grow). ~20-30k rows/day creates is trivial.
- Workers (asyncio tasks / APScheduler / arq): enrichment (RugCheck summary, DexScreener batch 30), outcome snapshots, dev backfill queue, bundle analysis queue — all rate-limited token buckets per source, cache-first.
- Scoring: nightly + on-launch lookup. Dev score = graduation rate, survival, peak mcap distribution, dev-sell speed, bundle history, wallet age/cluster size. Token score = dev score + bundle% + concentration + liquidity/curve progress + socials present. Explicit "insufficient data" state.
- API/UI: FastAPI read endpoints + simple dashboard later; Telegram bot alerts (python-telegram-bot) only for: known-good dev launches, watchlist wallet buys, score threshold crossings. No auto-trading.
- Hosting: small VPS $5-10/mo or home machine; Helius free + DexScreener free + RugCheck free + PumpPortal free = $0 data cost MVP. GMGN key free-ish if issued. Bitquery/pump API only if backtest proves value.
- Paper ledger: log every alert + hypothetical entry/exit rules, score at +10m/+1h/+24h for 30 days before real clips (per earlier plan).

## Phases
1. MVP (days): PumpPortal ingestor → DB → dev lookup on launch → Telegram alert if dev known. DexScreener outcome snapshots.
2. Dev scoring: backfill + outcomes + nightly score, watchlist, funder clustering.
3. Bundle analysis for shortlisted tokens + GMGN/RugCheck enrichment; paper-audit dashboard.
4. LaunchLab/DBC via RPC logs; KOL wallet tracking via Helius webhooks; caller scoring.

## Risks / honesty
- Unofficial APIs (PumpPortal, Kolscan, GMGN routes) can break/ban/change price — abstract + RPC fallback, cache, never custody keys with them.
- "Top devs that won't rug" is probabilistic: best devs still launch mostly dead coins (~1.6% graduation); score = less-bad odds + faster exit signals, not safety. Fresh-wallet devs are unscoreable by design — that's most launches.
- Speed: this system alerts seconds after launch; snipers/bundlers are in slot 0. Edge is selection + veto, not speed. Slow progress = paper audit → tiny clips on known-dev launches with pre-set exits.
- ToS: don't scrape pump.fun frontend APIs; official dev API terms restrict profiling — on-chain data is public, use that.

## Update 2026-12-31 (Ayo): track wallets, not only devs
Rationale: other people have information Ayo doesn't; their wallets reveal it onchain before it reaches public channels.
Wallet categories: smart-money traders, insiders (early buyers linked to devs), KOL/callers, snipers/bundlers (veto signals), whales.
Signals: tracked wallet buys (alert with wallet score + coin scorecard), multiple tracked wallets co-buying same coin within minutes (strongest signal), tracked wallet sells (exit warning), new wallet funded by known smart wallet.
Copy-score per methodology report: PnL persistence, copyability (hold time, entry timing, liquidity), risk, independence from devs, sample size. Veto bot-like/copy-impossible wallets.
Seeds: Kolscan leaderboard, GMGN smart_degen tags, wallets that bought early on graduated coins in our own DB, caller wallets from paper-audit channels.
