# Forever Fish & Flip (`WoW-Forever-Economy-Manager`)

Real-time market intelligence, quantitative arbitrage, and Discord-native economy management platform for **World of Warcraft: Forever** (`US · PvP Set A · Alliance · House 110`).

Built for fishing gold-per-hour optimization, Cook/Alchemy vs. Raw crafting arbitrage, and statistical Auction House sniper alerts.

---

## Architecture & Tech Stack

- **Backend (`backend/`)**: Python 3.12+, FastAPI, SQLAlchemy 2.0 (SQLite default, Postgres-ready via `DATABASE_URL`), APScheduler (hourly ETL), `httpx`, `pydantic-settings`.
- **Frontend (`frontend/`)**: Next.js 15, React 19, TypeScript, Tailwind CSS.
- **Data Source**: [Umbral Market WoW: Forever API](https://umbralmarket.com/forever/developers) (`/items`, `/history`, `/recipes`).
- **CI/CD (`.github/workflows/ci.yml`)**: Automated `ruff` lint, `pytest`, TypeScript typecheck, Next.js build, and Docker Compose build verification.

## Features & Roadmap

### Current MVP
- Hourly ETL pipeline syncing item prices, historical snapshots, and crafting recipes from Umbral Market.
- Statistical sniper engine using rolling Z-scores and % discount thresholds with cooldown deduplication (`AlertLog`).
- Cook/Alchemy vs. Raw crafting arbitrage calculator (accounting for the 5% AH cut).
- Fishing zone expected-value (EV) estimator (`FISHING_ZONES`).
- Discord webhook sniper notifications (with dry-run logging when `DISCORD_WEBHOOK_URL` is unset).
- Next.js dashboard with inline price charts, sniper opportunities, arbitrage, and fishing EV views.

### Planned Roadmap
See [ROADMAP.md](ROADMAP.md) for the full checklist and sprint breakdown:
- **Phase 1 — Interactive Core & Discord Bot**: Persistent `discord.py` bot (`/price`, `/watch`, `/unwatch`, `/watchlist`, `/arbitrage`, `/fishing`), full Watchlist CRUD + item search API, and upgraded time-series charts (buyout vs. median, Z-score bands, volume bars).
- **Phase 2 — Market Depth, Crafting DAG & Polish**: Liquidity/confidence scoring, multi-step crafting DAG resolver, raid-night seasonality heatmaps, and Alembic migrations.
- **Phase 3 — Trade Ledger & Backtester**: Portfolio P&L tracking and historical strategy backtesting over stored `PriceSnapshot` history.

---

## Quickstart

### 1. Backend (Local)
```bash
cd backend
cp ../.env.example .env
uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m app.cli sync --seed
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Local)
```bash
cd frontend
npm install
npm run dev
```
The dashboard will be available at `http://localhost:3000` (pointing to `http://localhost:8000` by default).

### 3. Docker Compose
```bash
cp .env.example .env
docker compose up --build
```

---

## Environment Variables

See [`.env.example`](.env.example) for defaults:

| Variable | Default | Description |
|---|---|---|
| `REGION` | `us` | Target WoW region |
| `REALM_SET` | `A` | Target realm set |
| `FACTION` | `alliance` | Target faction |
| `HOUSE_ID` | `110` | Umbral Market Auction House ID |
| `DATABASE_URL` | `sqlite:///./forever_fish_flip.db` | SQLAlchemy connection string |
| `DISCORD_WEBHOOK_URL` | `""` | Optional webhook for sniper alerts (dry-run if empty) |
| `DEFAULT_Z_THRESHOLD` | `1.5` | Minimum negative Z-score to trigger sniper alert |
| `DEFAULT_DISCOUNT_PCT_THRESHOLD` | `20.0` | Minimum % discount vs. median to trigger sniper alert |
| `ALERT_COOLDOWN_HOURS` | `6` | Cooldown window between repeat alerts for the same item |
| `POLL_INTERVAL_MINUTES` | `60` | Hourly ETL sync interval |

---

## Testing & Linting

### Backend
```bash
cd backend
.venv/bin/ruff check .
.venv/bin/pytest
```

### Frontend
```bash
cd frontend
npx tsc --noEmit
npm run build
```

---

## Attribution

Auction House **Data by [Umbral Market](https://umbralmarket.com/forever)**.
