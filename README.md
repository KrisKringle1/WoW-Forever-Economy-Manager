# Forever Fish & Flip

Read-only external analytics for **World of Warcraft: Forever** (`US · PvP Set A · Alliance · House 110`), built for fishing gold-per-hour optimization, Cook/Alchemy vs. Raw arbitrage, and Discord Auction House sniper alerts.

## Architecture

- **Backend (`backend/`)**: Python 3.12, FastAPI, SQLAlchemy 2.0 (SQLite/Postgres), APScheduler (hourly ETL), `httpx`.
- **Frontend (`frontend/`)**: Next.js 15, TypeScript, Tailwind CSS.
- **Data Source**: [Umbral Market WoW: Forever API](https://umbralmarket.com/forever/developers) (`/items`, `/history`, `/recipes`).

## Quickstart

### 1. Backend & Discord Sniper MVP
```bash
cd backend
cp ../.env.example .env
uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m app.cli sync --seed
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Dashboard
```bash
cd frontend
npm install
npm run dev
```

### 3. Docker Compose
```bash
cp .env.example .env
docker compose up --build
```

## Attribution
Auction House **Data by [Umbral Market](https://umbralmarket.com/forever)**.
