export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// --- Types --------------------------------------------------------------------

export interface MarketSummary {
  item_id: number;
  name: string;
  icon: string;
  quality: number | null;
  umbral_url: string;
  scan_ts: number | null;
  min_buyout: number | null;
  min_buyout_formatted: string | null;
  median_30d: number | null;
  median_30d_formatted: string | null;
  mean_30d: number | null;
  std_dev: number | null;
  z_score: number | null;
  discount_pct: number | null;
  sample_count: number;
  quantity: number | null;
  sold_per_day: number | null;
  liquidity_score?: number;
  liquidity_tier?: "high" | "medium" | "low";
}

export interface SniperItem extends MarketSummary {
  category: string;
  is_deal: boolean;
}

export interface WatchlistEntry {
  item_id: number;
  name: string;
  category: string;
  z_threshold: number;
  discount_pct_threshold: number;
  enabled: boolean;
  notes: string;
  market?: MarketSummary;
}

export interface WatchlistCreate {
  item_id: number;
  name?: string;
  category?: string;
  z_threshold?: number;
  discount_pct_threshold?: number;
  enabled?: boolean;
  notes?: string;
}

export type WatchlistUpdate = Partial<Omit<WatchlistCreate, "item_id">>;

export interface SearchResult {
  item_id: number;
  name: string;
  icon: string;
  quality: number;
  category_label?: string;
  professions?: string[];
  umbral_url: string;
  min_buyout: number | null;
  min_buyout_formatted: string | null;
  quantity: number | null;
  liquidity_score?: number;
  liquidity_tier?: "high" | "medium" | "low";
  is_watched: boolean;
}

export interface CraftStep {
  item_id: number;
  item_name: string;
  qty: number;
  action: "buy" | "craft";
  unit_cost: number;
  unit_cost_formatted: string;
  total_cost: number;
  total_cost_formatted: string;
  recipe_id: number | null;
  recipe_name: string | null;
  profession: string | null;
  children: CraftStep[];
}

export interface ArbitrageRecipe {
  recipe_id: number;
  name: string;
  profession: string;
  product_item_id: number;
  umbral_url: string;
  product_qty: number;
  reagent_cost_formatted: string;
  direct_reagent_cost_formatted?: string;
  savings_vs_direct?: number;
  savings_vs_direct_formatted?: string;
  net_revenue_formatted: string;
  net_profit: number;
  net_profit_formatted: string;
  roi_pct: number;
  sold_per_day: number | null;
  liquidity_score?: number;
  liquidity_tier?: "high" | "medium" | "low";
  craft_steps?: CraftStep[];
}

export interface HealthStatus {
  status: string;
  region: string;
  realm_set: string;
  faction: string;
  house_id: number;
  catalog?: { items: number; recipes: number; snapshots: number };
  last_sync?: {
    status: string;
    started_at: string;
    finished_at: string | null;
    items_synced: number;
    snapshots_written: number;
    alerts_sent: number;
    error_message: string | null;
  } | null;
}

export interface ItemFacets {
  categories: { slug: string; label: string }[];
  professions: string[];
}

export interface FishingZone {
  zone: string;
  level_range: string;
  notes: string;
  net_ev_copper_per_hour: number;
  net_ev_formatted: string;
  drops: {
    item_id: number;
    name: string;
    umbral_url: string;
    expected_per_hour: number;
    unit_price_formatted: string;
    ev_formatted: string;
  }[];
}

export interface HistoryPoint {
  ts: number;
  granularity: "1h" | "1d";
  min_buyout: number;
  market_value: number;
  median_price: number;
  quantity: number;
  sold_per_day: number | null;
}

export interface SeasonalityCell {
  day_of_week: number;
  day_name: string;
  hour_of_day: number;
  avg_price_copper: number;
  avg_price_formatted: string;
  avg_quantity: number;
  sample_count: number;
  relative_pct: number;
}

export interface SeasonalityResponse {
  item_id: number;
  name: string;
  days: number;
  granularity?: "1h" | "1d";
  hourly_slots_collected?: number;
  umbral_url: string;
  sample_count: number;
  overall_mean_copper: number;
  overall_mean_formatted: string;
  best_buy_window: SeasonalityCell | null;
  best_sell_window: SeasonalityCell | null;
  is_flat?: boolean;
  distinct_slots?: number;
  distinct_days?: number;
  timezone?: string;
  cells: SeasonalityCell[];
}

export interface TradeEntry {
  id: number;
  house_id: number;
  item_id: number;
  item_name: string;
  side: "buy" | "sell";
  quantity: number;
  unit_price_copper: number;
  unit_price_formatted: string;
  ah_cut_copper: number;
  total_copper: number;
  total_formatted: string;
  source: string;
  notes: string;
  executed_at: string;
  created_at: string;
}

export interface TradeCreate {
  item_id?: number;
  item_name?: string;
  side: "buy" | "sell";
  quantity: number;
  unit_price_copper: number;
  notes?: string;
  executed_at?: string;
}

export interface LedgerPosition {
  item_id: number;
  item_name: string;
  open_qty: number;
  avg_cost_copper: number;
  avg_cost_formatted: string;
  open_cost_basis_copper: number;
  mark_price_copper: number;
  mark_price_formatted: string;
  est_net_value_copper: number;
  unrealized_pnl_copper: number;
  unrealized_pnl_formatted: string;
  realized_pnl_copper: number;
  realized_pnl_formatted: string;
  bought_qty: number;
  sold_qty: number;
}

export interface LedgerSummary {
  house_id: number;
  trade_count: number;
  sell_count: number;
  win_rate_pct: number;
  open_positions_count: number;
  total_bought_copper: number;
  total_bought_formatted: string;
  total_sold_net_copper: number;
  total_sold_net_formatted: string;
  total_realized_pnl_copper: number;
  total_realized_pnl_formatted: string;
  total_unrealized_pnl_copper: number;
  total_unrealized_pnl_formatted: string;
  positions: LedgerPosition[];
}

export interface CsvImportResult {
  imported: number;
  skipped_duplicates: number;
  errors: string[];
}

export interface BacktestRequest {
  item_id: number;
  days: number;
  max_z_score: number;
  min_discount_pct: number;
  min_sold_per_day: number;
  take_profit_vs_median_pct: number;
  max_hold_hours: number;
  stop_loss_pct?: number | null;
  initial_capital_copper: number;
  position_size_pct: number;
}

export interface BacktestEquityPoint {
  ts: number;
  equity_copper: number;
  cash_copper: number;
  price_copper: number;
}

export interface BacktestTrade {
  entry_ts: number;
  exit_ts: number;
  qty: number;
  entry_price_copper: number;
  entry_price_formatted: string;
  exit_price_copper: number;
  exit_price_formatted: string;
  hold_hours: number;
  pnl_copper: number;
  pnl_formatted: string;
  exit_reason: string;
}

export interface BacktestResult {
  item_id: number;
  item_name: string;
  granularity: string;
  snapshots_evaluated: number;
  initial_capital_copper: number;
  initial_capital_formatted: string;
  final_equity_copper: number;
  final_equity_formatted: string;
  total_return_copper: number;
  total_return_formatted: string;
  total_return_pct: number;
  trade_count: number;
  win_rate_pct: number;
  max_drawdown_pct: number;
  avg_hold_hours: number;
  equity_curve: BacktestEquityPoint[];
  trades: BacktestTrade[];
}

// --- Helpers ------------------------------------------------------------------

export function formatCopper(copper: number | null | undefined): string {
  if (copper === null || copper === undefined || Number.isNaN(copper)) return "—";
  const total = Math.round(Math.abs(copper));
  const sign = copper < 0 ? "-" : "";
  const gold = Math.floor(total / 10_000);
  const silver = Math.floor((total % 10_000) / 100);
  const c = total % 100;
  const pad = (n: number) => n.toString().padStart(2, "0");
  if (gold > 0) return `${sign}${gold}g ${pad(silver)}s ${pad(c)}c`;
  if (silver > 0) return `${sign}${silver}s ${pad(c)}c`;
  return `${sign}${c}c`;
}

export function iconUrl(icon: string | null | undefined): string | null {
  return icon ? `https://wow.zamimg.com/images/wow/icons/medium/${icon}.jpg` : null;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// --- Endpoints ----------------------------------------------------------------

export interface SearchParams {
  q?: string;
  category?: string | null;
  profession?: string | null;
  professionRole?: "all" | "output" | "reagent";
  limit?: number;
}

export const api = {
  health: () => request<HealthStatus>("/health"),
  itemFacets: () => request<ItemFacets>("/api/items/facets"),
  sniperOpportunities: (minLiquidity?: number) =>
    request<{ items: SniperItem[] }>(
      `/api/sniper/opportunities${minLiquidity !== undefined ? `?min_liquidity=${minLiquidity}` : ""}`,
    ),
  arbitrage: (opts?: { profession?: string; minLiquidity?: number; sortBy?: string }) => {
    const params = new URLSearchParams();
    if (opts?.profession) params.set("profession", opts.profession);
    if (opts?.minLiquidity !== undefined) params.set("min_liquidity", String(opts.minLiquidity));
    if (opts?.sortBy) params.set("sort_by", opts.sortBy);
    const qs = params.toString();
    return request<{ recipes: ArbitrageRecipe[] }>(
      `/api/arbitrage/cook-vs-raw${qs ? `?${qs}` : ""}`,
    );
  },
  fishingZones: () => request<{ zones: FishingZone[] }>("/api/fishing/zones"),
  sync: () => request<Record<string, unknown>>("/api/etl/sync", { method: "POST" }),

  searchItems: (params: SearchParams, signal?: AbortSignal) => {
    const sp = new URLSearchParams();
    if (params.q?.trim()) sp.set("q", params.q.trim());
    if (params.category) sp.set("category", params.category);
    if (params.profession) sp.set("profession", params.profession);
    if (params.professionRole && params.professionRole !== "all") {
      sp.set("profession_role", params.professionRole);
    }
    sp.set("limit", String(params.limit ?? 12));
    return request<{ results: SearchResult[] }>(`/api/items/search?${sp.toString()}`, { signal });
  },
  item: (itemId: number) => request<MarketSummary>(`/api/items/${itemId}`),
  history: (itemId: number, days: number) =>
    request<{ name: string; points: HistoryPoint[] }>(`/api/items/${itemId}/history?days=${days}`),
  seasonality: (itemId: number, days: number, tz = "UTC") =>
    request<SeasonalityResponse>(
      `/api/items/${itemId}/seasonality?days=${days}&tz=${encodeURIComponent(tz)}`,
    ),

  ledger: (opts?: { itemId?: number; side?: "buy" | "sell"; limit?: number }) => {
    const sp = new URLSearchParams();
    if (opts?.itemId) sp.set("item_id", String(opts.itemId));
    if (opts?.side) sp.set("side", opts.side);
    if (opts?.limit) sp.set("limit", String(opts.limit));
    const qs = sp.toString();
    return request<TradeEntry[]>(`/api/ledger${qs ? `?${qs}` : ""}`);
  },
  ledgerSummary: () => request<LedgerSummary>("/api/ledger/summary"),
  createTrade: (payload: TradeCreate) =>
    request<TradeEntry>("/api/ledger", { method: "POST", body: JSON.stringify(payload) }),
  deleteTrade: (tradeId: number) =>
    request<void>(`/api/ledger/${tradeId}`, { method: "DELETE" }),
  importTradesCsv: (csvText: string) =>
    request<CsvImportResult>("/api/ledger/import", {
      method: "POST",
      body: JSON.stringify({ csv_text: csvText }),
    }),
  runBacktest: (payload: BacktestRequest) =>
    request<BacktestResult>("/api/backtest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  watchlist: () => request<WatchlistEntry[]>("/api/watchlist"),
  addWatch: (payload: WatchlistCreate) =>
    request<WatchlistEntry>("/api/watchlist", { method: "POST", body: JSON.stringify(payload) }),
  updateWatch: (itemId: number, payload: WatchlistUpdate) =>
    request<WatchlistEntry>(`/api/watchlist/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWatch: (itemId: number) =>
    request<void>(`/api/watchlist/${itemId}`, { method: "DELETE" }),
};
