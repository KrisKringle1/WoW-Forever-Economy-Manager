# Roadmap — Forever Fish & Flip

Tracking the evolution of `WoW-Forever-Economy-Manager` into a **real-time market intelligence, quantitative arbitrage, and Discord-native economy management platform** for **World of Warcraft: Forever** (`US · PvP Set A · Alliance · House 110`).

---

## Baseline (Completed)
- [x] FastAPI + SQLAlchemy 2.0 backend (`Item`, `PriceSnapshot`, `Recipe`, `WatchlistItem`, `AlertLog`)
- [x] Umbral Market API client (`/items`, `/history`, `/recipes`) & hourly `APScheduler` ETL
- [x] Statistical sniper analytics (mean, median, std dev, Z-score, % discount, cooldown dedup)
- [x] Cook/Alchemy vs. Raw arbitrage calculator (5% AH cut) & Fishing Zone EV estimator
- [x] Discord webhook alerts (with dry-run fallback)
- [x] Next.js 15 + Tailwind CSS dashboard MVP
- [x] Repo hygiene: `README.md`, `ROADMAP.md`, and GitHub Actions CI (`.github/workflows/ci.yml`)

---

## Phase 1 — Interactive Core & Discord Bot (Sprint 1)

### 1. Backend Watchlist CRUD & Global Search
- [ ] `GET /api/watchlist` — list watched items with latest market stats
- [ ] `POST /api/watchlist` — add item to watchlist with custom `z_threshold` / `discount_pct`
- [ ] `PATCH /api/watchlist/{item_id}` — update thresholds or toggle active state
- [ ] `DELETE /api/watchlist/{item_id}` — remove item from watchlist
- [ ] `GET /api/items/search?q=...` — fuzzy/prefix item search across synced catalog
- [ ] Unit & integration tests for Watchlist CRUD and item search

### 2. Interactive Discord Bot (`backend/app/bot.py`)
- [ ] Persistent `discord.py` bot service sharing SQLAlchemy DB & `services/analytics.py`
- [ ] `/price <item>` — live buyout, 30d median, Z-score, supply, Umbral Market link
- [ ] `/watch <item> [z_threshold] [discount_pct]` — add/update watchlist item
- [ ] `/unwatch <item>` & `/watchlist` — remove or list watched items
- [ ] `/arbitrage [cooking|alchemy]` — top profitable crafts
- [ ] `/fishing` — fishing zone gold-per-hour rankings
- [ ] Targeted DM / role / channel sniper alerts
- [ ] `docker-compose.yml` service + `DISCORD_BOT_TOKEN` in `.env.example`

### 3. Frontend Watchlist UI, Search & Upgraded Charts
- [ ] Global item search bar wired to `/api/items/search`
- [ ] Watchlist management UI (add, edit thresholds, remove)
- [ ] Upgraded `PriceChart` in `frontend/app/page.tsx`:
  - `min_buyout` vs. `median_price` series
  - Historical mean + Z-score bands
  - Interactive hover tooltips
  - Volume bars

---

## Phase 2 — Market Depth, Crafting DAG & Production Polish

- [ ] **Liquidity & Confidence Scoring**: Combine `sold_per_day`, `quantity`, and `std_dev` so illiquid items don't pollute top rankings.
- [ ] **Multi-Step Crafting Arbitrage (DAG Resolver)**: Extend `compute_craft_arbitrage` to compare buying intermediate reagents vs. crafting them from raw materials.
- [ ] **Seasonality & Raid-Night Heatmaps**: Aggregate `PriceSnapshot` by day-of-week and hour-of-day.
- [ ] **Engineering Polish**:
  - Alembic database migrations
  - ETL telemetry (`/health` + UI sync status badge)
  - Expanded CI coverage (Docker image build verification, lint/test gates)

---

## Phase 3 — Trade Ledger & Strategy Backtester

- [ ] **Portfolio & Trade Ledger**: Log buys/sells (or CSV/TSM import) for realized/unrealized P&L tracking.
- [ ] **Stretch Goal — Historical Strategy Backtester & Paper-Trading Simulator**:
  - Replay user-defined rules (e.g., *"Buy when `Z <= -1.8` and `sold_per_day >= 5`, hold <= 72h, sell at 7d median"*) over stored `PriceSnapshot` history
  - Render equity curve, win rate, and max drawdown
